"""Static + live validation of the 3DFlow-AMD repository.

Usage: python scripts/check.py [--live] [--no-models] [--port 8188]

Static checks (always):
  * every Python script compiles (py_compile)
  * JSON files parse; generated API workflows and layout specs match their generators (--check)
  * API workflows: class_type/inputs present, every link points at an existing node + output slot,
    no machine-specific absolute paths anywhere in workflows/
  * UI workflows: node/link/group structure, no node overlaps, every node inside a group box, groups have titles
Live checks (when ComfyUI is reachable on the port; --live fails instead of skipping):
  * /object_info contains every node class used, every API input name exists in the schema, every node
    registered by the 8 custom-node packages is loaded
Model checks (when comfyui/models exists): all manifest files present and non-empty.
"""
from __future__ import annotations

import argparse
import json
import os
import py_compile
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

ABS_PATH = re.compile(r"[A-Za-z]:\\\\|[A-Za-z]:/(?!/)|/home/[A-Za-z0-9_.-]+/|/Users/[A-Za-z0-9_.-]+/")

EXPECTED_NODE_CLASSES = [
    # VecShape AMD fork
    "VecShapeModelLoader", "VecShapeSampler", "VecShapeDecode",
    # Direct3D-V3 AMD fork
    "Direct3DV3RefineMultiview",
    # WTiVo AMD fork
    "WTiVoNativeMeshToMesh",
    # Mesh-Quad-Reconstruct AMD fork
    "MeshReconstructWithQuad",
    # LODTailor Trimmer + Bake Forger forks
    "LODTailorTheMeshTrimmer", "LODTailorBakeForger",
    # SkinTokens
    "SkinTokensModelLoader", "SkinTokensGenerator",
    # ComfyUI-LATO2 (ZGltYQ)
    "LATO2Remesh", "LATO2SetupCheck",
    # core UltraTex + Qwen 2.1
    "UltraTexConditioning", "BakeTextureFromViews", "CreateCameraOrbit", "RenderMesh", "ApplyTextureToMesh",
    "TextEncodeQwenImage21", "QwenImage21Cache", "Load3DAdvanced",
    # core native TRELLIS.2 nodes (ComfyUI 0.49; used by the CharacterPipeline-Trellis2 module)
    "Trellis2Conditioning", "Trellis2ShapeStage", "Trellis2UpsampleStage", "Trellis2TextureStage",
    "VaeDecodeStructureTrellis2", "VaeDecodeShapeTrellis", "VaeDecodeTextureTrellis", "EmptyTrellis2LatentStructure",
    "UnwrapMesh", "BakeTextureFromVoxel", "RemeshMesh", "DecimateMesh", "MeshSmoothNormals",
]


