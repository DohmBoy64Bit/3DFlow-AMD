# 07 · Build the level in Godot

Build the playable world in the Godot 4.8 project configured by `game_template.json` (`godot.project_dir`,
`godot.edition`, `godot.language`, `godot.main_scene`). Read `game-design.md` section 1 (layout, camera, style) and
`props/README.md` for the cleaned assets.

**Edition/language:** this template may be `mono` + `csharp`, `mono` + `gdscript` or `standard` + `gdscript` (a
standard build cannot run C#). Write scripts in the configured language from the start; if the project was scaffolded
with a different language, tell the user and switch before writing code.

**Godot MCP (default):** open the project in the Godot editor with the Godot MCP Pro plugin enabled and keep it open.
Use the MCP tools (`get_project_info`, `create_scene`, `add_node`, `add_mesh_instance`, `setup_lighting`,
`setup_environment`, `setup_camera_3d`, `create_script`, `attach_script`, `validate_script`/`build_csharp`,
`play_scene`, `get_game_screenshot`, `capture_frames`, `simulate_key`/`simulate_action`, `get_editor_errors`,
`stop_scene`, …) to build and run the game. The MCP server must already be configured for this project; setup is done by
`python setup.py --only game` and `scripts/game_godot_project.py --install-mcp` (reload or restart your AI client after
configuring it if the tools do not appear). `godot-cli` is an optional fallback for the same operations, not the
default.

1. **Project/scene.** Create/open the project (scaffold helper:
   `python scripts/game_godot_project.py --project . --template game_template.json --install-mcp`). Build
   `scenes/level.tscn` on the terrain:
   - cottage/lane start area, forest path lined with trees, boulders and fence panels (slight rotation and ±10% scale
     so repeats don't look copied), the boss clearing, marked spawn points for creatures, sample pickups and invisible
     walls at the level edge;
   - keep placement data in `layout_manifest.json` in the project and build the level from it so it can be rebuilt.
2. **Look.** Warm sun with soft shadows, light teal sky/ambient light, mild tonemap, a cozy hand-painted feel matching
   `style-reference.png` and the props. No heavy post effects. The terrain vertex colours must be authored in the
   intended colour space so grass/path aren't oversaturated.
3. **Camera.** Third-person follow camera from `design.camera`: distance/height/FOV/look-ahead tuned so the hero reads
   clearly on screen; smooth follow, mouse-facing control.
4. **Hero.** Use the cleaned hero T-pose mesh (or a stand-in capsule if the hero mesh is not ready) as one child node of
   the player scene, with animation names/settings centralised so a rigged model can be swapped later without touching
   the movement code. WASD movement relative to the camera, face the mouse, jump on Space, ground collision with props
   and level edges. No combat yet.

Checks: fix every error and warning (`get_editor_errors`, build output, runtime log). Add a debug screenshot script that
saves PNGs of the running game with `get_viewport().get_texture().get_image().save_png()` (or the MCP screenshot tools)
for the start lane, path, clearing and hero walking. Look at them and improve composition, lighting and placement, up to
3 rounds. Deliver a running game where the hero can walk from the start to the clearing, and `game/README.md` with
controls, scene structure, controls mapping, how to run, and what is still a placeholder.
