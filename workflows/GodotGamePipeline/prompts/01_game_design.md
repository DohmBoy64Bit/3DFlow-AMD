# 01 · Game design and template

I want to build a tiny 3D action game in Godot 4.8 in about a day. Every 3D asset is generated locally: a concept image with
Qwen Image 2.1, image-to-3D in ComfyUI, then cleanup in Blender. The look I want is in `style-reference.png` (if present).

The machine-readable source of truth is `game_template.json` in the project root. It is a game-agnostic template that a
human or an AI can fill from a description; see `workflows/GodotGamePipeline/templates/game_template.json` for the blank
schema and `workflows/GodotGamePipeline/templates/presets/` for examples. The engine settings live in `godot` (`edition`:
`mono` for C# or `standard` for GDScript, `language`: `csharp` or `gdscript`, `project_dir`).

Do this task:
1. Read the user's game description (if one was given), `style-reference.png` and `game_template.json`.
2. If `game_template.json` still contains placeholders (`REPLACE_ME`) or is missing, fill it from the description. Keep
   the scope realistic: one small level, no inventory, no dialogue, no multiplayer, no skeletal animation for monsters or
   props. If the template is already filled, review it and only fix inconsistencies.
3. Required content in the template: a concept section (camera, small level and core loop, controls, combat, loot, win
   and loss, simple HUD), an asset list of about 6–10 assets (role of each, real-world size in metres, triangle budget,
   collision type, code-driven animation), a shared style prefix plus framing text for clean image-to-3D input, one
   concept description per asset, and risks with fallbacks.
4. Validate and render the human-readable design:
   ```powershell
   python scripts/game_template.py validate game_template.json
   python scripts/game_template.py render-design game_template.json game-design.md
   ```
5. Show the user the asset list and the main numbers. Do not create any other files yet.

Finish with a summary of what you filled or changed and the exact validation result.
