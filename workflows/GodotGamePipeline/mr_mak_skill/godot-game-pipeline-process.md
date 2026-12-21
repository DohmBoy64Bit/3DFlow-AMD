# Godot game pipeline (3DFlow-AMD)

Use `godot-game-pipeline` when a project should produce a small Godot 4.8 3D game with locally generated assets.

1. Read the user's description and pick/fill `game_template.json` (presets: `cozy_forest_action`, `arena_wave`,
   `moonlit_exploration`; blank schema in `workflows/GodotGamePipeline/templates/`). Validate and render `game-design.md`.
2. Scaffold the Godot project from the template (`scripts/game_godot_project.py --project . scaffold`) and configure
   Godot MCP Pro for the project/harness; reload or restart the AI client if the MCP tools are not listed.
3. Run the asset prompts `01..06` (or `scripts/run_game_pipeline.py`): Qwen 2.1 concepts → Qwen-Edit-2511 hero T-pose →
   TRELLIS.2 fast low-poly with core UltraTex or UltraTex Modular → Blender clean-up scripts → terrain and line-up.
4. Run the Godot prompts `07..10` with Godot MCP tools as the default interface: level, polish, gameplay + automated
   playtest, weapon fit. Keep proposals, implemented state and playtest evidence separate; every check needs measured
   numbers and inspected screenshots.
5. Record the run (timings, triangle counts, playtest PASS/FAIL, gaps) and deliver the project, `game_template.json`,
   `game-design.md`, `game/README.md` and screenshots.
