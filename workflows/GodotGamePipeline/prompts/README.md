# GodotGamePipeline prompts (LLM-agnostic)

These ten prompts are the build order for a small Godot 4.8 3D game whose assets are made locally with ComfyUI
(Qwen Image 2.1 → Qwen-Image-Edit-2511 → TRELLIS.2 → UltraTex) and Blender. They are deliberately written without any
model or vendor name: **any AI agent** (or a human) can execute them. The workflow does not assume a particular LLM.

## How to use them

1. Pick a template or fill the blank one, producing `game_template.json` in your project root:
   ```powershell
   # option A: start from a preset (edit game_template.json afterwards)
   Copy-Item tools\..\workflows\GodotGamePipeline\templates\presets\cozy_forest_action.json game_template.json
   # option B: copy the blank schema and fill it by hand or ask an AI to fill it from your description
   Copy-Item workflows\GodotGamePipeline\templates\game_template.json game_template.json
   python scripts\game_template.py validate game_template.json
   python scripts\game_template.py render-design game_template.json game-design.md
   ```
2. Copy this `prompts/` folder into your project as `prompts/` (keep `game_template.json`, `game-design.md`,
   `style-reference.png` and the prompts together).
3. For each prompt in order (01 → 10) tell the AI: **“Read prompts/NN_name.md and do the task.”** Long prompts pasted
   straight into a chat can arrive cut off; keep them in files.
4. Append `prompts/_rules.md` to every task (or tell the agent to read it first). Replace `{{PROJECT}}` with your
   project folder and `{{AI_AGENT}}` with your assistant's name only in your working copy if needed.

## Files

| File | Purpose |
|---|---|
| `_rules.md` | Standing rules block: only installed tools, port 8188, write only in project, use Godot MCP tools first, measure don't guess, inspect visuals, finish with summary. |
| `01_game_design.md` | Fill `game_template.json` (if blank) from your idea + `style-reference.png`, validate and render `game-design.md`. |
| `02_concept_images.md` | Write all concept prompts, generate 1024×1024 concept images for assets, review and keep the best takes. |
| `03_hero_tpose.md` | Hero concept candidates, T-pose edit with Qwen-Image-Edit-2511, hero + weapon low-poly GLBs. |
| `04_optimize_3d_workflow.md` | Benchmark and tune the two low-poly workflows (core UltraTex / UltraTex Modular) against template budgets. |
| `05_generate_game_assets.md` | Generate all remaining assets with TRELLIS.2 low-poly workflow; validate and log. |
| `06_blender_cleanup.md` | Scripts-first cleanup (scale, pivot, facing, collisions, materials, GLB) + line-up check; optional Blender MCP path included. |
| `07_godot_level.md` | Build the Godot 4.8 project/level/scenes with Godot MCP tools (C# for mono, GDScript for mono or standard). |
| `08_polish.md` | Review and polish look, camera, movement tuning and placement only. |
| `09_gameplay_playtest.md` | Gameplay (combat, monsters, loot, boss, HUD, win/loss) and the automated self-playing test. |
| `10_weapon_attach_fix.md` | Measure and fix hero-weapon attachment using numbers; add checks to the playtest. |

## Template placeholders

Replace these tokens in your working project copy when relevant: `{{PROJECT}}` (project root folder), `{{AI_AGENT}}`
(the assistant being used), `{{GODOT_EDITION}}` (`mono` or `standard`) and `{{LANGUAGE}}` (`csharp` or `gdscript`).
The actual settings live in `game_template.json` under `godot.edition`, `godot.language` and `godot.project_dir`.

## Blender: scripts first, Blender MCP optional

Stage 6 runs deterministically with `scripts/game_blender_cleanup.py` and `scripts/game_blender_terrain.py` (proven and
repeatable). If your AI client also has a Blender MCP server connected to an open Blender window, the optional
interactive variant in `06_blender_cleanup.md` can be used instead; the acceptance checks and outputs are identical.