def load_manifests():
    """Read the model manifest from setup.py without importing it (setup.py only uses the stdlib)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("flow_setup", ROOT / "setup.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.SINGLE_FILES, mod.SNAPSHOTS, mod.MODULAR_FILES, mod.MODULAR_URLS, getattr(mod, "TRELLIS2_FILES", [])


def check_static(errors):
    # python compile
    for p in sorted((ROOT / "scripts").glob("*.py")) + [ROOT / "setup.py"]:
        try:
            py_compile.compile(str(p), doraise=True)
        except Exception as e:
            errors.append(f"python compile: {p.name}: {e}")
    # json parse
    for p in sorted(ROOT.rglob("*.json")):
        if any(part in (".git", "comfyui", "venv", "downloads", "node_modules") for part in p.parts):
            continue
        try:
            json.loads(p.read_text(encoding="utf-8"))
        except Exception as e:
            errors.append(f"json: {p.relative_to(ROOT)}: {e}")
    # generators match checked-in files
    import subprocess
    for script in ("build_workflows.py", "build_layouts.py", "build_trellis2_workflows.py", "build_trellis2_layouts.py",
                   "build_game_workflows.py", "build_game_layouts.py"):
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / script), "--check"], capture_output=True, text=True)
        if r.returncode != 0:
            errors.append(f"{script} --check: {(r.stdout + r.stderr).strip()[:400]}")
    # API workflows
    api_dir = ROOT / "workflows"
    for p in sorted(api_dir.glob("*/api/*.json")):
        wf = json.loads(p.read_text(encoding="utf-8"))
        for nid, n in wf.items():
            if not isinstance(n, dict) or "class_type" not in n or not isinstance(n.get("inputs"), dict):
                errors.append(f"{p.relative_to(ROOT)}: node {nid} malformed")
                continue
            for k, v in n["inputs"].items():
                if isinstance(v, list) and len(v) == 2 and isinstance(v[0], str):
                    if v[0] not in wf:
                        errors.append(f"{p.relative_to(ROOT)}: node {nid}.{k} links to missing node {v[0]}")
                    elif int(v[1]) < 0:
                        errors.append(f"{p.relative_to(ROOT)}: node {nid}.{k} negative slot")
    # absolute paths in workflows
    for p in sorted(api_dir.rglob("*.json")):
        txt = p.read_text(encoding="utf-8")
        if ABS_PATH.search(txt):
            errors.append(f"absolute path in {p.relative_to(ROOT)}: {ABS_PATH.search(txt).group(0)}")
    # UI workflows
    for p in sorted(api_dir.glob("*/ui/*.json")):
        ui = json.loads(p.read_text(encoding="utf-8"))
        for key in ("nodes", "links", "groups"):
            if key not in ui:
                errors.append(f"{p.relative_to(ROOT)}: missing {key}")
        nodes, groups, links = ui.get("nodes", []), ui.get("groups", []), ui.get("links", [])
        ids = {n["id"] for n in nodes}
        for l in links:
            if l[1] not in ids or l[3] not in ids:
                errors.append(f"{p.relative_to(ROOT)}: link {l[0]} references missing node")
        for i, n in enumerate(nodes):
            x, y = n["pos"]; w, h = n.get("size", [0, 0])
            inside = any(x >= g["bounding"][0] - 1 and y >= g["bounding"][1] - 1 and
                         x + w <= g["bounding"][0] + g["bounding"][2] + 1 and y + h <= g["bounding"][1] + g["bounding"][3] + 1
                         for g in groups)
            if not inside:
                errors.append(f"{p.relative_to(ROOT)}: node {n['id']} outside every group")
            for m in nodes[i + 1:]:
                mx, my = m["pos"]; mw, mh = m.get("size", [0, 0])
                if x < mx + mw and mx < x + w and y < my + mh and my < y + h:
                    errors.append(f"{p.relative_to(ROOT)}: nodes {n['id']} and {m['id']} overlap")
        for g in groups:
            if not g.get("title"):
                errors.append(f"{p.relative_to(ROOT)}: group {g.get('id')} has no title")
    # every API workflow has UI + layout, and vice versa
    for p in sorted(api_dir.glob("*/api/*.json")):
        pipeline, name = p.parent.parent, p.stem
        for sub, ext in (("ui", ".json"), ("layout", ".json")):
            if not (pipeline / sub / (name + ext)).is_file():
                errors.append(f"{pipeline.name}/{name}: missing {'ui' if sub == 'ui' else 'layout'}/ file")
    for p in sorted(api_dir.glob("*/ui/*.json")):
        if not (p.parent.parent / "api" / p.name).is_file():
            errors.append(f"{p.relative_to(ROOT)}: UI workflow without API workflow")
    # GodotGamePipeline game templates (blank schema + presets) and prompts
    try:
        import game_template as gt
        tdir = ROOT / "workflows" / "GodotGamePipeline" / "templates"
        if tdir.is_dir():
            blank = tdir / "game_template.json"
            if blank.is_file():
                errs = gt.validate_template(gt.load_template(blank), allow_placeholders=True)
                errors.extend(f"game_template.json: {e}" for e in errs[:10])
            for preset in sorted((tdir / "presets").glob("*.json")):
                errs = gt.validate_template(gt.load_template(preset))
                errors.extend(f"{preset.relative_to(ROOT)}: {e}" for e in errs[:10])
        pdir = ROOT / "workflows" / "GodotGamePipeline" / "prompts"
        for need in ("_rules.md", "README.md", "01_game_design.md", "02_concept_images.md", "03_hero_tpose.md",
                     "04_optimize_3d_workflow.md", "05_generate_game_assets.md", "06_blender_cleanup.md",
                     "07_godot_level.md", "08_polish.md", "09_gameplay_playtest.md", "10_weapon_attach_fix.md"):
            if not (pdir / need).is_file():
                errors.append(f"GodotGamePipeline prompt missing: {need}")
    except Exception as e:
        errors.append(f"GodotGamePipeline check: {e}")


def check_models(errors):
    models = ROOT / "comfyui" / "models"
    if not models.is_dir():
        return 0
    singles, snaps, mod_files, mod_urls, trellis_files = load_manifests()
    missing = 0
    for _, _, dest in singles:
        f = models / dest
        if not (f.is_file() and f.stat().st_size > 0):
            errors.append(f"model missing: {dest}")
            missing += 1
    for _, dest, allow in snaps:
        d = models / dest
        if not d.is_dir() or not any(d.rglob("*.safetensors")):
            errors.append(f"model snapshot missing: {dest}")
            missing += 1
    d3 = ROOT / "comfyui" / "custom_nodes" / "ComfyUI-Direct3D-V3" / "models" / "Direct3D-V3"
    for rel in ("image_encoder/model.safetensors", "shape_transformers_1536/model.safetensors"):
        if not (d3 / rel).is_file():
            errors.append(f"Direct3D-V3 model missing: {rel}")
            missing += 1
    lato = models / "lato2"
    if not (lato / "tflow.pt").is_file():
        errors.append("model missing: lato2/tflow.pt")
        missing += 1
    if not list((lato / "dinov2").glob("checkpoints/*.pth")):
        errors.append("model missing: lato2/dinov2 checkpoint")
        missing += 1
    # optional high-fidelity texture pack: only checked when its custom node folder is installed
    if (ROOT / "comfyui" / "custom_nodes" / "UltraTex-ComfyUI-nodes").is_dir():
        for _, _, dest, _ in mod_files:
            f = models / dest
            if not (f.is_file() and f.stat().st_size > 0):
                errors.append(f"optional ultratex_modular model missing: {dest} (run: python setup.py --only ultratex_modular)")
                missing += 1
        for _, _, dest in mod_urls:
            f = models / dest
            if not (f.is_file() and f.stat().st_size > 0):
                errors.append(f"optional ultratex_modular model missing: {dest} (run: python setup.py --only ultratex_modular)")
                missing += 1
    # optional CharacterPipeline-Trellis2 pack: not required for CharacterPipeline, but flag partial installs
    t_dest = [dest for _, _, dest in trellis_files]
    t_present = [d for d in t_dest if (models / d).is_file() and (models / d).stat().st_size > 0]
    if any((models / d).exists() for d in t_dest) and len(t_present) != len(t_dest):
        for d in t_dest:
            if d not in t_present:
                errors.append(f"optional trellis2 model missing: {d} (run: python setup.py --only trellis2)")
                missing += 1
    return missing


def check_live(port, errors, required):
    import urllib.request
    try:
        info = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/object_info", timeout=30).read().decode())
    except Exception as e:
        msg = f"ComfyUI not reachable on port {port}: {e}"
        if required:
            errors.append(msg)
        else:
            print("live check skipped:", msg)
        return False
    for cls in EXPECTED_NODE_CLASSES:
        if cls not in info:
            errors.append(f"node class not loaded by the server: {cls}")
    for p in sorted(ROOT.glob("workflows/*/api/*.json")):
        wf = json.loads(p.read_text(encoding="utf-8"))
        for nid, n in wf.items():
            ct = n["class_type"]
            if ct not in info:
                errors.append(f"{p.relative_to(ROOT)}: missing class {ct}")
                continue
            schema = info[ct].get("input", {})
            known = set(schema.get("required", {})) | set(schema.get("optional", {}))
            for k in n.get("inputs", {}):
                if k not in known and k.split(".")[0] not in known:
                    errors.append(f"{p.relative_to(ROOT)}: {ct}#{nid} unknown input '{k}'")
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true", help="require a running ComfyUI server and validate against /object_info")
    ap.add_argument("--no-models", action="store_true", help="skip model presence check")
    ap.add_argument("--port", type=int, default=8188)
    a = ap.parse_args()
    errors = []
    check_static(errors)
    print(f"static checks: {'OK' if not errors else str(len(errors)) + ' problem(s)'}")
    if not a.no_models:
        try:
            n = check_models(errors)
            if (ROOT / "comfyui" / "models").is_dir():
                print(f"model check: {'OK' if n == 0 else str(n) + ' missing'}")
        except Exception as e:
            errors.append(f"model manifest: {e}")
    live = check_live(a.port, errors, a.live)
    if live:
        print("live check: done")
    for e in errors:
        print(" -", e)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
