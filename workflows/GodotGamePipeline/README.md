# GodotGamePipeline

LLM-agnostic, game-agnostic module for making a small Godot 4.8 3D game with locally generated assets. It is adapted
from PixelArtistry's Kimi Game Pipeline (MIT workflow-template base) for this repository's AMD/ROCm stack; see
[`docs/GODOTGAME_PIPELINE.md`](../../docs/GODOTGAME_PIPELINE.md) for the full reference and [`docs/PROOF.md`](../../docs/PROOF.md)
for the measured proof.

```
api/ ui/ layout/                     four ComfyUI graphs (API + laid-out UI + layout specs)
  01_concept_qwen_image21            Qwen Image 2.1 int8 concepts (1024², 25 steps, cfg 1.0)
  02_hero_tpose_qwen_edit2511        Qwen-Image-Edit-2511 int8 + Lightning 4-step LoRA: hero concept -> T-pose
  03_lowpoly_asset_trellis2_core     TRELLIS.2 fast 12/12/8 -> 50k cap -> low-poly -> normal bake -> core UltraTex -> GLB
  03b_lowpoly_asset_trellis2_modular same geometry -> UltraTex Modular 12+6 views @1024 -> 2048 bake -> GLB (optional)
templates/game_template.json         fillable blank schema (human or AI) for any game
templates/presets/*.json             cozy_forest_action.json (proof game), arena_wave.json, moonlit_exploration.json
prompts/                             _rules.md + 01_game_design.md … 10_weapon_attach_fix.md (+ README)
mr_mak_skill/                        optional Mr. Mak Workspace skill + process installed by `setup.py --only mr_mak`
manifest.json                        machine-readable module manifest
```

Quick use: see `docs/GODOTGAME_PIPELINE.md` § *Project quick start*; in short: copy a preset (or fill the blank schema)
to your project as `game_template.json`, copy `prompts/`, run `scripts/game_template.py validate|render-design`,
`scripts/game_godot_project.py --project . scaffold`, `install-mcp` (Godot MCP Pro tools are the default interface),
`scripts/run_game_pipeline.py --project . --only validate,design,concepts,assets,cleanup,terrain,lineup`, then follow
the prompts with your AI agent of choice.
