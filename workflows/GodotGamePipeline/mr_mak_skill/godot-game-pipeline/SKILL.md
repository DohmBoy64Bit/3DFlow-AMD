---
name: godot-game-pipeline
description: Build a small Godot 4.8 3D game from a filled or blank game_template.json using the 3DFlow-AMD GodotGamePipeline module (ComfyUI Qwen/TRELLIS.2/UltraTex asset workflows, Blender cleanup scripts, Godot MCP Pro tools, ten LLM-agnostic prompts and an automated playtest). Use when asked to create or adapt a game with the local GodotGamePipeline workflow.
---

# GodotGamePipeline (3DFlow-AMD)

This skill lets any CLI agent (Claude Code, Codex, Antigravity, OpenCode, Kimi Code, …) or a human run the repository's
GodotGamePipeline module inside a Mr. Mak Workspace project. The pipeline is LLM-agnostic and game-agnostic: the game is
defined by `game_template.json` (blank schema + presets in `<repo>/workflows/GodotGamePipeline/templates/`), the assets
are made locally, and Godot 4.8 builds/playtests the game.

## Ground rules

- Use only installed tools/models. Do not install or download anything unless the user asks. Do not restart ComfyUI or
  Godot, kill processes or edit custom-node code.
- ComfyUI runs on `127.0.0.1:8188`; queue one job at a time.
- Prefer the **Godot MCP Pro tools** (`godot-mcp-pro` configured for the project) for editor, scene, script, build,
  playtest, input simulation, screenshots and runtime inspection. `godot-cli` is an optional fallback only. If the MCP
  tools are missing after `scripts/game_godot_project.py --project . install-mcp`, ask the user to reload/restart the AI
  client.
- Measure, don't guess: numbers for sizes, triangles, positions, timings; inspect every render/screenshot yourself.
- Read `<repo>/workflows/GodotGamePipeline/prompts/_rules.md` and append it to every prompt task.

## Steps

1. **Project setup** (in the user's project root):
   - Copy a preset or the blank schema from `<repo>/workflows/GodotGamePipeline/templates/` to `game_template.json`;
     fill it by hand or from the user's description. Copy `prompts/` from the module into the project.
   - `python <repo>/scripts/game_template.py validate game_template.json`
   - `python <repo>/scripts/game_template.py render-design game_template.json game-design.md`
   - `python <repo>/scripts/game_godot_project.py --project . scaffold`
   - `python <repo>/scripts/game_godot_project.py --project . install-mcp` (project-scoped MCP; or rely on a global
     `godot-mcp-pro` server already configured for the client) and reload/restart the client if needed.
2. **Assets**: follow `prompts/01_game_design.md` … `06_blender_cleanup.md` in order. Deterministic runner:
   `python <repo>/scripts/run_game_pipeline.py --project . --only validate,design,concepts,assets,cleanup,terrain,lineup`
   (`--asset ID`, `--texture core|modular`, `--takes N`, `--hero-concept PATH` are useful). Workflows:
   `01_concept_qwen_image21`, `02_hero_tpose_qwen_edit2511`, `03_lowpoly_asset_trellis2_core`,
   `03b_lowpoly_asset_trellis2_modular` in `<repo>/workflows/GodotGamePipeline/`.
3. **Godot**: follow `prompts/07_godot_level.md`, `08_polish.md`, `09_gameplay_playtest.md`,
   `10_weapon_attach_fix.md`. Respect `godot.edition` (`mono` or `standard`) and `godot.language` (`csharp` or
   `gdscript`); standard cannot run C#. Keep placement in `layout_manifest.json`; build and run through the Godot MCP
   tools; add the automated self-playing test with PASS/FAIL lines and screenshots.
4. **Helpers**: `scripts/game_godot_mcp.py --project <godot_dir> list-tools|describe|call` is a small MCP stdio client for
   scripted/proof tool calls (not the CLI). `scripts/game_blender_cleanup.py`, `game_blender_terrain.py`,
   `game_blender_lineup.py` are the deterministic Blender path; prompt 06 also documents the optional interactive
   Blender MCP path.
5. **Finish** with a short summary: what was built, where the files are, measured numbers (triangles, sizes, timings,
   playtest results), what failed or remains a placeholder.

Full documentation: `<repo>/docs/GODOTGAME_PIPELINE.md`; proof evidence: `<repo>/docs/PROOF.md` § GodotGamePipeline and
`<repo>/examples/proof_run_godot/`.
