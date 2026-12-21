"""One-command runner for the CharacterPipeline (concept -> rigged, animated, textured character).

Usage:
  python scripts/run_pipeline.py                 # all steps, config from config.local.json / config.example.json
  python scripts/run_pipeline.py --only texture,bake,rig
  python scripts/run_pipeline.py --from cleanup --to rig
  python scripts/run_pipeline.py --retopo both --lowpoly quadriflow
  python scripts/run_pipeline.py --texture modular      # optional 8K/10-view/Real-ESR texture pass (07b; needs: setup.py --only ultratex_modular)
  python scripts/run_pipeline.py --no-previews --no-server        (flags: --port N, --config PATH, --texture core|modular, ...)

Steps (in order): concept -> turnaround -> image_to_3d -> cleanup -> retopo -> uv -> texture -> bake -> rig -> animation -> finalize

Every step uses the repo-relative ComfyUI in ./comfyui (venv in ./venv) and writes its result into the matching stage
folder next to this repository's root; the ComfyUI graphs are workflows/CharacterPipeline/api/*.json with portable
`cp_*` input names staged into ComfyUI/input by this script. Nothing outside the repository is referenced except
the Blender executable recorded in config.local.json (or on PATH).
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from flowlib import ROOT, blender_exe, comfy_input, comfy_output, load_config, run, server_up, venv_python, STAGE_DIRS  # noqa: E402
import comfy_run  # noqa: E402

API_DIR = ROOT / "workflows" / "CharacterPipeline" / "api"
STEPS = ["concept", "turnaround", "image_to_3d", "cleanup", "retopo", "uv", "texture", "bake", "rig", "animation", "finalize"]

# Optional negative-prompt support (parameter-level overrides; the proven defaults stay negative_prompt="" and cfg=1.0).
# A negative prompt only has an effect when the KSampler cfg is > 1.0 (at cfg 1.0 the unconditional branch is multiplied
# by 1 - cfg = 0). 01_concept / 02a_front_apose use the non-distilled Qwen Image 2.1 models (safe place for a negative).
# 02b_turnaround_views uses the 4-step Lightning LoRA distilled for cfg 1.0: negatives there are EXPERIMENTAL and may
# degrade quality/speed. 07_texture (UltraTex / FLUX.2 klein) is an empty-prompt model with no negative text path - never patched.
GEN_TARGETS = {
    "01_concept.json": {"negative_nodes": ["5"], "sampler_nodes": ["7"], "neg_key": "negative_prompt", "cfg_key": "cfg"},
    "02a_front_apose.json": {"negative_nodes": ["5"], "sampler_nodes": ["7"], "neg_key": "negative_prompt", "cfg_key": "cfg"},
    "02b_turnaround_views.json": {"negative_nodes": ["32", "42", "52", "62"], "neg_input": "prompt",
                                  "sampler_nodes": ["34", "44", "54", "64"], "neg_key": "views_negative_prompt", "cfg_key": "views_cfg"},
}


def resolve_generation(cfg: dict, args) -> dict:
    """Merge config 'generation' block <- CLI flags into the effective negative-prompt/cfg settings."""
    g = cfg.get("generation") or {}
    gen = {
        "negative_prompt": (g.get("negative_prompt") or "").strip(),
        "cfg": float(g.get("cfg", 1.0) if g.get("cfg") is not None else 1.0),
        "views_negative_prompt": (g.get("views_negative_prompt") or "").strip(),
        "views_cfg": float(g.get("views_cfg", 1.0) if g.get("views_cfg") is not None else 1.0),
    }
    if args.negative is not None:
        gen["negative_prompt"] = args.negative.strip()
    if args.cfg is not None:
        gen["cfg"] = float(args.cfg)
    if args.views_negative is not None:
        gen["views_negative_prompt"] = args.views_negative.strip()
    if args.views_cfg is not None:
        gen["views_cfg"] = float(args.views_cfg)
    # Convenience: setting a negative without an explicit cfg would be silently ignored at cfg 1.0 -> raise it.
    if gen["negative_prompt"] and gen["cfg"] <= 1.0 and args.cfg is None:
        gen["cfg"] = 3.0
        gen["_auto_cfg"] = True
    if gen["views_negative_prompt"] and gen["views_cfg"] <= 1.0 and args.views_cfg is None:
        gen["views_cfg"] = 2.0
        gen["_auto_views_cfg"] = True
    return gen


def apply_generation_overrides(wf: dict, name: str, gen: dict) -> dict:
    """Patch negative prompt text and KSampler cfg in memory for the selected workflow; returns what was applied."""
    spec = GEN_TARGETS.get(name)
    if not spec:
        return {}
    applied = {}
    neg = (gen.get(spec["neg_key"]) or "").strip()
    cfg = float(gen.get(spec["cfg_key"], 1.0))
    if neg:
        inp = spec.get("neg_input", "negative_prompt")
        for nid in spec["negative_nodes"]:
            if nid in wf and inp in wf[nid].get("inputs", {}):
                wf[nid]["inputs"][inp] = neg
        applied["negative_prompt"] = neg
    if abs(cfg - 1.0) > 1e-9:
        for nid in spec["sampler_nodes"]:
            if nid in wf and "cfg" in wf[nid].get("inputs", {}):
                wf[nid]["inputs"]["cfg"] = cfg
        applied["cfg"] = cfg
    return applied


def resolve_texture(cfg: dict, args) -> str:
    """Texture pass: 'core' (proven 07_texture, 4096 + extra views ON) or 'modular' (optional 07b, 8K/10 views/Real-ESR)."""
    return (getattr(args, "texture", None) or cfg["pipeline"].get("texture_backend") or "core")


def texture_prereqs(cfg: dict) -> list:
    """What the optional UltraTex Modular texture backend needs beyond the normal setup."""
    node = Path(cfg["comfyui_dir"]) / "custom_nodes" / "UltraTex-ComfyUI-nodes"
    models = Path(cfg["models_dir"])
    missing = []
    if not node.is_dir():
        missing.append("custom node UltraTex-ComfyUI-nodes")
    for rel in ("loras/ultratex_flux2.safetensors", "loras/ultratex_flux2_mr.safetensors",
                "ultratex/ultratex_flux2_decoder.pt", "upscale_models/realesr-general-x4v3.pth"):
        if not (models / rel).is_file():
            missing.append("models/" + rel)
    return missing


class Ctx:
    def __init__(self, cfg, args):
        self.cfg = cfg
        self.args = args
        self.port = int(args.port or cfg.get("port", 8188))
        self.py = str(venv_python(cfg))
        self.blender = blender_exe(cfg)
        self.inp = comfy_input(cfg)
        self.out = comfy_output(cfg)
        self.char = cfg["pipeline"].get("character", "cinder_warden")
        self.gen = resolve_generation(cfg, args)
        self.texture_backend = resolve_texture(cfg, args)
        self.logs = ROOT / "logs"
        self.logs.mkdir(exist_ok=True)
        self.results = {}
        self.run_log = self.logs / "pipeline_run.json"

    def save_log(self):
        self.run_log.write_text(json.dumps(self.results, indent=2) + "\n", encoding="utf-8")

    def mark(self, step, t0, **info):
        rec = self.results.setdefault(step, {})
        rec.update(info)
        rec["seconds"] = round(time.time() - t0, 1)
        self.save_log()

    def stage_in(self, src: Path, name: str) -> Path:
        src = Path(src)
        if not src.is_file():
            raise SystemExit(f"missing input for ComfyUI: {src}")
        self.inp.mkdir(parents=True, exist_ok=True)
        dst = self.inp / name
        shutil.copy2(src, dst)
        return dst

    def newest(self, prefix: str, exts) -> Path | None:
        base = self.out / prefix
        cands = []
        for ext in exts:
            cands += list(base.parent.glob(base.name + "_*" + ext))
        cands = [c for c in cands if c.is_file()]
        return max(cands, key=lambda p: p.stat().st_mtime) if cands else None

    def run_wf(self, name: str, timeout=7200) -> dict:
        wf = json.loads((API_DIR / name).read_text(encoding="utf-8"))
        wf = comfy_run.patch_workflow(wf, blender_path=self.blender if self.blender != "blender" else None)
        applied = apply_generation_overrides(wf, name, self.gen)
        if applied:
            note = ", ".join(f"{k}={v!r}" for k, v in applied.items())
            print(f"  [generation override {name}] {note}  (proven defaults: negative_prompt='', cfg=1.0)", flush=True)
            self.results.setdefault("_generation_overrides", {})[name] = applied
            self.save_log()
        t0 = time.time()
        entry = comfy_run.run_workflow(wf, port=self.port, timeout=timeout, tag=name)
        print(f"  [{name}] {time.time()-t0:.1f}s", flush=True)
        return entry

    def blender_py(self, script: str, args: list, log_name: str, check=True):
        cmd = [self.blender, "--background", "--factory-startup", "--python", str(ROOT / "scripts" / script), "--", *map(str, args)]
        log = self.logs / log_name
        if log.exists():
            log.unlink()
        rc, out = run(cmd, check=check, capture=True, log_path=log)
        for line in (out or "").splitlines():
            if any(k in line for k in ("STATS", "IMGSTATS", "QFSTATS", "CLIPS", "WATER", "DONE", "ERROR", "Traceback", "closed", "removed")):
                print("   ", line[:240], flush=True)
        return rc, out

    def restart_server(self):
        """Restart ComfyUI so each heavy graph starts with a clean VRAM/RAM footprint."""
        rc, out = run([self.py, "-I", str(ROOT / "scripts" / "serve.py"), "restart", "--port", str(self.port)], capture=True)
        for line in (out or "").strip().splitlines()[-2:]:
            print("   ", line, flush=True)
        if not server_up(self.port):
            raise SystemExit("ComfyUI server did not come back up; see logs/comfy_server.log")

    def run_py(self, script: str, args: list, log_name: str, check=True):
        return run([self.py, "-I", str(ROOT / "scripts" / script), *map(str, args)], check=check, capture=True,
                   log_path=self.logs / log_name)


def step_concept(ctx: Ctx):
    t0 = time.time()
    ctx.run_wf("01_concept.json", timeout=3600)
    src = ctx.newest("01_concept/concept", [".png"])
    if not src:
        raise SystemExit("concept image not found under comfyui/output/01_concept")
    dst = ROOT / "01_concept" / "concept.png"
    shutil.copy2(src, dst)
    ctx.stage_in(dst, "cp_concept.png")
    ctx.mark("concept", t0, image=str(dst.relative_to(ROOT)), source_output=src.name)


def step_turnaround(ctx: Ctx):
    t0 = time.time()
    if not (ctx.inp / "cp_concept.png").is_file():
        ctx.stage_in(ROOT / "01_concept" / "concept.png", "cp_concept.png")
    # 2a — A-pose front (Qwen Image 2.1 Edit, ~10 min). Its own graph so the 2.1 stack has the GPU to itself.
    ctx.run_wf("02a_front_apose.json", timeout=5400)
    src = ctx.newest("02_turnaround/front_apose", [".png"])
    if not src:
        raise SystemExit("turnaround A-pose image missing")
    front = ROOT / "02_turnaround" / "front_apose.png"
    shutil.copy2(src, front)
    ctx.stage_in(front, "cp_front_apose.png")
    # 2b — four Qwen-Image-Edit-2511 views (own graph; fresh server so the 19.5 GB model gets all the VRAM/RAM)
    if not ctx.args.no_server:
        ctx.restart_server()
    ctx.run_wf("02b_turnaround_views.json", timeout=5400)
    outs = {"front_apose": str(front.relative_to(ROOT))}
    for name, cp in {"back": "cp_back.png", "right_side": "cp_right_side.png",
                     "three_quarter": "cp_three_quarter.png", "left_side": "cp_left_side.png"}.items():
        src = ctx.newest(f"02_turnaround/{name}", [".png"])
        if not src:
            raise SystemExit(f"turnaround view missing: {name}")
        dst = ROOT / "02_turnaround" / f"{name}.png"
        shutil.copy2(src, dst)
        ctx.stage_in(dst, cp)
        outs[name] = str(dst.relative_to(ROOT))
    # Character context sheet: concept + A-pose front + four views (one labelled PNG).
    # A 1B uploaded-source run may have no 01_concept/concept.png, so that tile is optional (--allow-missing).
    pretty = ctx.char.replace("_", " ").title()
    tiles = [f"concept={ROOT / '01_concept' / 'concept.png'}",
             f"front A-pose={front}",
             f"back={ROOT / '02_turnaround' / 'back.png'}",
             f"right side={ROOT / '02_turnaround' / 'right_side.png'}",
             f"three-quarter={ROOT / '02_turnaround' / 'three_quarter.png'}",
             f"left side={ROOT / '02_turnaround' / 'left_side.png'}"]
    sheet = ROOT / "02_turnaround" / "context_sheet.png"
    ctx.run_py("make_context_sheet.py", [*tiles, sheet, "--cols", "3", "--cell", "512",
                                         "--title", f"{pretty} \u2014 context sheet", "--allow-missing"], "context_sheet.log")
    shutil.copy2(sheet, ROOT / "previews" / "context_sheet.png")
    outs["context_sheet"] = str(sheet.relative_to(ROOT))
    ctx.mark("turnaround", t0, images=outs)


def step_image_to_3d(ctx: Ctx):
    t0 = time.time()
    for f in ("cp_front_apose.png", "cp_back.png", "cp_right_side.png"):
        if not (ctx.inp / f).is_file():
            raise SystemExit(f"missing turnaround input {f}; run the turnaround step first")
    ctx.run_wf("03_image_to_3d.json", timeout=7200)
    coarse = ctx.newest("03_image_to_3d/vecshape_coarse", [".glb"])
    refined = ctx.newest("03_image_to_3d/direct3d_refined", [".glb"])
    if not coarse or not refined:
        raise SystemExit("stage 3 outputs missing (vecshape_coarse / direct3d_refined)")
    shutil.copy2(coarse, ROOT / "03_image_to_3d" / "vecshape_coarse.glb")
    shutil.copy2(refined, ROOT / "03_image_to_3d" / "direct3d_refined.glb")
    ctx.stage_in(ROOT / "03_image_to_3d" / "direct3d_refined.glb", "cp_refined.glb")
    ctx.mark("image_to_3d", t0, coarse_mb=round(coarse.stat().st_size / 1e6, 2), refined_mb=round(refined.stat().st_size / 1e6, 2))


def step_cleanup(ctx: Ctx):
    t0 = time.time()
    if not (ctx.inp / "cp_refined.glb").is_file():
        ctx.stage_in(ROOT / "03_image_to_3d" / "direct3d_refined.glb", "cp_refined.glb")
    ctx.run_wf("04_cleanup.json", timeout=3600)
    raw = ctx.newest("04_cleanup/clean_raw_300k", [".glb"])
    if not raw:
        raise SystemExit("cleanup raw GLB missing")
    raw_dst = ROOT / "04_cleanup" / "clean_raw_300k.glb"
    clean_dst = ROOT / "04_cleanup" / "character_clean_300k.glb"
    shutil.copy2(raw, raw_dst)
    rc, out = ctx.run_py("cleanup_islands.py", [raw_dst, clean_dst, "0.005"], "cleanup_islands.log")
    metrics = {}
    mfile = clean_dst.with_name(clean_dst.stem + "_metrics.json")
    if mfile.is_file():
        metrics = json.loads(mfile.read_text(encoding="utf-8")).get("after", {})
    ctx.stage_in(clean_dst, "cp_clean_300k.glb")
    ctx.mark("cleanup", t0, raw_mb=round(raw_dst.stat().st_size / 1e6, 2), clean_mb=round(clean_dst.stat().st_size / 1e6, 2), after=metrics)


def step_retopo(ctx: Ctx):
    t0 = time.time()
    clean = ROOT / "04_cleanup" / "character_clean_300k.glb"
    if not clean.is_file():
        raise SystemExit("missing 04_cleanup/character_clean_300k.glb")
    ctx.stage_in(clean, "cp_clean_300k.glb")
    variants = ctx.args.retopo or ctx.cfg["pipeline"].get("retopo_variants") or ["quadriflow", "lato2"]
    if isinstance(variants, str):
        variants = [v.strip() for v in variants.split(",") if v.strip()]
    if "both" in variants or "all" in variants:
        variants = ["quadriflow", "lato2"]
    info = {}
    for v in variants:
        t1 = time.time()
        if v == "quadriflow":
            faces = int(ctx.cfg["retopo"].get("quadriflow_faces", 4400))
            ctx.blender_py("blender_quadriflow.py", [clean, ROOT / "05_retopo" / "character_lowpoly", "--faces", faces], "retopo_quadriflow.log")
            info["quadriflow"] = {"glb": "05_retopo/character_lowpoly_quadriflow.glb", "seconds": round(time.time() - t1, 1)}
        elif v == "lato2":
            ctx.run_wf("05a_retopo_lato2.json", timeout=3600)
            lato = ctx.newest("05_retopo/lato2", [".glb"])
            if not lato:
                raise SystemExit("LATO.2 output GLB missing under comfyui/output/05_retopo")
            dst = ROOT / "05_retopo" / "character_lowpoly_lato2.glb"
            shutil.copy2(lato, dst)
            info["lato2"] = {"glb": "05_retopo/character_lowpoly_lato2.glb", "seconds": round(time.time() - t1, 1)}
        else:
            raise SystemExit(f"unknown retopo variant: {v}")
    chosen = ctx.args.lowpoly or ctx.cfg["pipeline"].get("lowpoly_for_texture", "quadriflow")
    if chosen not in info:
        if ctx.args.retopo or ctx.cfg["pipeline"].get("retopo_variants") != ["quadriflow", "lato2"]:
            raise SystemExit(f"lowpoly variant '{chosen}' was not produced in this run ({list(info)})")
        info[chosen] = {"glb": f"05_retopo/character_lowpoly_{chosen}.glb", "seconds": None, "from_previous_run": True}
    info["chosen"] = chosen
    ctx.mark("retopo", t0, **info)


def lowpoly_path(ctx: Ctx) -> Path:
    chosen = ctx.args.lowpoly or ctx.cfg["pipeline"].get("lowpoly_for_texture", "quadriflow")
    return ROOT / "05_retopo" / f"character_lowpoly_{chosen}.glb"


def step_uv(ctx: Ctx):
    t0 = time.time()
    low = lowpoly_path(ctx)
    high = ROOT / "04_cleanup" / "character_clean_300k.glb"
    for p in (low, high):
        if not p.is_file():
            raise SystemExit(f"missing input {p}")
    uv = ctx.cfg["uv"]
    low_glb = ROOT / "06_uv" / "character_lowpoly_uv.glb"
    ctx.blender_py("blender_uv_chart.py", [low, low_glb, ROOT / "06_uv" / "character_lowpoly_uv.blend", ROOT / "06_uv" / "uv_low",
                                           "--dirs", uv["dirs"], "--min-faces", uv["low_min_faces"],
                                           "--check-res", uv["low_check_res"], "--samples", uv["low_samples"]], "uv_low.log")
    high_glb = ROOT / "06_uv" / "character_highpoly_uv.glb"
    ctx.blender_py("blender_uv_chart.py", [high, high_glb, ROOT / "06_uv" / "character_highpoly_uv.blend", ROOT / "06_uv" / "uv_high",
                                           "--dirs", uv["dirs"], "--min-faces", uv["high_min_faces"], "--no-render"], "uv_high.log")
    checks = {}
    for name in ("uv_low_uv_metrics.json", "uv_high_uv_metrics.json"):
        mf = ROOT / "06_uv" / name
        if not mf.is_file():
            continue
        m = json.loads(mf.read_text(encoding="utf-8"))
        bad = {k: m.get(k) for k in ("uv_inverted_faces", "uv_degenerate_faces", "uv_faces_outside_0_1") if m.get(k, 0)}
        checks[name.removesuffix("_uv_metrics.json")] = {"inverted": m.get("uv_inverted_faces"), "degenerate": m.get("uv_degenerate_faces"),
                                                          "outside": m.get("uv_faces_outside_0_1"), "repaired": m.get("uv_repaired_faces")}
        if bad:
            raise SystemExit(f"UV charting check failed for {name}: {bad} (see {mf})")
    ctx.mark("uv", t0, low="06_uv/character_lowpoly_uv.glb", high="06_uv/character_highpoly_uv.glb",
             low_mb=round(low_glb.stat().st_size / 1e6, 2), high_mb=round(high_glb.stat().st_size / 1e6, 2), checks=checks)


def step_texture(ctx: Ctx):
    t0 = time.time()
    high_uv = ROOT / "06_uv" / "character_highpoly_uv.glb"
    front = ROOT / "02_turnaround" / "front_apose.png"
    outdir = ROOT / "07_texture"
    outdir.mkdir(exist_ok=True)
    if ctx.texture_backend == "modular":
        # Optional high-fidelity pass (07b): 10 albedo views @2048 + Real-ESRGAN + MR @1536 + 8192 Quality bake.
        for src, name in ((high_uv, "cp_highpoly_uv.glb"), (front, "cp_front_apose.png")):
            ctx.stage_in(src, name)
        ctx.run_wf("07b_texture_ultratex_modular.json", timeout=7200)
        tex = ctx.newest("07_texture/modular8k/textured_8k", [".glb"])
        if not tex:
            raise SystemExit("UltraTex Modular textured GLB missing (expected comfyui/output/07_texture/modular8k/textured_8k_*.glb)")
        moddir = outdir / "modular8k"
        moddir.mkdir(exist_ok=True)
        for p in (ctx.out / "07_texture" / "modular8k").glob("*"):
            if p.is_file():
                shutil.copy2(p, moddir / p.name)
        # Same downstream contract as the core pass: 07_texture/character_highpoly_textured.glb feeds the Stage 8 bake.
        dst = outdir / "character_highpoly_textured.glb"
        shutil.copy2(tex, dst)
        ctx.stage_in(dst, "cp_textured.glb")
        contact = ctx.newest("07_texture/modular8k/albedo_contact", [".png"])
        if contact:
            shutil.copy2(contact, ROOT / "previews" / "stage7_modular8k_views_contact.png")
        ctx.blender_py("blender_preview.py", [dst, ROOT / "previews" / "stage7_modular8k", "--views", "front,three_quarter,back",
                                              "--res", "768", "--samples", "24", "--keep-materials", "--exposure", "0.9",
                                              "--json", ROOT / "previews" / "stage7_modular8k_stats.json"],
                       "preview_stage7_modular8k.log", check=False)
        outputs = sorted(p.name for p in moddir.glob("*"))
        ctx.mark("texture", t0, backend="modular", workflow="07b_texture_ultratex_modular.json",
                 glb=str(dst.relative_to(ROOT)), modular_glb=str((moddir / tex.name).relative_to(ROOT)),
                 mb=round(dst.stat().st_size / 1e6, 2), outputs=outputs,
                 views_contact="previews/stage7_modular8k_views_contact.png" if contact else None,
                 highpoly_previews="previews/stage7_modular8k_*.png")
        return
    for src, name in ((high_uv, "cp_highpoly_uv.glb"), (front, "cp_front_apose.png"),
                      (ROOT / "02_turnaround" / "right_side.png", "cp_right_side.png"),
                      (ROOT / "02_turnaround" / "back.png", "cp_back.png"),
                      (ROOT / "02_turnaround" / "left_side.png", "cp_left_side.png")):
        ctx.stage_in(src, name)
    ctx.run_wf("07_texture.json", timeout=7200)
    tex = ctx.newest("07_texture/textured", [".glb"])
    if not tex:
        raise SystemExit("UltraTex textured GLB missing")
    for p in (ctx.out / "07_texture").glob("*"):
        if p.is_file():
            shutil.copy2(p, outdir / p.name)
    dst = outdir / "character_highpoly_textured.glb"
    shutil.copy2(tex, dst)
    ctx.stage_in(dst, "cp_textured.glb")
    # UltraTex view sheet: the 6 generated albedo views in native order (natural sort), labelled with a title.
    pretty = ctx.char.replace("_", " ").title()
    view_sheet = ROOT / "previews" / "stage7_views_sheet.png"
    ctx.run_py("contact_sheets.py", [ctx.out / "07_texture", view_sheet, "--glob", "views_albedo_*.png",
                                     "--order", "", "--sort", "natural", "--cols", "3", "--rows", "2", "--max", "6",
                                     "--cell", "512", "--single", "--title",
                                     f"{pretty} \u2014 UltraTex albedo views (extra_views ON)"], "views_sheet.log")
    shutil.copy2(view_sheet, outdir / "views_sheet.png")
    # Proof render of the textured high-poly model itself (materials kept, AgX +0.9 EV like the final previews).
    ctx.blender_py("blender_preview.py", [dst, ROOT / "previews" / "stage7_highpoly_textured", "--views", "front,three_quarter,back",
                                          "--res", "768", "--samples", "24", "--keep-materials", "--exposure", "0.9",
                                          "--json", ROOT / "previews" / "stage7_highpoly_textured_stats.json"],
                   "preview_stage7_textured.log", check=False)
    maps = sorted(p.name for p in outdir.glob("*.png"))
    ctx.mark("texture", t0, backend="core", workflow="07_texture.json", glb=str(dst.relative_to(ROOT)),
             mb=round(dst.stat().st_size / 1e6, 2), pngs=maps,
             views_sheet="07_texture/views_sheet.png", highpoly_previews="previews/stage7_highpoly_textured_*.png")


def step_bake(ctx: Ctx):
    t0 = time.time()
    textured = ROOT / "07_texture" / "character_highpoly_textured.glb"
    low_uv = ROOT / "06_uv" / "character_lowpoly_uv.glb"
    for src, name in ((textured, "cp_textured.glb"), (low_uv, "cp_lowpoly_uv.glb")):
        ctx.stage_in(src, name)
    ctx.run_wf("08a_bake.json", timeout=3600)
    bdir = ROOT / "08_bake"
    bdir.mkdir(exist_ok=True)
    latest = ctx.out / "LODTailorBakeForger" / "latest"
    if latest.is_dir():
        dst = bdir / "bakeforger_latest"
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(latest, dst)
    maps = {}
    for key in ("basecolor", "normal", "roughness", "metallic"):
        src = ctx.newest(f"08_bake/{key}", [".png"])
        if not src:
            raise SystemExit(f"bake map missing: {key}")
        dst = bdir / f"bake_{key}.png"
        shutil.copy2(src, dst)
        ctx.stage_in(dst, f"cp_{key}.png")
        maps[key] = round(dst.stat().st_size / 1e6, 2)
    # Cycles AO (high -> low), GPU (HIP) with CPU fallback inside the script
    ao = ctx.cfg["ao"]
    ctx.blender_py("blender_bake_ao.py", [textured, low_uv, bdir / "cycles_ao", "--res", ao["res"], "--samples", ao["samples"],
                                          "--distance", ao["distance"], "--cage", ao["cage"]], "bake_ao.log")
    ao_png = bdir / "cycles_ao_ao.png"
    if not ao_png.is_file():
        raise SystemExit("Cycles AO output cycles_ao_ao.png missing")
    ctx.stage_in(ao_png, "cp_ao.png")
    # Deterministic PBR post-pass: dielectric clean-up of the baked roughness/metallic maps (configurable rules).
    # Fixes the two root causes of the "wet plastic" look upstream too: UV GLBs no longer carry a metallicFactor=0
    # placeholder material (blender_uv_chart.py), and the MR pass uses its own extra_views OFF conditioning, so the
    # model's own metallic map now survives BakeForger. This pass only removes residual metal on cloth/skin/glow.
    pp = ctx.cfg.get("pbr_postpass") or {}
    pp_enabled = bool(pp.get("enabled", True))
    rough_src, metal_src = bdir / "bake_roughness.png", bdir / "bake_metallic.png"
    if pp_enabled:
        rules = {k: v for k, v in pp.items() if not k.startswith("_") and k != "enabled"}
        ctx.run_py("pbr_postpass.py", [
            "--basecolor", bdir / "bake_basecolor.png", "--roughness", rough_src, "--metallic", metal_src,
            "--ao", ao_png, "--out-dir", bdir, "--report", bdir / "pbr_postpass_report.json",
            "--rules-json", json.dumps(rules)], "pbr_postpass.log")
        rough_final, metal_final = bdir / "bake_roughness_fixed.png", bdir / "bake_metallic_fixed.png"
        ctx.stage_in(rough_final, "cp_roughness.png")
        ctx.stage_in(metal_final, "cp_metallic.png")
    else:
        rough_final, metal_final = rough_src, metal_src
    # Stage 8 map sheet: the five baked maps side by side for eyeballing (Pillow, no ComfyUI graph change).
    pretty = ctx.char.replace("_", " ").title()
    map_sheet = bdir / "maps_sheet.png"
    ctx.run_py("make_context_sheet.py", [
        f"base colour 4096={bdir / 'bake_basecolor.png'}",
        f"normal 4096={bdir / 'bake_normal.png'}",
        f"roughness 2048={'final' if pp_enabled else 'raw'}={rough_final}",
        f"metallic 2048 (black = non-metal, {'final' if pp_enabled else 'raw'})={metal_final}",
        f"AO 2048 (Cycles)={ao_png}",
        map_sheet, "--cols", "3", "--cell", "512",
        "--title", f"{pretty} \u2014 Stage 8 baked maps (high \u2192 low)",
    ], "maps_sheet.log")
    shutil.copy2(map_sheet, ROOT / "previews" / "stage8_maps_sheet.png")
    # assemble + save
    ctx.run_wf("08b_assemble.json", timeout=1800)
    fin = ctx.newest("08_bake/final_lowpoly", [".glb"])
    if not fin:
        raise SystemExit("assembled low-poly GLB missing")
    dst = bdir / "character_final_textured_lowpoly.glb"
    shutil.copy2(fin, dst)
    ctx.stage_in(dst, "cp_rig_input.glb")
    # Regression guard: material factors must pass the ORM texture through (1.0) and metallic must be non-empty.
    ctx.run_py("pbr_postpass.py", ["--glb", dst, "--report", bdir / "pbr_glb_report.json"], "pbr_glb_check.log")
    ctx.mark("bake", t0, maps_mb=maps, ao_png_mb=round(ao_png.stat().st_size / 1e6, 2),
             maps_sheet="08_bake/maps_sheet.png",
             pbr_postpass=("08_bake/pbr_postpass_report.json" if pp_enabled else "disabled"),
             pbr_glb_report="08_bake/pbr_glb_report.json",
             final_lowpoly=str(dst.relative_to(ROOT)), final_mb=round(dst.stat().st_size / 1e6, 2))


def step_rig(ctx: Ctx):
    t0 = time.time()
    if not (ctx.inp / "cp_rig_input.glb").is_file():
        ctx.stage_in(ROOT / "08_bake" / "character_final_textured_lowpoly.glb", "cp_rig_input.glb")
    ctx.run_wf("09_rig.json", timeout=1800)
    rig = ctx.newest("09_rig/rigged", [".glb"])
    if not rig:
        raise SystemExit("rigged GLB missing")
    dst = ROOT / "09_rig" / "character_rigged.glb"
    shutil.copy2(rig, dst)
    ctx.mark("rig", t0, glb=str(dst.relative_to(ROOT)), mb=round(dst.stat().st_size / 1e6, 2))


def step_animation(ctx: Ctx):
    t0 = time.time()
    rig = ROOT / "09_rig" / "character_rigged.glb"
    if not rig.is_file():
        raise SystemExit("missing 09_rig/character_rigged.glb")
    prefix = ROOT / "10_animation" / ctx.char
    ctx.blender_py("blender_animate.py", [rig, prefix], "animation.log")
    glb = Path(str(prefix) + ".glb")
    if not glb.is_file():
        raise SystemExit("animated GLB missing")
    anim = ctx.cfg["animation"]
    frames = ROOT / "previews" / "anim_frames"
    if frames.exists():
        shutil.rmtree(frames)
    ctx.blender_py("blender_anim_proof.py", [str(prefix) + ".blend", frames, anim["proof_res"], anim["proof_samples"]], "animation_proof.log")
    ctx.run_py("contact_sheets.py", [frames, ROOT / "previews" / "anim_sheet", "--cols", 4, "--max", 36], "contact_sheets.log")
    clips = Path(str(prefix) + "_clips.json")
    ctx.mark("animation", t0, glb=str(glb.relative_to(ROOT)), mb=round(glb.stat().st_size / 1e6, 2),
             clips=str(clips.relative_to(ROOT)) if clips.is_file() else None, proof_frames=len(list(frames.glob("*.png"))))


def step_finalize(ctx: Ctx):
    t0 = time.time()
    final = ROOT / "final"
    final.mkdir(exist_ok=True)
    pairs = [
        (ROOT / "10_animation" / f"{ctx.char}.glb", final / f"{ctx.char}_animated.glb"),
        (ROOT / "10_animation" / f"{ctx.char}_clips.json", final / f"{ctx.char}_clips.json"),
        (ROOT / "09_rig" / "character_rigged.glb", final / f"{ctx.char}_rigged_textured.glb"),
    ]
    copied = {}
    for src, dst in pairs:
        if src.is_file():
            shutil.copy2(src, dst)
            copied[dst.name] = round(dst.stat().st_size / 1e6, 2)
    previews = {}
    if not ctx.args.no_previews:
        jobj = ROOT / "08_bake" / "character_final_textured_lowpoly.glb"
        rig = ROOT / "09_rig" / "character_rigged.glb"
        if jobj.is_file():
            ctx.blender_py("blender_preview.py", [jobj, ROOT / "previews" / "final_textured", "--res", 768, "--samples", 24,
                                                  "--views", "front,three_quarter,back", "--keep-materials", "--exposure", 0.9,
                                                  "--json", ROOT / "previews" / "final_textured_stats.json"], "preview_final.log", check=False)
            previews["textured"] = "previews/final_textured_*.png"
        if rig.is_file():
            ctx.blender_py("blender_preview.py", [rig, ROOT / "previews" / "final_rigged", "--res", 768, "--samples", 24,
                                                  "--views", "front,three_quarter,back", "--keep-materials", "--exposure", 0.9,
                                                  "--json", ROOT / "previews" / "final_rigged_stats.json"], "preview_rigged.log", check=False)
            previews["rigged"] = "previews/final_rigged_*.png"
    ctx.mark("finalize", t0, final=copied, previews=previews)


STEP_FUNCS = {"concept": step_concept, "turnaround": step_turnaround, "image_to_3d": step_image_to_3d, "cleanup": step_cleanup,
              "retopo": step_retopo, "uv": step_uv, "texture": step_texture, "bake": step_bake, "rig": step_rig,
              "animation": step_animation, "finalize": step_finalize}


def select_steps(args, cfg):
    steps = args.only.split(",") if args.only else (cfg["pipeline"].get("steps") or STEPS)
    steps = [s.strip() for s in steps if s.strip()]
    if args.from_step:
        steps = steps[steps.index(args.from_step):]
    if args.to_step:
        steps = steps[:steps.index(args.to_step) + 1]
    bad = [s for s in steps if s not in STEP_FUNCS]
    if bad:
        raise SystemExit(f"unknown steps {bad}; valid: {STEPS}")
    return steps


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=None)
    ap.add_argument("--port", type=int, default=None)
    ap.add_argument("--only", default=None, help="comma separated subset of: " + ",".join(STEPS))
    ap.add_argument("--from", dest="from_step", default=None, choices=STEPS)
    ap.add_argument("--to", dest="to_step", default=None, choices=STEPS)
    ap.add_argument("--retopo", default=None, help="comma separated retopo variants to run: quadriflow,lato2 (default from config: both)")
    ap.add_argument("--lowpoly", default=None, choices=["quadriflow", "lato2"], help="which low-poly variant feeds UV/texture/rig")
    ap.add_argument("--no-previews", action="store_true", help="skip the final Blender preview renders")
    ap.add_argument("--no-server", action="store_true", help="do not start/stop the ComfyUI server automatically")
    ap.add_argument("--keep-server", action="store_true", help="leave the ComfyUI server running afterwards")
    ap.add_argument("--restart-between-steps", action="store_true",
                    help="restart ComfyUI before every step (clean VRAM/RAM per stage; recommended on 16 GB cards with a busy desktop)")
    ap.add_argument("--negative", default=None,
                    help="optional negative prompt for 01_concept + 02a_front_apose (default ''). Needs cfg > 1.0; if --cfg is not "
                         "given, cfg is raised 1.0 -> 3.0 automatically. Ignored by the distilled 02b views and UltraTex")
    ap.add_argument("--cfg", type=float, default=None,
                    help="KSampler cfg for 01_concept + 02a_front_apose (proven default 1.0; negatives need 2.0-4.0)")
    ap.add_argument("--views-negative", default=None,
                    help="EXPERIMENTAL negative prompt for 02b_turnaround_views (Lightning 4-step LoRA is distilled for cfg 1.0); "
                         "if --views-cfg is not given, cfg is raised 1.0 -> 2.0 automatically")
    ap.add_argument("--views-cfg", type=float, default=None,
                    help="EXPERIMENTAL KSampler cfg for 02b_turnaround_views (proven default 1.0)")
    ap.add_argument("--texture", choices=["core", "modular"], default=None,
                    help="texture pass: core (default; proven 07_texture 4096 + extra views ON) or modular (optional "
                         "07b_texture_ultratex_modular: 10 views @2048 + Real-ESRGAN + MR @1536 + 8192 Quality bake; needs "
                         "`python setup.py --only ultratex_modular`; its GLB feeds the same downstream bake). Overrides "
                         "pipeline.texture_backend from config")
    a = ap.parse_args()
    cfg = load_config(a.config)
    ctx = Ctx(cfg, a)
    for d in STAGE_DIRS + ["final", "previews"]:
        (ROOT / d).mkdir(exist_ok=True)
    if not Path(ctx.py).is_file():
        raise SystemExit(f"venv python missing ({ctx.py}); run: python setup.py")
    if not (Path(cfg["comfyui_dir"]) / "main.py").is_file():
        raise SystemExit(f"ComfyUI missing in {cfg['comfyui_dir']}; run: python setup.py")
    steps = select_steps(a, cfg)
    if "texture" in steps and ctx.texture_backend == "modular":
        missing = texture_prereqs(cfg)
        if missing:
            raise SystemExit("texture backend 'modular' needs the optional UltraTex Modular install; missing: "
                             + ", ".join(missing) + "  — run: python setup.py --only ultratex_modular")
    t_all = time.time()
    started = False
    if not a.no_server and not server_up(ctx.port):
        _, out = run([ctx.py, "-I", str(ROOT / "scripts" / "serve.py"), "start", "--port", str(ctx.port)], capture=True)
        print((out or "").strip())
        if not server_up(ctx.port):
            raise SystemExit("ComfyUI server did not start; see logs/comfy_server.log")
        started = True
    print(f"3DFlow-AMD pipeline: {', '.join(steps)}  (port {ctx.port}, blender {ctx.blender}, texture {ctx.texture_backend})", flush=True)
    ctx.results["texture_backend"] = ctx.texture_backend
    gen = ctx.gen
    gen_active = bool(gen["negative_prompt"] or abs(gen["cfg"] - 1.0) > 1e-9 or gen["views_negative_prompt"] or abs(gen["views_cfg"] - 1.0) > 1e-9)
    ctx.results["generation"] = {k: v for k, v in gen.items() if not k.startswith("_")}
    if gen_active:
        print(f"generation overrides: concept/A-pose negative_prompt={gen['negative_prompt']!r} cfg={gen['cfg']}; "
              f"02b views (experimental) negative_prompt={gen['views_negative_prompt']!r} cfg={gen['views_cfg']}", flush=True)
        if gen.get("_auto_cfg"):
            print("  note: negative prompt given without --cfg -> cfg raised 1.0 -> 3.0 (negatives are ignored at cfg 1.0)", flush=True)
        if gen.get("_auto_views_cfg"):
            print("  note: views negative given without --views-cfg -> experimental cfg raised 1.0 -> 2.0 "
                  "(Lightning 4-step LoRA is distilled for cfg 1.0)", flush=True)
        if gen["negative_prompt"] and gen["cfg"] <= 1.0:
            print("  warning: negative prompt is ignored while cfg <= 1.0", flush=True)
        if gen["views_negative_prompt"] and gen["views_cfg"] <= 1.0:
            print("  warning: views negative prompt is ignored while views cfg <= 1.0", flush=True)
    ctx.save_log()
    failed = None
    for si, s in enumerate(steps):
        print(f"== {s}", flush=True)
        try:
            if a.restart_between_steps and not a.no_server and si > 0 and server_up(ctx.port):
                ctx.restart_server()
            STEP_FUNCS[s](ctx)
        except SystemExit as e:
            failed = s
            print(f"STEP FAILED [{s}]: {e}")
            break
    if started and not a.keep_server:
        run([ctx.py, "-I", str(ROOT / "scripts" / "serve.py"), "stop"], check=False, capture=True)
    total = round(time.time() - t_all, 1)
    ctx.results["_total_seconds"] = total
    ctx.results["_steps"] = steps
    ctx.results["_failed"] = failed
    ctx.save_log()
    print(f"DONE in {total}s -> logs/pipeline_run.json" if not failed else f"STOPPED at {failed} after {total}s")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
