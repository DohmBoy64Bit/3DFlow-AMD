"""Validate and render GodotGamePipeline game templates (LLM/human-fillable JSON).

Usage:
  python scripts/game_template.py validate <template.json>
  python scripts/game_template.py render-design <template.json> <out game-design.md>
  python scripts/game_template.py prompt <template.json> <asset_id>
  python scripts/game_template.py list-assets <template.json>
  python scripts/game_template.py presets

Presets live in workflows/GodotGamePipeline/templates/presets/; the blank schema is templates/game_template.json.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODULE = ROOT / "workflows" / "GodotGamePipeline"
TEMPLATES = MODULE / "templates"
PRESETS = TEMPLATES / "presets"

COLLISIONS = {"none", "box", "convex_hull", "cylinder_trunk"}
TEXTURE_BACKENDS = {"core", "modular", "default"}
KINDS = {"monster", "pickup", "prop", "boss"}
EDITIONS = {"mono", "standard"}
LANGUAGES = {"csharp", "gdscript"}
EDITION_LANGUAGES = {"mono": {"csharp", "gdscript"}, "standard": {"gdscript"}}


def load_template(path: str | Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _placeholder(v) -> bool:
    return isinstance(v, str) and ("REPLACE_ME" in v or v.strip() == "")


def validate_template(t: dict, allow_placeholders: bool = False) -> list[str]:
    e: list[str] = []

    def need(obj, key, ctx):
        if not isinstance(obj, dict) or key not in obj or obj[key] is None:
            e.append(f"{ctx}: missing '{key}'")
            return None
        v = obj[key]
        if isinstance(v, str) and _placeholder(v) and not allow_placeholders:
            e.append(f"{ctx}.{key}: placeholder not filled")
        return v

    if not isinstance(t, dict):
        return ["template root must be an object"]
    for k in ("schema_version", "template_name", "project_name", "one_line_description", "design", "style", "generation",
              "hero", "assets", "terrain", "godot", "pipeline", "ai"):
        if k not in t:
            e.append(f"missing top-level '{k}'")
    if t.get("schema_version") not in (1, None):
        e.append("schema_version must be 1")
    for k in ("template_name", "project_name", "one_line_description"):
        need(t, k, "root")
    design = t.get("design") or {}
    for k in ("genre", "setting", "core_loop", "loot", "win_condition", "loss_condition"):
        need(design, k, "design")
    cam = need(design, "camera", "design") or {}
    for k in ("type", "distance_m", "height_m", "fov_deg"):
        need(cam, k, "design.camera")
    for k in ("controls", "combat", "hud", "risks"):
        v = need(design, k, "design")
        if k in ("hud", "risks") and isinstance(v, list) and not v:
            e.append(f"design.{k}: must not be empty")
    style = need(t, "style", "root") or {}
    for k in ("style_prefix", "framing_text", "negative_prompt", "palette", "reference_image"):
        need(style, k, "style")
    gen = need(t, "generation", "root") or {}
    for k in ("concept_size", "concept_steps", "seed_base", "takes_per_asset"):
        need(gen, k, "generation")
    hero = need(t, "hero", "root") or {}
    for k in ("name", "role", "design_prompt", "tpose_edit_prompt", "tpose_negative_prompt", "concept_seeds", "tpose_seeds", "target_tris"):
        need(hero, k, "hero")
    weapon = hero.get("weapon") or {}
    if weapon.get("required"):
        for k in ("name", "image_prompt", "size_m", "target_tris"):
            need(weapon, k, "hero.weapon")
    assets = t.get("assets")
    if not isinstance(assets, list) or not assets:
        e.append("assets: must be a non-empty list")
        assets = []
    ids = set()
    for i, a in enumerate(assets):
        ctx = f"assets[{i}]"
        if not isinstance(a, dict):
            e.append(f"{ctx}: must be an object")
            continue
        aid = need(a, "id", ctx)
        if aid is not None:
            if not isinstance(aid, str) or not aid.replace("_", "").isalnum():
                e.append(f"{ctx}.id: use letters, digits and underscores only")
            if aid in ids:
                e.append(f"{ctx}.id: duplicate '{aid}'")
            ids.add(aid)
        need(a, "name", ctx); need(a, "kind", ctx); need(a, "role", ctx); need(a, "image_prompt", ctx)
        kind = a.get("kind")
        if kind is not None and kind not in KINDS:
            e.append(f"{ctx}.kind: '{kind}' not in {sorted(KINDS)}")
        sz = a.get("size_m")
        if not (isinstance(sz, list) and len(sz) == 3 and all(isinstance(x, (int, float)) and x > 0 for x in sz)):
            e.append(f"{ctx}.size_m: must be [x, y, z] in metres (positive numbers)")
        tt = a.get("target_tris")
        if not (isinstance(tt, int) and tt > 0):
            e.append(f"{ctx}.target_tris: positive integer required")
        col = a.get("collision", "none")
        if col not in COLLISIONS:
            e.append(f"{ctx}.collision: '{col}' not in {sorted(COLLISIONS)}")
        if kind in ("monster", "pickup", "boss") and col != "none":
            e.append(f"{ctx}.collision: monsters/pickups/bosses get no collision (use 'none')")
        tb = a.get("texture_backend", "default")
        if tb not in TEXTURE_BACKENDS:
            e.append(f"{ctx}.texture_backend: '{tb}' not in {sorted(TEXTURE_BACKENDS)}")
    terr = need(t, "terrain", "root") or {}
    for k in ("type", "size_m", "path", "ground_color", "collision"):
        need(terr, k, "terrain")
    gd = need(t, "godot", "root") or {}
    for k in ("version", "edition", "language", "project_dir", "main_scene", "input_actions"):
        need(gd, k, "godot")
    ed, lang = gd.get("edition"), gd.get("language")
    if ed is not None and ed not in EDITIONS:
        e.append(f"godot.edition: '{ed}' not in {sorted(EDITIONS)}")
    if lang is not None and lang not in LANGUAGES:
        e.append(f"godot.language: '{lang}' not in {sorted(LANGUAGES)}")
    if ed in EDITION_LANGUAGES and lang in LANGUAGES and lang not in EDITION_LANGUAGES[ed]:
        e.append(f"godot: edition '{ed}' cannot run language '{lang}' (use mono for csharp)")
    if gd.get("version") not in (None, "4.8"):
        e.append("godot.version: this module targets Godot 4.8")
    pl = need(t, "pipeline", "root") or {}
    for k in ("concept_workflow", "hero_tpose_workflow", "lowpoly_workflow_core", "lowpoly_workflow_modular", "texture_backend"):
        need(pl, k, "pipeline")
    if pl.get("texture_backend") not in (None, "core", "modular"):
        e.append("pipeline.texture_backend must be 'core' or 'modular'")
    need(t, "ai", "root")
    return e


def asset_prompt(t: dict, a: dict) -> str:
    st = t["style"]
    return f"{st['style_prefix']}{a['image_prompt']}{st['framing_text']}"


def hero_prompt(t: dict) -> str:
    st = t["style"]
    return f"{st['style_prefix']}{t['hero']['design_prompt']}{st['framing_text']}"


def render_design(t: dict) -> str:
    d = t["design"]; st = t["style"]; gd = t["godot"]; cam = d["camera"]; cb = d["combat"]; hero = t["hero"]; w = hero.get("weapon", {})
    lines = [f"# {t['project_name']} — Game Design", "", t["one_line_description"], "",
             f"Template: `{t['template_name']}` · Godot {gd['version']} ({gd['edition']}, {gd['language']}) · texture backend `{t['pipeline']['texture_backend']}`", "",
             "## 1. Concept", "", f"- **Genre:** {d['genre']} (scope target: {d.get('duration_target', 'one day')})",
             f"- **Camera:** {cam['type']} — distance {cam['distance_m']} m, height {cam['height_m']} m, FOV {cam['fov_deg']}°, look-ahead {cam.get('look_ahead_m', 0)} m",
             f"- **Setting:** {d['setting']}", f"- **Core loop:** {d['core_loop']}",
             f"- **Controls:** " + ", ".join(f"{k}: {v}" for k, v in d["controls"].items()),
             f"- **Combat:** hero HP {cb['hero_hp']}, {cb['combo_hits']}-hit combo with {cb.get('combo_buffer_s', 0)} s buffer, block multiplier {cb['block_damage_multiplier']}, hit protection {cb['hit_protection_s']} s, enemy contact/attack {cb['enemy_contact_damage']}/{cb['enemy_attack_damage']}, boss contact {cb['boss_contact_damage']}, boss phase 2 below {int(cb['boss_phase2_hp_fraction']*100)}% HP (speed ×{cb['boss_phase2_speed_multiplier']})",
             f"- **Loot:** {d['loot']}", f"- **Win condition:** {d['win_condition']}", f"- **Loss condition:** {d['loss_condition']}",
             f"- **HUD:** {', '.join(d['hud'])}", f"- **Out of scope:** {', '.join(d.get('scope_exclusions', []))}", "",
             "### Risks and fallbacks", ""]
    for r in d.get("risks", []):
        lines.append(f"- **Risk:** {r.get('risk', '')} — **Fallback:** {r.get('fallback', '')}")
    lines += ["", "## 2. Asset list", "",
              "| id | name | kind | role | size (m, x·y·z) | target tris | collision | animation | texture backend |",
              "|---|---|---|---|---|---|---|---|---|"]
    for a in t["assets"]:
        lines.append(f"| `{a['id']}` | {a['name']} | {a['kind']} | {a['role']} | {a['size_m'][0]} × {a['size_m'][1]} × {a['size_m'][2]} | {a['target_tris']} | {a.get('collision', 'none')} | {a.get('animation', 'static')} | {a.get('texture_backend', 'default')} |")
    lines += ["", "### Per-asset concept prompts (style prefix + description + framing)", ""]
    for a in t["assets"]:
        lines += [f"**{a['id']} ({a['name']}):**", "", asset_prompt(t, a), ""]
    lines += ["## 3. Hero and weapon", "",
              f"- **Hero:** {hero['name']} — {hero['role']}",
              f"- **Design prompt:** {hero_prompt(t)}",
              f"- **Hero concept seeds:** {hero.get('concept_seeds', [])} · **T-pose seeds:** {hero.get('tpose_seeds', [])}",
              f"- **T-pose edit prompt:** {hero['tpose_edit_prompt']}",
              f"- **T-pose negative prompt:** {hero['tpose_negative_prompt']}",
              f"- **Target triangles:** {hero['target_tris']} · **Rigging:** {hero.get('rigging', 'external')}", ""]
    if w.get("required"):
        lines += [f"- **Weapon:** {w['name']} — {w['description']}",
                  f"- **Weapon prompt:** {st['style_prefix']}{w['image_prompt']}{st['framing_text']}",
                  f"- **Weapon size:** {w['size_m']} m · target {w['target_tris']} tris · collision {w.get('collision', 'none')}", ""]
    lines += ["## 4. Style", "",
              f"- **Style prefix:** {st['style_prefix'].strip()}",
              f"- **Framing text:** {st['framing_text'].strip()}",
              f"- **Negative prompt:** {st['negative_prompt']}",
              f"- **Palette:** {', '.join(st.get('palette', []))}",
              f"- **Reference image:** `{st.get('reference_image', 'style-reference.png')}`", "",
              "## 5. Terrain", "",
              f"- Type: {t['terrain']['type']} · size {t['terrain']['size_m']} m · bevel {t['terrain'].get('bevel_m', 0)} m · collision {t['terrain']['collision']}",
              f"- Ground `{t['terrain']['ground_color']}`, edge `{t['terrain']['edge_color']}`, path `{t['terrain']['path']['color']}` from {t['terrain']['path']['start_m']} to {t['terrain']['path']['end_m']} (width {t['terrain']['path']['width_m']} m)",
              f"- Notes: {t['terrain'].get('notes', '')}", "",
              "## 6. Godot project settings", "",
              f"- Godot {gd['version']} · edition `{gd['edition']}` · language `{gd['language']}` · project dir `{gd['project_dir']}`",
              f"- Renderer `{gd.get('renderer', 'gl_compatibility')}` · viewport {gd.get('viewport', [1280, 720])} · main scene `{gd['main_scene']}`",
              f"- Input actions: " + ", ".join(f"{k}={v}" for k, v in gd["input_actions"].items()), "",
              "## 7. ComfyUI / pipeline settings", "",
              f"- Concept workflow: `{t['pipeline']['concept_workflow']}`",
              f"- Hero T-pose workflow: `{t['pipeline']['hero_tpose_workflow']}`",
              f"- Low-poly core UltraTex workflow: `{t['pipeline']['lowpoly_workflow_core']}`",
              f"- Low-poly UltraTex Modular workflow: `{t['pipeline']['lowpoly_workflow_modular']}`",
              f"- Default texture backend: `{t['pipeline']['texture_backend']}` · output dir `{t['pipeline'].get('output_dir', 'game_pipeline')}`", ""]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("validate"); p.add_argument("template"); p.add_argument("--allow-placeholders", action="store_true")
    p = sub.add_parser("render-design"); p.add_argument("template"); p.add_argument("out")
    p = sub.add_parser("prompt"); p.add_argument("template"); p.add_argument("asset_id")
    p = sub.add_parser("list-assets"); p.add_argument("template")
    sub.add_parser("presets")
    a = ap.parse_args()
    if a.cmd == "presets":
        for pth in sorted(PRESETS.glob("*.json")):
            t = load_template(pth)
            print(f"{pth.stem}: {t.get('project_name')} — {t.get('one_line_description')}")
        return 0
    t = load_template(a.template)
    if a.cmd == "validate":
        errs = validate_template(t, allow_placeholders=a.allow_placeholders)
        if errs:
            print(f"INVALID {a.template}: {len(errs)} problem(s)")
            for x in errs:
                print(" -", x)
            return 1
        print(f"OK {a.template}: {t['project_name']} ({len(t.get('assets', []))} assets, godot {t['godot']['version']} {t['godot']['edition']}/{t['godot']['language']}, texture {t['pipeline']['texture_backend']})")
        return 0
    if a.cmd == "render-design":
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(render_design(t), encoding="utf-8")
        print(f"wrote {a.out} ({len(render_design(t).splitlines())} lines)")
        return 0
    if a.cmd == "prompt":
        assets = {x["id"]: x for x in t.get("assets", [])}
        if a.asset_id == "hero":
            print(hero_prompt(t)); return 0
        if a.asset_id in ("hero_tpose", "hero_tpose_prompt"):
            print(t["hero"]["tpose_edit_prompt"]); return 0
        if a.asset_id == "hero_weapon" and (t.get("hero", {}).get("weapon") or {}).get("required"):
            w = t["hero"]["weapon"]; st = t["style"]
            print(f"{st['style_prefix']}{w['image_prompt']}{st['framing_text']}"); return 0
        if a.asset_id not in assets:
            print(f"unknown asset id '{a.asset_id}'; known: {', '.join(assets)}", file=sys.stderr); return 2
        print(asset_prompt(t, assets[a.asset_id])); return 0
    if a.cmd == "list-assets":
        print(json.dumps(t.get("assets", []), indent=1, ensure_ascii=False)); return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
