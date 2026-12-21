"""One-command runner for the CharacterPipeline-Trellis2 module (input image -> rigged, animated, textured character).

Stage 3 uses ComfyUI's native TRELLIS.2 nodes (core since 0.48) with the Comfy-Org/TRELLIS.2 INT8-convrot weights.
Two independent options:
  --trellis-mode coarse|full   coarse = 512 shape latent only; full = 512 shape + upsample cascade to 1024 (default full)
  --texture builtin|ultratex   builtin = TRELLIS.2 built-in painter at stage 3 (texture slat -> voxel colours -> UV +
                               voxel bake 2048; no UltraTex pass) | ultratex = established 07_texture UltraTex pass
                               (default ultratex)

Usage:
  python scripts/run_pipeline_trellis2.py                       # full + ultratex, config from config.local.json
  python scripts/run_pipeline_trellis2.py --trellis-mode coarse --texture builtin --only trellis2,cleanup
  python scripts/run_pipeline_trellis2.py --trellis-mode full --texture ultratex
  python scripts/run_pipeline_trellis2.py --output-dir trellis2_experiment    (separate output folder, nothing overwritten)
  common flags: --only / --from / --to, --retopo, --lowpoly, --no-previews, --no-server, --keep-server,
                --restart-between-steps, --negative/--cfg/--views-negative/--views-cfg, --port, --config

Steps (in order): concept -> turnaround -> trellis2 -> cleanup -> retopo -> uv -> texture -> bake -> rig -> animation -> finalize

Outputs go to <output_dir>/ (default ./trellis2) with the same stage folders as CharacterPipeline (01_concept ...
10_animation, final, previews); logs go to logs/trellis2/. The graphs are
workflows/CharacterPipeline-Trellis2/api/*.json; inputs are staged as portable `cp_*` files into comfyui/input.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from flowlib import ROOT, blender_exe, comfy_input, comfy_output, load_config, run, server_up, venv_python  # noqa: E402
import comfy_run  # noqa: E402
from run_pipeline import apply_generation_overrides, resolve_generation  # noqa: E402

MODULE_DIR = ROOT / "workflows" / "CharacterPipeline-Trellis2"
API_DIR = MODULE_DIR / "api"
STEPS = ["concept", "turnaround", "trellis2", "cleanup", "retopo", "uv", "texture", "bake", "rig", "animation", "finalize"]

TRELLIS_WORKFLOWS = {
    ("coarse", "ultratex"): "03a_trellis2_coarse_mesh.json",
    ("full", "ultratex"): "03b_trellis2_full_mesh.json",
    ("coarse", "builtin"): "03c_trellis2_coarse_builtin_paint.json",
    ("full", "builtin"): "03d_trellis2_full_builtin_paint.json",
}
TRELLIS_MODELS = [
    "diffusion_models/trellis_2_int8_convrot.safetensors",
    "clip_vision/dino_v3_vit_l.safetensors",
    "vae/trellis_2_shape_vae_bf16.safetensors",
    "vae/trellis_2_texture_vae_bf16.safetensors",
    "background_removal/birefnet.safetensors",
]


def resolve_trellis(cfg: dict, args) -> tuple[str, str]:
    """(mode, texture) from CLI flags -> config trellis2 block -> defaults (full, ultratex)."""
    t = cfg.get("trellis2") or {}
    mode = getattr(args, "trellis_mode", None) or t.get("mode") or "full"
    texture = getattr(args, "texture", None) or t.get("texture") or "ultratex"
    if mode not in ("coarse", "full"):
        raise SystemExit(f"invalid trellis mode '{mode}' (choices: coarse, full)")
    if texture not in ("builtin", "ultratex"):
        raise SystemExit(f"invalid texture backend '{texture}' (choices: builtin, ultratex)")
    return mode, texture


def trellis_prereqs(cfg: dict, texture: str) -> list:
    """Model files the TRELLIS.2 stage needs (the built-in painter additionally needs the texture VAE)."""
    models = Path(cfg["models_dir"])
    need = list(TRELLIS_MODELS)
    if texture != "builtin":
        need.remove("vae/trellis_2_texture_vae_bf16.safetensors")
    return ["models/" + rel for rel in need if not (models / rel).is_file()]


def ultratex_modular_prereqs(cfg: dict) -> list:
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


def rel(p: Path) -> str:
    try:
        return str(Path(p).resolve().relative_to(ROOT))
    except Exception:
        return str(p)


class Ctx:
    def __init__(self, cfg, args):
        self.cfg = cfg
        self.args = args
        self.port = int(args.port or cfg.get("port", 8188))
        self.py = str(venv_python(cfg))
        self.blender = blender_exe(cfg)
        self.inp = comfy_input(cfg)
        self.out = comfy_output(cfg)
        t = cfg.get("trellis2") or {}
        outdir_name = (getattr(args, "output_dir", None) or t.get("output_dir") or "trellis2").strip().strip("/\\")
        self.outroot = (ROOT / outdir_name).resolve()
        self.pv = self.outroot / "previews"
        self.char = (getattr(args, "character", None) or t.get("character")
                     or (cfg["pipeline"].get("character", "cinder_warden") + "_trellis2"))
        self.gen = resolve_generation(cfg, args)
        self.trellis_mode, self.texture_backend = resolve_trellis(cfg, args)
        self.trellis_workflow = TRELLIS_WORKFLOWS[(self.trellis_mode, self.texture_backend)]
        slug = outdir_name.replace("\\", "/").replace("/", "__")
        self.logs = ROOT / "logs" / "trellis2" if slug == "trellis2" else ROOT / "logs" / "trellis2" / slug
        self.logs.mkdir(parents=True, exist_ok=True)
        self.outroot.mkdir(parents=True, exist_ok=True)
        self.pv.mkdir(parents=True, exist_ok=True)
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
    dst = ctx.outroot / "01_concept" / "concept.png"
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    ctx.stage_in(dst, "cp_concept.png")
    ctx.mark("concept", t0, image=rel(dst), source_output=src.name)


def step_turnaround(ctx: Ctx):
    t0 = time.time()
    if not (ctx.inp / "cp_concept.png").is_file():
        ctx.stage_in(ctx.outroot / "01_concept" / "concept.png", "cp_concept.png")
    ctx.run_wf("02a_front_apose.json", timeout=5400)
    src = ctx.newest("02_turnaround/front_apose", [".png"])
    if not src:
        raise SystemExit("turnaround A-pose image missing")
    (ctx.outroot / "02_turnaround").mkdir(parents=True, exist_ok=True)
    front = ctx.outroot / "02_turnaround" / "front_apose.png"
    shutil.copy2(src, front)
    ctx.stage_in(front, "cp_front_apose.png")
    if not ctx.args.no_server:
        ctx.restart_server()
    ctx.run_wf("02b_turnaround_views.json", timeout=5400)
    outs = {"front_apose": rel(front)}
    for name, cp in {"back": "cp_back.png", "right_side": "cp_right_side.png",
                     "three_quarter": "cp_three_quarter.png", "left_side": "cp_left_side.png"}.items():
        src = ctx.newest(f"02_turnaround/{name}", [".png"])
        if not src:
            raise SystemExit(f"turnaround view missing: {name}")
        dst = ctx.outroot / "02_turnaround" / f"{name}.png"
        shutil.copy2(src, dst)
        ctx.stage_in(dst, cp)
        outs[name] = rel(dst)
    pretty = ctx.char.replace("_", " ").title()
    tiles = [f"concept={ctx.outroot / '01_concept' / 'concept.png'}",
             f"front A-pose={front}",
             f"back={ctx.outroot / '02_turnaround' / 'back.png'}",
             f"right side={ctx.outroot / '02_turnaround' / 'right_side.png'}",
             f"three-quarter={ctx.outroot / '02_turnaround' / 'three_quarter.png'}",
             f"left side={ctx.outroot / '02_turnaround' / 'left_side.png'}"]
    sheet = ctx.outroot / "02_turnaround" / "context_sheet.png"
    ctx.run_py("make_context_sheet.py", [*tiles, sheet, "--cols", "3", "--cell", "512",
                                         "--title", f"{pretty} \u2014 context sheet", "--allow-missing"], "context_sheet.log")
    shutil.copy2(sheet, ctx.pv / "context_sheet.png")
    outs["context_sheet"] = rel(sheet)
    ctx.mark("turnaround", t0, images=outs)


def step_trellis2(ctx: Ctx):
    """TRELLIS.2 image-to-3D: front A-pose image -> mesh (coarse or full) + optional built-in painter texture."""
    t0 = time.time()
    front = ctx.outroot / "02_turnaround" / "front_apose.png"
    if not front.is_file():
        raise SystemExit(f"missing input image {front}; run the turnaround step first (or supply 02_turnaround/front_apose.png)")
    ctx.stage_in(front, "cp_trellis2_input.png")
    ctx.run_wf(ctx.trellis_workflow, timeout=7200)
    mesh = ctx.newest("trellis2/03_trellis2/mesh", [".glb"])
    if not mesh:
        raise SystemExit("TRELLIS.2 mesh output missing (expected comfyui/output/trellis2/03_trellis2/mesh_*.glb)")
    d3 = ctx.outroot / "03_trellis2"
    d3.mkdir(parents=True, exist_ok=True)
    mesh_dst = d3 / "character_trellis2_mesh.glb"
    shutil.copy2(mesh, mesh_dst)
    ctx.stage_in(mesh_dst, "cp_refined.glb")
    info = {"workflow": ctx.trellis_workflow, "mode": ctx.trellis_mode, "texture": ctx.texture_backend,
            "mesh": rel(mesh_dst), "mesh_mb": round(mesh_dst.stat().st_size / 1e6, 2),
            "source_output": rel(mesh)}
    if ctx.texture_backend == "builtin":
        tex = ctx.newest("trellis2/03_trellis2/textured", [".glb"])
        if not tex:
            raise SystemExit("TRELLIS.2 built-in painter textured GLB missing (expected comfyui/output/trellis2/03_trellis2/textured_*.glb)")
        tex_dst = d3 / "character_trellis2_textured.glb"
        shutil.copy2(tex, tex_dst)
        info.update({"textured": rel(tex_dst), "textured_mb": round(tex_dst.stat().st_size / 1e6, 2)})
    # Clay proof render of the TRELLIS.2 mesh itself (forced mid-grey material, AgX).
    ctx.blender_py("blender_preview.py", [mesh_dst, ctx.pv / "stage3_trellis2", "--views", "front,three_quarter,back",
                                          "--res", "768", "--samples", "24", "--json", ctx.pv / "stage3_trellis2_stats.json"],
                   "preview_stage3_trellis2.log", check=False)
    if ctx.texture_backend == "builtin":
        ctx.blender_py("blender_preview.py", [d3 / "character_trellis2_textured.glb", ctx.pv / "stage3_trellis2_textured",
                                              "--views", "front,three_quarter,back", "--res", "768", "--samples", "24",
                                              "--keep-materials", "--exposure", "0.9",
                                              "--json", ctx.pv / "stage3_trellis2_textured_stats.json"],
                       "preview_stage3_trellis2_textured.log", check=False)
    ctx.mark("trellis2", t0, **info)


def step_cleanup(ctx: Ctx):
    t0 = time.time()
    if not (ctx.inp / "cp_refined.glb").is_file():
        ctx.stage_in(ctx.outroot / "03_trellis2" / "character_trellis2_mesh.glb", "cp_refined.glb")
    ctx.run_wf("04_cleanup.json", timeout=3600)
    raw = ctx.newest("04_cleanup/clean_raw_300k", [".glb"])
    if not raw:
        raise SystemExit("cleanup raw GLB missing")
    cdir = ctx.outroot / "04_cleanup"
    cdir.mkdir(parents=True, exist_ok=True)
    raw_dst = cdir / "clean_raw_300k.glb"
    clean_dst = cdir / "character_clean_300k.glb"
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
    clean = ctx.outroot / "04_cleanup" / "character_clean_300k.glb"
    if not clean.is_file():
        raise SystemExit("missing 04_cleanup/character_clean_300k.glb")
    ctx.stage_in(clean, "cp_clean_300k.glb")
    rdir = ctx.outroot / "05_retopo"
    rdir.mkdir(parents=True, exist_ok=True)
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
            ctx.blender_py("blender_quadriflow.py", [clean, rdir / "character_lowpoly", "--faces", faces], "retopo_quadriflow.log")
            info["quadriflow"] = {"glb": rel(rdir / "character_lowpoly_quadriflow.glb"), "seconds": round(time.time() - t1, 1)}
        elif v == "lato2":
            ctx.run_wf("05a_retopo_lato2.json", timeout=3600)
            lato = ctx.newest("05_retopo/lato2", [".glb"])
            if not lato:
                raise SystemExit("LATO.2 output GLB missing under comfyui/output/05_retopo")
            dst = rdir / "character_lowpoly_lato2.glb"
            shutil.copy2(lato, dst)
            info["lato2"] = {"glb": rel(dst), "seconds": round(time.time() - t1, 1)}
        else:
            raise SystemExit(f"unknown retopo variant: {v}")
    chosen = ctx.args.lowpoly or ctx.cfg["pipeline"].get("lowpoly_for_texture", "quadriflow")
    if chosen not in info:
        if ctx.args.retopo or ctx.cfg["pipeline"].get("retopo_variants") != ["quadriflow", "lato2"]:
            raise SystemExit(f"lowpoly variant '{chosen}' was not produced in this run ({list(info)})")
        info[chosen] = {"glb": rel(rdir / f"character_lowpoly_{chosen}.glb"), "seconds": None, "from_previous_run": True}
    info["chosen"] = chosen
    ctx.mark("retopo", t0, **info)


def lowpoly_path(ctx: Ctx) -> Path:
    chosen = ctx.args.lowpoly or ctx.cfg["pipeline"].get("lowpoly_for_texture", "quadriflow")
    return ctx.outroot / "05_retopo" / f"character_lowpoly_{chosen}.glb"


def step_uv(ctx: Ctx):
    t0 = time.time()
    low = lowpoly_path(ctx)
    high = ctx.outroot / "04_cleanup" / "character_clean_300k.glb"
    for p in (low, high):
        if not p.is_file():
            raise SystemExit(f"missing input {p}")
    uv = ctx.cfg["uv"]
    udir = ctx.outroot / "06_uv"
    udir.mkdir(parents=True, exist_ok=True)
    low_glb = udir / "character_lowpoly_uv.glb"
    ctx.blender_py("blender_uv_chart.py", [low, low_glb, udir / "character_lowpoly_uv.blend", udir / "uv_low",
                                           "--dirs", uv["dirs"], "--min-faces", uv["low_min_faces"],
                                           "--check-res", uv["low_check_res"], "--samples", uv["low_samples"]], "uv_low.log")
    high_glb = udir / "character_highpoly_uv.glb"
    ctx.blender_py("blender_uv_chart.py", [high, high_glb, udir / "character_highpoly_uv.blend", udir / "uv_high",
                                           "--dirs", uv["dirs"], "--min-faces", uv["high_min_faces"], "--no-render"], "uv_high.log")
    checks = uv_metric_gate(udir)
    ctx.mark("uv", t0, low=rel(low_glb), high=rel(high_glb),
             low_mb=round(low_glb.stat().st_size / 1e6, 2), high_mb=round(high_glb.stat().st_size / 1e6, 2), checks=checks)


def uv_metric_gate(udir: Path) -> dict:
    """Fail the stage if the UV charting metrics report inverted/degenerate or out-of-atlas faces."""
    checks = {}
    for name in ("uv_low_uv_metrics.json", "uv_high_uv_metrics.json"):
        mf = udir / name
        if not mf.is_file():
            continue
        m = json.loads(mf.read_text(encoding="utf-8"))
        bad = {k: m.get(k) for k in ("uv_inverted_faces", "uv_degenerate_faces", "uv_faces_outside_0_1") if m.get(k, 0)}
        checks[name.removesuffix("_uv_metrics.json")] = {"inverted": m.get("uv_inverted_faces"), "degenerate": m.get("uv_degenerate_faces"),
                                                          "outside": m.get("uv_faces_outside_0_1"), "repaired": m.get("uv_repaired_faces")}
        if bad:
            raise SystemExit(f"UV charting check failed for {name}: {bad} (see {mf})")
    return checks


def step_texture(ctx: Ctx):
    t0 = time.time()
    high_uv = ctx.outroot / "06_uv" / "character_highpoly_uv.glb"
    front = ctx.outroot / "02_turnaround" / "front_apose.png"
    outdir = ctx.outroot / "07_texture"
    outdir.mkdir(parents=True, exist_ok=True)
    pretty = ctx.char.replace("_", " ").title()
    if ctx.texture_backend == "builtin":
        # TRELLIS.2 built-in painter already textured the mesh at stage 03 (UnwrapMesh + voxel bake 2048). The downstream
        # contract for Stage 8 is identical: 07_texture/character_highpoly_textured.glb holds the textured high-poly mesh.
        src_tex = ctx.outroot / "03_trellis2" / "character_trellis2_textured.glb"
        if not src_tex.is_file():
            raise SystemExit(f"builtin painter output missing ({src_tex}); run the trellis2 step with --texture builtin first")
        dst = outdir / "character_highpoly_textured.glb"
        shutil.copy2(src_tex, dst)
        ctx.stage_in(dst, "cp_textured.glb")
        ctx.blender_py("blender_preview.py", [dst, ctx.pv / "stage7_highpoly_textured", "--views", "front,three_quarter,back",
                                              "--res", "768", "--samples", "24", "--keep-materials", "--exposure", "0.9",
                                              "--json", ctx.pv / "stage7_highpoly_textured_stats.json"],
                       "preview_stage7_textured.log", check=False)
        ctx.mark("texture", t0, backend="builtin", workflow=ctx.trellis_workflow, glb=rel(dst),
                 mb=round(dst.stat().st_size / 1e6, 2),
                 note="TRELLIS.2 built-in painter (stage 03 UnwrapMesh 2048 + BakeTextureFromVoxel 2048); UltraTex pass skipped",
                 highpoly_previews=rel(ctx.pv) + "/stage7_highpoly_textured_*.png")
        return
    variant = (ctx.cfg.get("trellis2") or {}).get("ultratex_variant", "core")
    if variant == "modular":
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
        dst = outdir / "character_highpoly_textured.glb"
        shutil.copy2(tex, dst)
        ctx.stage_in(dst, "cp_textured.glb")
        contact = ctx.newest("07_texture/modular8k/albedo_contact", [".png"])
        if contact:
            shutil.copy2(contact, ctx.pv / "stage7_modular8k_views_contact.png")
        ctx.blender_py("blender_preview.py", [dst, ctx.pv / "stage7_modular8k", "--views", "front,three_quarter,back",
                                              "--res", "768", "--samples", "24", "--keep-materials", "--exposure", "0.9",
                                              "--json", ctx.pv / "stage7_modular8k_stats.json"],
                       "preview_stage7_modular8k.log", check=False)
        outputs = sorted(p.name for p in moddir.glob("*"))
        ctx.mark("texture", t0, backend="ultratex_modular", workflow="07b_texture_ultratex_modular.json",
                 glb=rel(dst), modular_glb=rel(moddir / tex.name),
                 mb=round(dst.stat().st_size / 1e6, 2), outputs=outputs,
                 views_contact=(rel(ctx.pv / "stage7_modular8k_views_contact.png") if contact else None),
                 highpoly_previews=rel(ctx.pv) + "/stage7_modular8k_*.png")
        return
    for src, name in ((high_uv, "cp_highpoly_uv.glb"), (front, "cp_front_apose.png"),
                      (ctx.outroot / "02_turnaround" / "right_side.png", "cp_right_side.png"),
                      (ctx.outroot / "02_turnaround" / "back.png", "cp_back.png"),
                      (ctx.outroot / "02_turnaround" / "left_side.png", "cp_left_side.png")):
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
    view_sheet = ctx.pv / "stage7_views_sheet.png"
    ctx.run_py("contact_sheets.py", [ctx.out / "07_texture", view_sheet, "--glob", "views_albedo_*.png",
                                     "--order", "", "--sort", "natural", "--cols", "3", "--rows", "2", "--max", "6",
                                     "--cell", "512", "--single", "--title",
                                     f"{pretty} \u2014 UltraTex albedo views (extra_views ON)"], "views_sheet.log")
    shutil.copy2(view_sheet, outdir / "views_sheet.png")
    ctx.blender_py("blender_preview.py", [dst, ctx.pv / "stage7_highpoly_textured", "--views", "front,three_quarter,back",
                                          "--res", "768", "--samples", "24", "--keep-materials", "--exposure", "0.9",
                                          "--json", ctx.pv / "stage7_highpoly_textured_stats.json"],
                   "preview_stage7_textured.log", check=False)
    maps = sorted(p.name for p in outdir.glob("*.png"))
    ctx.mark("texture", t0, backend="ultratex", workflow="07_texture.json", glb=rel(dst),
             mb=round(dst.stat().st_size / 1e6, 2), pngs=maps,
             views_sheet=rel(outdir / "views_sheet.png"),
             highpoly_previews=rel(ctx.pv) + "/stage7_highpoly_textured_*.png")


def step_bake(ctx: Ctx):
    t0 = time.time()
    textured = ctx.outroot / "07_texture" / "character_highpoly_textured.glb"
    low_uv = ctx.outroot / "06_uv" / "character_lowpoly_uv.glb"
    for src, name in ((textured, "cp_textured.glb"), (low_uv, "cp_lowpoly_uv.glb")):
        ctx.stage_in(src, name)
    ctx.run_wf("08a_bake.json", timeout=3600)
    bdir = ctx.outroot / "08_bake"
    bdir.mkdir(parents=True, exist_ok=True)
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
    ao = ctx.cfg["ao"]
    ctx.blender_py("blender_bake_ao.py", [textured, low_uv, bdir / "cycles_ao", "--res", ao["res"], "--samples", ao["samples"],
                                          "--distance", ao["distance"], "--cage", ao["cage"]], "bake_ao.log")
    ao_png = bdir / "cycles_ao_ao.png"
    if not ao_png.is_file():
        raise SystemExit("Cycles AO output cycles_ao_ao.png missing")
    ctx.stage_in(ao_png, "cp_ao.png")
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
    shutil.copy2(map_sheet, ctx.pv / "stage8_maps_sheet.png")
    ctx.run_wf("08b_assemble.json", timeout=1800)
    fin = ctx.newest("08_bake/final_lowpoly", [".glb"])
    if not fin:
        raise SystemExit("assembled low-poly GLB missing")
    dst = bdir / "character_final_textured_lowpoly.glb"
    shutil.copy2(fin, dst)
    ctx.stage_in(dst, "cp_rig_input.glb")
    ctx.run_py("pbr_postpass.py", ["--glb", dst, "--report", bdir / "pbr_glb_report.json"], "pbr_glb_check.log")
    ctx.mark("bake", t0, maps_mb=maps, ao_png_mb=round(ao_png.stat().st_size / 1e6, 2),
             maps_sheet=rel(map_sheet),
             pbr_postpass=(rel(bdir / "pbr_postpass_report.json") if pp_enabled else "disabled"),
             pbr_glb_report=rel(bdir / "pbr_glb_report.json"),
             final_lowpoly=rel(dst), final_mb=round(dst.stat().st_size / 1e6, 2))


def step_rig(ctx: Ctx):
    t0 = time.time()
    if not (ctx.inp / "cp_rig_input.glb").is_file():
        ctx.stage_in(ctx.outroot / "08_bake" / "character_final_textured_lowpoly.glb", "cp_rig_input.glb")
    ctx.run_wf("09_rig.json", timeout=1800)
    rig = ctx.newest("09_rig/rigged", [".glb"])
    if not rig:
        raise SystemExit("rigged GLB missing")
    rdir = ctx.outroot / "09_rig"
    rdir.mkdir(parents=True, exist_ok=True)
    dst = rdir / "character_rigged.glb"
    shutil.copy2(rig, dst)
    ctx.mark("rig", t0, glb=rel(dst), mb=round(dst.stat().st_size / 1e6, 2))


def step_animation(ctx: Ctx):
    t0 = time.time()
    rig = ctx.outroot / "09_rig" / "character_rigged.glb"
    if not rig.is_file():
        raise SystemExit("missing 09_rig/character_rigged.glb")
    adir = ctx.outroot / "10_animation"
    adir.mkdir(parents=True, exist_ok=True)
    prefix = adir / ctx.char
    ctx.blender_py("blender_animate.py", [rig, prefix], "animation.log")
    glb = Path(str(prefix) + ".glb")
    if not glb.is_file():
        raise SystemExit("animated GLB missing")
    anim = ctx.cfg["animation"]
    frames = ctx.pv / "anim_frames"
    if frames.exists():
        shutil.rmtree(frames)
    ctx.blender_py("blender_anim_proof.py", [str(prefix) + ".blend", frames, anim["proof_res"], anim["proof_samples"]], "animation_proof.log")
    ctx.run_py("contact_sheets.py", [frames, ctx.pv / "anim_sheet", "--cols", 4, "--max", 36], "contact_sheets.log")
    clips = Path(str(prefix) + "_clips.json")
    ctx.mark("animation", t0, glb=rel(glb), mb=round(glb.stat().st_size / 1e6, 2),
             clips=rel(clips) if clips.is_file() else None, proof_frames=len(list(frames.glob("*.png"))))


def step_finalize(ctx: Ctx):
    t0 = time.time()
    final = ctx.outroot / "final"
    final.mkdir(exist_ok=True)
    pairs = [
        (ctx.outroot / "10_animation" / f"{ctx.char}.glb", final / f"{ctx.char}_animated.glb"),
        (ctx.outroot / "10_animation" / f"{ctx.char}_clips.json", final / f"{ctx.char}_clips.json"),
        (ctx.outroot / "09_rig" / "character_rigged.glb", final / f"{ctx.char}_rigged_textured.glb"),
        (ctx.outroot / "03_trellis2" / "character_trellis2_mesh.glb", final / f"{ctx.char}_trellis2_mesh.glb"),
        (ctx.outroot / "03_trellis2" / "character_trellis2_textured.glb", final / f"{ctx.char}_trellis2_textured_highpoly.glb"),
    ]
    copied = {}
    for src, dst in pairs:
        if src.is_file():
            shutil.copy2(src, dst)
            copied[dst.name] = round(dst.stat().st_size / 1e6, 2)
    previews = {}
    if not ctx.args.no_previews:
        jobj = ctx.outroot / "08_bake" / "character_final_textured_lowpoly.glb"
        rig = ctx.outroot / "09_rig" / "character_rigged.glb"
        if jobj.is_file():
            ctx.blender_py("blender_preview.py", [jobj, ctx.pv / "final_textured", "--res", 768, "--samples", 24,
                                                  "--views", "front,three_quarter,back", "--keep-materials", "--exposure", 0.9,
                                                  "--json", ctx.pv / "final_textured_stats.json"], "preview_final.log", check=False)
            previews["textured"] = rel(ctx.pv) + "/final_textured_*.png"
        if rig.is_file():
            ctx.blender_py("blender_preview.py", [rig, ctx.pv / "final_rigged", "--res", 768, "--samples", 24,
                                                  "--views", "front,three_quarter,back", "--keep-materials", "--exposure", 0.9,
                                                  "--json", ctx.pv / "final_rigged_stats.json"], "preview_rigged.log", check=False)
            previews["rigged"] = rel(ctx.pv) + "/final_rigged_*.png"
    ctx.mark("finalize", t0, final=copied, previews=previews)


STEP_FUNCS = {"concept": step_concept, "turnaround": step_turnaround, "trellis2": step_trellis2, "cleanup": step_cleanup,
              "retopo": step_retopo, "uv": step_uv, "texture": step_texture, "bake": step_bake, "rig": step_rig,
              "animation": step_animation, "finalize": step_finalize}


def select_steps(args, cfg):
    steps = args.only.split(",") if args.only else ((cfg.get("trellis2") or {}).get("steps") or STEPS)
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
    ap.add_argument("--trellis-mode", choices=["coarse", "full"], default=None,
                    help="TRELLIS.2 shape mode: coarse (512 shape latent only, no cascade) or full (512 + upsample cascade "
                         "to 1024, default). Overrides trellis2.mode from config")
    ap.add_argument("--texture", choices=["builtin", "ultratex"], default=None,
                    help="TRELLIS.2 module texturing: builtin (TRELLIS.2 built-in painter at stage 03: texture slat -> voxel "
                         "colours -> UV + voxel bake 2048; UltraTex skipped) or ultratex (07_texture UltraTex pass, default). "
                         "Overrides trellis2.texture from config")
    ap.add_argument("--output-dir", default=None,
                    help="module output folder relative to the repo root (default trellis2 / trellis2.output_dir)")
    ap.add_argument("--character", default=None,
                    help="character name used for animation/final file names (default <pipeline.character>_trellis2)")
    ap.add_argument("--retopo", default=None, help="comma separated retopo variants to run: quadriflow,lato2 (default from config: both)")
    ap.add_argument("--lowpoly", default=None, choices=["quadriflow", "lato2"], help="which low-poly variant feeds UV/texture/rig")
    ap.add_argument("--no-previews", action="store_true", help="skip the final Blender preview renders")
    ap.add_argument("--no-server", action="store_true", help="do not start/stop the ComfyUI server automatically")
    ap.add_argument("--keep-server", action="store_true", help="leave the ComfyUI server running afterwards")
    ap.add_argument("--restart-between-steps", action="store_true",
                    help="restart ComfyUI before every step (clean VRAM/RAM per stage)")
    ap.add_argument("--negative", default=None, help="optional negative prompt for 01_concept + 02a_front_apose (needs cfg > 1.0)")
    ap.add_argument("--cfg", type=float, default=None, help="KSampler cfg for 01_concept + 02a_front_apose (proven default 1.0)")
    ap.add_argument("--views-negative", default=None, help="EXPERIMENTAL negative prompt for 02b_turnaround_views")
    ap.add_argument("--views-cfg", type=float, default=None, help="EXPERIMENTAL KSampler cfg for 02b_turnaround_views")
    a = ap.parse_args()
    cfg = load_config(a.config)
    ctx = Ctx(cfg, a)
    if not Path(ctx.py).is_file():
        raise SystemExit(f"venv python missing ({ctx.py}); run: python setup.py")
    if not (Path(cfg["comfyui_dir"]) / "main.py").is_file():
        raise SystemExit(f"ComfyUI missing in {cfg['comfyui_dir']}; run: python setup.py")
    steps = select_steps(a, cfg)
    if "trellis2" in steps:
        missing = trellis_prereqs(cfg, ctx.texture_backend)
        if missing:
            raise SystemExit("TRELLIS.2 stage needs the optional trellis2 model pack; missing: " + ", ".join(missing)
                             + "  — run: python setup.py --only trellis2")
    if "texture" in steps and ctx.texture_backend == "ultratex" and (cfg.get("trellis2") or {}).get("ultratex_variant") == "modular":
        missing = ultratex_modular_prereqs(cfg)
        if missing:
            raise SystemExit("ultratex variant 'modular' needs the optional UltraTex Modular install; missing: "
                             + ", ".join(missing) + "  — run: python setup.py --only ultratex_modular")
    t_all = time.time()
    started = False
    if not a.no_server and not server_up(ctx.port):
        _, out = run([ctx.py, "-I", str(ROOT / "scripts" / "serve.py"), "start", "--port", str(ctx.port)], capture=True)
        print((out or "").strip())
        if not server_up(ctx.port):
            raise SystemExit("ComfyUI server did not start; see logs/comfy_server.log")
        started = True
    print(f"CharacterPipeline-Trellis2: steps {', '.join(steps)}  (mode {ctx.trellis_mode}, texture {ctx.texture_backend}, "
          f"workflow {ctx.trellis_workflow}, output {rel(ctx.outroot)}, port {ctx.port})", flush=True)
    ctx.results["module"] = {"trellis_mode": ctx.trellis_mode, "texture_backend": ctx.texture_backend,
                             "trellis_workflow": ctx.trellis_workflow, "output_dir": rel(ctx.outroot),
                             "character": ctx.char}
    gen = ctx.gen
    gen_active = bool(gen["negative_prompt"] or abs(gen["cfg"] - 1.0) > 1e-9 or gen["views_negative_prompt"] or abs(gen["views_cfg"] - 1.0) > 1e-9)
    ctx.results["generation"] = {k: v for k, v in gen.items() if not k.startswith("_")}
    if gen_active:
        print(f"generation overrides: concept/A-pose negative_prompt={gen['negative_prompt']!r} cfg={gen['cfg']}; "
              f"02b views (experimental) negative_prompt={gen['views_negative_prompt']!r} cfg={gen['views_cfg']}", flush=True)
        if gen.get("_auto_cfg"):
            print("  note: negative prompt given without --cfg -> cfg raised 1.0 -> 3.0", flush=True)
        if gen.get("_auto_views_cfg"):
            print("  note: views negative given without --views-cfg -> experimental cfg raised 1.0 -> 2.0", flush=True)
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
    print(f"DONE in {total}s -> {rel(ctx.run_log)}" if not failed else f"STOPPED at {failed} after {total}s")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
