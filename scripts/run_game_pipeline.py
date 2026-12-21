"""Deterministic asset-side runner for the GodotGamePipeline module (ComfyUI concepts/hero/assets + Blender cleanup/terrain).

Usage:
  python scripts/run_game_pipeline.py --project <project_dir> [--template <game_template.json>]
      [--only validate,design,concepts,hero_design,hero_tpose,hero_mesh,assets,cleanup,terrain,lineup]
      [--asset ID] [--texture default|core|modular] [--takes N] [--seed N] [--hero-concept PATH]
      [--no-previews] [--no-server] [--keep-server] [--port 8188] [--blender-path PATH] [--config PATH]

The project folder holds game_template.json, game-design.md, concepts/, hero/, props/, game_pipeline/ (logs) and the
Godot project (game/ by default). ComfyUI graphs are this repository's workflows/GodotGamePipeline/api/*.json; inputs
are staged as portable `cp_*` names into the repository's ComfyUI input folder. Stage prompts 01-10 (AI/LLM-driven game
design, Godot level/gameplay/playtest through Godot MCP tools) are separate from this deterministic asset runner.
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
import game_template as gt  # noqa: E402

API_DIR = ROOT / "workflows" / "GodotGamePipeline" / "api"
STEPS = ["validate", "design", "concepts", "hero_design", "hero_tpose", "hero_mesh", "weapon_fit", "assets", "cleanup", "terrain", "lineup"]


class Ctx:
    def __init__(self, cfg, args, project: Path, template: dict):
        self.cfg = cfg; self.args = args; self.project = project; self.tpl = template
        self.port = int(args.port or cfg.get("port", 8188))
        self.py = str(venv_python(cfg))
        self.blender = args.blender_path or blender_exe(cfg)
        self.inp = comfy_input(cfg); self.out = comfy_output(cfg)
        self.only = [s.strip() for s in args.only.split(",") if s.strip()] if args.only else STEPS
        self.logdir = project / template.get("pipeline", {}).get("output_dir", "game_pipeline")
        self.logdir.mkdir(parents=True, exist_ok=True)
        self.results = {}
        self.log_file = self.logdir / "runner_log.json"

    def save(self):
        self.log_file.write_text(json.dumps(self.results, indent=2) + "\n", encoding="utf-8")

    def stage_in(self, src: Path, name: str):
        if not Path(src).is_file():
            raise SystemExit(f"missing input for ComfyUI: {src}")
        self.inp.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, self.inp / name)

    def newest(self, prefix: str, exts=(".png", ".glb")) -> Path | None:
        base = self.out / prefix
        cands = []
        for ext in exts:
            cands += [p for p in base.parent.glob(base.name + "_*" + ext) if p.is_file()]
        return max(cands, key=lambda p: p.stat().st_mtime) if cands else None

    def run_wf(self, name: str, timeout=3600, tag="") -> dict:
        wf = json.loads((API_DIR / name).read_text(encoding="utf-8"))
        wf = comfy_run.patch_workflow(wf, blender_path=self.blender if self.blender != "blender" else None)
        t0 = time.time()
        entry = comfy_run.run_workflow(wf, port=self.port, timeout=timeout, tag=tag or name)
        print(f"  [{name}] {time.time()-t0:.1f}s", flush=True)
        entry["_elapsed"] = round(time.time() - t0, 1)
        return entry

    def blender_py(self, script: str, args: list, log_name: str, check=True):
        cmd = [self.blender, "--background", "--factory-startup", "--python", str(ROOT / "scripts" / script), "--", *map(str, args)]
        log = self.logdir / log_name
        rc, out = run(cmd, check=check, capture=True, log_path=log)
        for line in (out or "").splitlines():
            if any(k in line for k in ("STATS", "IMGSTATS", "Traceback", "ERROR", "Terrain")):
                print("   ", line[:240], flush=True)
        return rc, out


def patch_concept(wf, prompt, negative, seed, prefix, size=1024, steps=None, cfg=None, sampler=None, scheduler=None):
    wf["5"]["inputs"]["prompt"] = prompt
    wf["5"]["inputs"]["negative_prompt"] = negative
    wf["5"]["inputs"]["resolution"] = int(size)
    wf["6"]["inputs"]["width"] = int(size); wf["6"]["inputs"]["height"] = int(size)
    wf["7"]["inputs"]["seed"] = int(seed)
    if steps: wf["7"]["inputs"]["steps"] = int(steps)
    if cfg is not None: wf["7"]["inputs"]["cfg"] = float(cfg)
    if sampler: wf["7"]["inputs"]["sampler_name"] = sampler
    if scheduler: wf["7"]["inputs"]["scheduler"] = scheduler
    wf["9"]["inputs"]["filename_prefix"] = prefix
    return wf


def step_validate(ctx: Ctx):
    errs = gt.validate_template(ctx.tpl)
    if errs:
        raise SystemExit("template invalid: " + "; ".join(errs[:8]))
    ctx.results["validate"] = {"ok": True, "template": ctx.tpl.get("template_name")}


def step_design(ctx: Ctx):
    out = ctx.project / "game-design.md"
    out.write_text(gt.render_design(ctx.tpl), encoding="utf-8")
    ctx.results["design"] = {"game_design": str(out.relative_to(ctx.project)), "lines": len(out.read_text(encoding="utf-8").splitlines())}


def _selected_assets(ctx: Ctx):
    assets = ctx.tpl.get("assets", [])
    if ctx.args.asset:
        wanted = [x.strip() for x in ctx.args.asset.split(",") if x.strip()]
        assets = [a for a in assets if a["id"] in wanted or a.get("name") in wanted]
        if not assets:
            raise SystemExit(f"no assets match {wanted}")
    return assets


def step_concepts(ctx: Ctx):
    t = ctx.tpl; gen = t["generation"]; st = t["style"]
    concepts = ctx.project / "concepts"; concepts.mkdir(exist_ok=True)
    takes = int(ctx.args.takes or gen.get("takes_per_asset", 1))
    info = {}
    prompt_lines = ["# Concept prompts", ""]
    for idx, a in enumerate(t["assets"]):
        if ctx.args.asset and a["id"] not in [x.strip() for x in ctx.args.asset.split(",")] and a.get("name") not in [x.strip() for x in ctx.args.asset.split(",")]:
            continue
        prompt = gt.asset_prompt(t, a)
        prompt_lines += [f"## {a['id']} — {a['name']}", "", "```text", prompt, "```", "", f"Negative: `{st['negative_prompt']}`", ""]
        base_seed = int(a.get("seed", gen["seed_base"] + idx * 100))
        got = []
        for take in range(takes):
            wf = json.loads((API_DIR / t["pipeline"]["concept_workflow"]).read_text(encoding="utf-8"))
            prefix = f"game/concepts/{a['id']}_t{take}"
            seed = base_seed + take
            wf = patch_concept(wf, prompt, st["negative_prompt"], seed, prefix, size=int(gen.get("concept_size", 1024)),
                               steps=gen.get("concept_steps"), cfg=gen.get("concept_cfg"), sampler=gen.get("sampler"), scheduler=gen.get("scheduler"))
            t0 = time.time()
            comfy_run.run_workflow(wf, port=ctx.port, timeout=1800, tag=f"concept:{a['id']}:t{take}")
            src = ctx.newest(prefix, (".png",))
            if not src:
                raise SystemExit(f"concept output missing for {a['id']} take {take}")
            dst = concepts / (f"{a['id']}.png" if take == 0 else f"{a['id']}_take{take + 1}.png")
            shutil.copy2(src, dst)
            got.append({"file": str(dst.relative_to(ctx.project)), "seed": seed, "seconds": round(time.time() - t0, 1), "source": src.name})
            print(f"  concept {a['id']} take {take + 1}: {dst.name} ({got[-1]['seconds']}s)", flush=True)
        info[a["id"]] = got
    (concepts / "prompts.md").write_text("\n".join(prompt_lines) + "\n", encoding="utf-8")
    ctx.results["concepts"] = info


def _run_hero_concept(ctx: Ctx, prompt, seed, prefix, dst: Path, tag: str):
    gen = ctx.tpl["generation"]; st = ctx.tpl["style"]
    wf = json.loads((API_DIR / ctx.tpl["pipeline"]["concept_workflow"]).read_text(encoding="utf-8"))
    wf = patch_concept(wf, prompt, st["negative_prompt"], seed, prefix, size=int(gen.get("concept_size", 1024)),
                       steps=gen.get("concept_steps"), cfg=gen.get("concept_cfg"), sampler=gen.get("sampler"), scheduler=gen.get("scheduler"))
    t0 = time.time()
    comfy_run.run_workflow(wf, port=ctx.port, timeout=1800, tag=tag)
    src = ctx.newest(prefix, (".png",))
    if not src:
        raise SystemExit(f"hero concept output missing: {prefix}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return {"file": str(dst.relative_to(ctx.project)), "seed": seed, "seconds": round(time.time() - t0, 1)}


def step_hero_design(ctx: Ctx):
    hero = ctx.tpl["hero"]
    prompt = gt.hero_prompt(ctx.tpl)
    seeds = hero.get("concept_seeds") or [ctx.tpl["generation"]["seed_base"] + i for i in range(4)]
    n = int(ctx.args.takes or len(seeds))
    out = {}
    for i in range(min(n, len(seeds))):
        dst = ctx.project / "hero" / "concepts" / f"hero_design_{i + 1:02d}.png"
        out[f"design_{i + 1:02d}"] = _run_hero_concept(ctx, prompt, seeds[i], f"game/hero/design_{i + 1:02d}", dst, f"hero_design:{i + 1}")
    ctx.results["hero_design"] = out


def step_hero_tpose(ctx: Ctx):
    hero = ctx.tpl["hero"]; tpl = ctx.tpl
    cand = Path(ctx.args.hero_concept) if ctx.args.hero_concept else ctx.project / "hero" / "concepts" / "hero_concept.png"
    if not cand.is_file():
        cand = ctx.project / "hero" / "concepts" / "hero_design_01.png"
    if not cand.is_file():
        raise SystemExit(f"hero concept image not found ({cand}); run hero_design first or pass --hero-concept")
    ctx.stage_in(cand, "cp_hero_concept.png")
    wf = json.loads((API_DIR / tpl["pipeline"]["hero_tpose_workflow"]).read_text(encoding="utf-8"))
    wf["13"]["inputs"]["prompt"] = hero["tpose_edit_prompt"]
    wf["14"]["inputs"]["prompt"] = hero["tpose_negative_prompt"]
    seeds = hero.get("tpose_seeds") or [2026110401]
    seed = int(ctx.args.seed) if ctx.args.seed is not None else int(seeds[0])
    prefix = "game/hero/hero_tpose"
    wf["17"]["inputs"]["seed"] = seed
    if ctx.args.takes and int(ctx.args.takes) > 1:
        results = []
        for take in range(int(ctx.args.takes)):
            s = (int(ctx.args.seed) + take) if ctx.args.seed is not None else int(seeds[take % len(seeds)])
            wf["17"]["inputs"]["seed"] = s; wf["19"]["inputs"]["filename_prefix"] = f"game/hero/hero_tpose_t{take}"
            t0 = time.time(); comfy_run.run_workflow(wf, port=ctx.port, timeout=1800, tag=f"hero_tpose:t{take}")
            src = ctx.newest(f"game/hero/hero_tpose_t{take}", (".png",))
            dst = ctx.project / "hero" / "concepts" / (f"hero_tpose.png" if take == 0 else f"hero_tpose_take{take + 1}.png")
            dst.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(src, dst)
            results.append({"file": str(dst.relative_to(ctx.project)), "seed": s, "seconds": round(time.time() - t0, 1)})
        ctx.results["hero_tpose"] = {"source_hero_concept": str(cand.relative_to(ctx.project)), "takes": results}
    else:
        wf["19"]["inputs"]["filename_prefix"] = prefix
        t0 = time.time(); comfy_run.run_workflow(wf, port=ctx.port, timeout=1800, tag="hero_tpose")
        src = ctx.newest(prefix, (".png",))
        if not src:
            raise SystemExit("hero T-pose output missing")
        dst = ctx.project / "hero" / "concepts" / "hero_tpose.png"
        dst.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(src, dst)
        ctx.results["hero_tpose"] = {"source_hero_concept": str(cand.relative_to(ctx.project)), "file": str(dst.relative_to(ctx.project)),
                                     "seed": seed, "seconds": round(time.time() - t0, 1), "source": src.name}


def _run_asset_workflow(ctx: Ctx, input_image: Path, target_tris: int, backend: str, asset_key: str, out_glb: Path, extra_params: dict | None = None,
                        preview_prefix: Path | None = None, log_name: str = "assets.log"):
    tpl = ctx.tpl; pl = tpl["pipeline"]
    backend = backend if backend in ("core", "modular") else pl.get("texture_backend", "core")
    wf_name = pl["lowpoly_workflow_core"] if backend == "core" else pl["lowpoly_workflow_modular"]
    wf = json.loads((API_DIR / wf_name).read_text(encoding="utf-8"))
    wf["124"]["inputs"]["target_tris"] = int(target_tris)
    for k, v in (extra_params or {}).items():
        if isinstance(v, dict) and k in wf:
            wf[k]["inputs"].update(v)
        elif k == "relative_voxel_size":
            wf["124"]["inputs"]["relative_voxel_size"] = float(v)
    # isolate this asset's outputs by prefix
    prefixes = {"155": f"game/assets/{asset_key}_final", "150": f"game/texture/{asset_key}_basecolor", "151": f"game/texture/{asset_key}_roughness",
                "152": f"game/texture/{asset_key}_metallic", "153": f"game/texture/{asset_key}_normal"}
    if backend == "modular":
        prefixes = {"214": f"game/assets/{asset_key}_final", "215": f"game/assets/{asset_key}_ultratex_only",
                    "216": f"game/texture/{asset_key}_basecolor", "217": f"game/texture/{asset_key}_roughness",
                    "218": f"game/texture/{asset_key}_metallic", "219": f"game/texture/{asset_key}_views_albedo",
                    "220": f"game/texture/{asset_key}_normal"}
    for nid, pref in prefixes.items():
        if nid in wf:
            wf[nid]["inputs"]["filename_prefix"] = pref
    ctx.stage_in(input_image, "cp_asset_input.png")
    wf = comfy_run.patch_workflow(wf, blender_path=ctx.blender if ctx.blender != "blender" else None)
    t0 = time.time()
    comfy_run.run_workflow(wf, port=ctx.port, timeout=7200, tag=f"asset:{asset_key}")
    elapsed = round(time.time() - t0, 1)
    final = ctx.newest(f"game/assets/{asset_key}_final", (".glb",))
    if not final:
        raise SystemExit(f"asset final GLB missing for {asset_key} (workflow {wf_name})")
    out_glb.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(final, out_glb)
    maps = {}
    for key in ("basecolor", "roughness", "metallic", "normal", "views_albedo"):
        src = ctx.newest(f"game/texture/{asset_key}_{key}", (".png",))
        if src:
            dst = out_glb.parent / f"{out_glb.stem}_{key}.png"
            shutil.copy2(src, dst); maps[key] = str(dst.relative_to(ctx.project))
    extra = {}
    if backend == "modular":
        uo = ctx.newest(f"game/assets/{asset_key}_ultratex_only", (".glb",))
        if uo:
            dst = out_glb.parent / f"{out_glb.stem}_ultratex_only.glb"
            shutil.copy2(uo, dst); extra["ultratex_only"] = str(dst.relative_to(ctx.project))
    previews = []
    if preview_prefix is not None and not ctx.args.no_previews:
        stats = preview_prefix.with_name(preview_prefix.name + "_stats.json")
        ctx.blender_py("blender_preview.py", [out_glb, preview_prefix, "--views", "front,three_quarter,back", "--res", "768", "--samples", "24",
                                              "--keep-materials", "--exposure", "0.9", "--json", stats], log_name, check=False)
        previews = [str(p.relative_to(ctx.project)) for p in sorted(preview_prefix.parent.glob(preview_prefix.name + "_*.png"))]
    return {"workflow": wf_name, "backend": backend, "seconds": elapsed, "final_glb": str(out_glb.relative_to(ctx.project)),
            "final_mb": round(out_glb.stat().st_size / 1e6, 2), "target_tris": int(target_tris), "maps": maps, "previews": previews, **extra}


def step_assets(ctx: Ctx):
    out = {}
    for a in _selected_assets(ctx):
        concept = ctx.project / "concepts" / f"{a['id']}.png"
        if not concept.is_file():
            raise SystemExit(f"missing accepted concept for {a['id']}: {concept}")
        backend = ctx.args.texture if ctx.args.texture and ctx.args.texture != "default" else a.get("texture_backend", "default")
        res = _run_asset_workflow(ctx, concept, int(a["target_tris"]), backend, a["id"], ctx.project / "props" / "raw" / f"{a['id']}.glb",
                                  extra_params=a.get("lowpoly_params"), preview_prefix=ctx.project / "props" / "raw" / "previews" / a["id"],
                                  log_name=f"asset_{a['id']}.log")
        out[a["id"]] = res
        print(f"  asset {a['id']}: {res['final_glb']} ({res['final_mb']} MB, {res['seconds']}s, {res['backend']})", flush=True)
    ctx.results["assets"] = out


def step_hero_mesh(ctx: Ctx):
    hero = ctx.tpl["hero"]
    src = ctx.project / "hero" / "concepts" / "hero_tpose.png"
    if not src.is_file():
        raise SystemExit(f"missing hero T-pose image {src}; run hero_tpose first")
    out = {}
    res = _run_asset_workflow(ctx, src, int(hero.get("target_tris", 20000)), hero.get("texture_backend", "default"), "hero", ctx.project / "hero" / "raw" / "hero_tpose.glb",
                              extra_params=hero.get("lowpoly_params"), preview_prefix=ctx.project / "hero" / "raw" / "previews" / "hero_tpose", log_name="asset_hero.log")
    out["hero_tpose"] = res
    w = hero.get("weapon") or {}
    if w.get("required"):
        wconcept = ctx.project / "concepts" / "hero_weapon.png"
        if not wconcept.is_file():
            # generate the weapon concept once with the standard concept workflow
            prompt = f"{ctx.tpl['style']['style_prefix']}{w['image_prompt']}{ctx.tpl['style']['framing_text']}"
            r = _run_hero_concept(ctx, prompt, int(ctx.tpl["generation"]["seed_base"]) + 90, "game/concepts/hero_weapon", wconcept, "hero_weapon_concept")
            out["hero_weapon_concept"] = r
        resw = _run_asset_workflow(ctx, wconcept, int(w.get("target_tris", 1500)), w.get("texture_backend", "default"), "hero_weapon",
                                   ctx.project / "hero" / "raw" / "hero_weapon.glb", extra_params=w.get("lowpoly_params"),
                                   preview_prefix=ctx.project / "hero" / "raw" / "previews" / "hero_weapon", log_name="asset_hero_weapon.log")
        out["hero_weapon"] = resw
    ctx.results["hero_mesh"] = out


def step_weapon_fit(ctx: Ctx):
    """Stage 10 weapon fit (measure hand/handle, seat grip, per-clip body-contact checks; rigged or T-pose hero)."""
    hero = ctx.tpl.get("hero", {}); w = hero.get("weapon") or {}
    if not w.get("required"):
        ctx.results["weapon_fit"] = {"skipped": "hero.weapon.required is false"}
        return
    rigged = ctx.project / "hero" / "raw" / "hero_tpose_rigged.glb"
    hero_glb = rigged if rigged.is_file() else ctx.project / "hero" / "raw" / "hero_tpose.glb"
    weapon = ctx.project / "hero" / "raw" / "hero_weapon.glb"
    if not hero_glb.is_file() or not weapon.is_file():
        raise SystemExit(f"weapon_fit needs {hero_glb} and {weapon}; run hero_mesh first (and rig the hero into hero_tpose_rigged.glb for clip checks)")
    out_glb = ctx.project / "hero" / "raw" / "hero_with_weapon.glb"
    report = ctx.project / "hero" / "weapon_fit_report.json"
    renders = ctx.pv / "hero_weapon_fit"
    ctx.blender_py("game_blender_weapon_fit.py", ["--hero", hero_glb, "--weapon", weapon, "--out-glb", out_glb, "--report", report,
                                                  "--renders-prefix", renders, "--hand-bone", w.get("hand_bone", "RightHand")], "weapon_fit.log")
    rep = json.loads(report.read_text(encoding="utf-8")) if report.is_file() else {}
    ctx.results["weapon_fit"] = {"hero": str(hero_glb.relative_to(ctx.project)), "out_glb": str(out_glb.relative_to(ctx.project)),
                                 "report": str(report.relative_to(ctx.project)), "checks": rep.get("checks", {}),
                                 "grip_distance_m": rep.get("grip_distance_m"), "handle_radius_m": rep.get("handle_radius_m"),
                                 "rigged": bool(rigged.is_file()), "clips": rep.get("clips", {})}


def _cleanup_one(ctx: Ctx, in_glb: Path, asset_id: str, out_glb: Path, extra=None):
    blend = ctx.project / "props" / "blend" / f"{asset_id}.blend"
    metrics = ctx.project / "props" / "blend" / f"{asset_id}_metrics.json"
    args = ["--glb", in_glb, "--template", ctx.project / "game_template.json", "--asset", asset_id, "--out-glb", out_glb,
            "--out-blend", blend, "--metrics", metrics]
    if extra:
        args += extra
    ctx.blender_py("game_blender_cleanup.py", args, f"cleanup_{asset_id}.log")
    m = json.loads(metrics.read_text(encoding="utf-8")) if metrics.is_file() else {}
    return m


def step_cleanup(ctx: Ctx):
    out = {}
    assets = _selected_assets(ctx)
    for a in assets:
        raw = ctx.project / "props" / "raw" / f"{a['id']}.glb"
        if not raw.is_file():
            if ctx.args.asset:
                raise SystemExit(f"missing raw GLB {raw}")
            continue
        name = str(a.get("name", a["id"])).replace(" ", "")
        dst = ctx.project / ctx.tpl["godot"].get("project_dir", "game") / "assets" / "props" / f"{name}.glb"
        extra = ["--rotation-z-deg", str(a["rotation_z_deg"])] if "rotation_z_deg" in a else None
        out[a["id"]] = _cleanup_one(ctx, raw, a["id"], dst, extra)
    for key, rawp, spec_id in (("hero", ctx.project / "hero" / "raw" / "hero_tpose.glb", "hero"),
                               ("hero_weapon", ctx.project / "hero" / "raw" / "hero_weapon.glb", "hero_weapon")):
        if rawp.is_file() and not ctx.args.asset:
            name = str(ctx.tpl["hero"]["name"] if key == "hero" else (ctx.tpl["hero"].get("weapon") or {}).get("name", "HeroWeapon")).replace(" ", "")
            dst = ctx.project / ctx.tpl["godot"].get("project_dir", "game") / "assets" / "props" / f"{name}.glb"
            out[key] = _cleanup_one(ctx, rawp, spec_id, dst)
    ctx.results["cleanup"] = out


def step_terrain(ctx: Ctx):
    game = ctx.project / ctx.tpl["godot"].get("project_dir", "game")
    out_glb = game / "assets" / "level" / "terrain.glb"
    blend = ctx.project / "props" / "blend" / "terrain.blend"
    metrics = ctx.project / "props" / "blend" / "terrain_metrics.json"
    ctx.blender_py("game_blender_terrain.py", ["--template", ctx.project / "game_template.json", "--out-glb", out_glb,
                                               "--out-blend", blend, "--metrics", metrics], "terrain.log")
    ctx.results["terrain"] = json.loads(metrics.read_text(encoding="utf-8")) if metrics.is_file() else {}


def step_lineup(ctx: Ctx):
    game = ctx.project / ctx.tpl["godot"].get("project_dir", "game")
    props = sorted((game / "assets" / "props").glob("*.glb"))
    props = [p for p in props if not p.stem.endswith("-colonly")]
    if not props:
        raise SystemExit("no cleaned props found for line-up")
    out_png = ctx.project / "props" / "lineup.png"
    ctx.blender_py("game_blender_lineup.py", ["--template", ctx.project / "game_template.json", "--props-dir", game / "assets" / "props",
                                              "--out", out_png], "lineup.log")
    ctx.results["lineup"] = {"image": str(out_png.relative_to(ctx.project)), "props": [p.name for p in props]}


STEP_FUNCS = {"validate": step_validate, "design": step_design, "concepts": step_concepts, "hero_design": step_hero_design,
              "hero_tpose": step_hero_tpose, "hero_mesh": step_hero_mesh, "weapon_fit": step_weapon_fit, "assets": step_assets,
              "cleanup": step_cleanup, "terrain": step_terrain, "lineup": step_lineup}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", default=".")
    ap.add_argument("--template", default=None)
    ap.add_argument("--config", default=None)
    ap.add_argument("--port", type=int, default=None)
    ap.add_argument("--only", default=None, help="comma list: " + ",".join(STEPS))
    ap.add_argument("--asset", default=None, help="comma separated asset ids/names for concepts/assets/cleanup (hero_tpose/hero handled separately)")
    ap.add_argument("--texture", choices=["default", "core", "modular"], default="default", help="override asset texture backend")
    ap.add_argument("--takes", type=int, default=None, help="concept/t-pose takes (default template generation.takes_per_asset; hero_design default 4)")
    ap.add_argument("--seed", type=int, default=None, help="override hero T-pose seed")
    ap.add_argument("--hero-concept", default=None, help="hero concept image for hero_tpose (default hero/concepts/hero_concept.png or hero_design_01.png)")
    ap.add_argument("--no-previews", action="store_true")
    ap.add_argument("--no-server", action="store_true")
    ap.add_argument("--keep-server", action="store_true")
    ap.add_argument("--blender-path", default=None)
    a = ap.parse_args()
    project = Path(a.project).resolve()
    tpath = Path(a.template).resolve() if a.template else project / "game_template.json"
    if not tpath.is_file():
        raise SystemExit(f"template not found: {tpath}")
    template = gt.load_template(tpath)
    cfg = load_config(a.config)
    ctx = Ctx(cfg, a, project, template)
    steps = [s.strip() for s in (a.only.split(",") if a.only else STEPS) if s.strip()]
    bad = [s for s in steps if s not in STEP_FUNCS]
    if bad:
        raise SystemExit(f"unknown steps {bad}; valid: {STEPS}")
    if "validate" in steps:
        errs = gt.validate_template(template)
        if errs:
            raise SystemExit("template invalid: " + "; ".join(errs[:12]))
    needs_comfy = any(s in steps for s in ("concepts", "hero_design", "hero_tpose", "hero_mesh", "assets"))
    started = False
    if needs_comfy and not a.no_server and not server_up(ctx.port):
        if not Path(ctx.py).is_file():
            raise SystemExit(f"venv python missing ({ctx.py}); run: python setup.py")
        _, out = run([ctx.py, "-I", str(ROOT / "scripts" / "serve.py"), "start", "--port", str(ctx.port)], capture=True)
        print((out or "").strip(), flush=True)
        if not server_up(ctx.port):
            raise SystemExit("ComfyUI server did not start; see logs/comfy_server.log")
        started = True
    t_all = time.time(); failed = None
    print(f"GodotGamePipeline runner: {', '.join(steps)} (project {project}, template {template.get('template_name')})", flush=True)
    for s in steps:
        print(f"== {s}", flush=True)
        try:
            STEP_FUNCS[s](ctx)
        except SystemExit as e:
            failed = s; print(f"STEP FAILED [{s}]: {e}"); break
    if started and not a.keep_server:
        run([ctx.py, "-I", str(ROOT / "scripts" / "serve.py"), "stop"], check=False, capture=True)
    ctx.results["_seconds"] = round(time.time() - t_all, 1); ctx.results["_steps"] = steps; ctx.results["_failed"] = failed
    ctx.save()
    print(f"DONE in {ctx.results['_seconds']}s -> {ctx.log_file}" if not failed else f"STOPPED at {failed}", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
