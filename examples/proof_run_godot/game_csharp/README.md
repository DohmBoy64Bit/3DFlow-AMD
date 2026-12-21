# Lumenwood Grove — proof game (Godot 4.8 C# / .NET, mono build)

GodotGamePipeline proof game generated from `game_template.json` (preset `templates/presets/cozy_forest_action.json`),
`game-design.md` and `layout_manifest.json`. Contract: **Godot 4.8.0 mono** (`Godot_v4.8-stable_mono_win64`), C#
(`godot.edition: mono`, `godot.language: csharp`), renderer `gl_compatibility`, 1280 × 720.

## Run

- Open `project.godot` in Godot 4.8 mono, or run `Godot_v4.8-stable_mono_win64.exe --path <this folder>`.
- Godot MCP Pro is installed in the project (`addons/godot_mcp`, `.mcp.json`); build with `build_csharp`, run with
  `play_scene` / `stop_scene`, drive input with `simulate_action`, capture with `get_game_screenshot`.
- Automated self-playing test: `Godot_v4.8-stable_mono_win64_console.exe --path <this folder> -- --autoplaytest`
  (prints `PLAYTEST PASS/FAIL <check>` lines, writes `playtest_results.json` and `screenshots/*.png`).

## Controls

WASD (camera-relative, path runs along +Z with the follow camera behind the hero) · Space jump (≈0.75 m) · LMB
3-hit combo · RMB block (damage ×0.25) · R restart.

## Combat / rules (from `game_template.json`)

- Hero HP 100, hit protection 0.6 s, block multiplier 0.25; 3-hit combo timings 0.35 / 0.35 / 0.55 s with 0.25 s buffer.
- Dewblob (×2 on path): 40 HP, 1.55 m/s, 12 contact/attack damage, code squash/bob, hit flash, death pop + 2 Lumenbud drops.
- Puffcap (×2): 55 HP, 2.0 m/s, 18 damage, code hop/bounce, telegraphed squash, death pop.
- Lumenbuds: 5 placed pickups + 2 per creature drop; magnet radius 3.0 m; bob/spin; HUD counter.
- Thornwarden boss (clearing): 220 HP, 1.45 m/s, 22 damage, wakes when hero Z ≥ 6.0, visible ground telegraph ring,
  phase 2 below 50% HP with 1.35× speed and a wider telegraph; death shows the results panel “Grove restored”.
- Defeat at 0 HP shows the defeat panel and auto-restarts after 1.3 s with creatures, pickups and boss reset.

## Scene structure

`scenes/level.tscn` (root `Level`, script `scripts/Game.cs`) builds from `layout_manifest.json`: terrain GLB
(`assets/level/terrain.glb` from `game_blender_terrain.py`), props (GLB from `game_blender_cleanup.py` if present,
otherwise primitive stand-ins), player `CharacterBody3D` (`Player`), follow `Camera3D`, enemies/boss, pickups, and a
`CanvasLayer` HUD (health bar, HP label, Lumenbuds, Creatures, objective, results/defeat panel). All ten cleaned `.glb`
assets are used after Godot imports them (`Dewblob`, `Puffcap`, `Lumenbud`, `Mossrock`, `Glowbark`, `MossyHut`,
`Thornwarden`, `GardenFence`, `Tavi` = cleaned hero with the fitted `Lumenbrand` GLB combined, `Lumenbrand`); missing
assets fall back to coloured primitives so the level stays complete. Static props (Mossrock, Glowbark, MossyHut,
GardenFence) get box/cylinder collision volumes sized from the layout manifest.

## Automated playtest (C#, `--autoplaytest`)

`_autoplaytest` drives the real InputMap actions (`move_*`, `jump`, `attack`, `block`, `restart`) through a bot inside the
game. **Test-only invulnerability is enabled while proving the win path** (`test_only_invulnerability: true` in
`playtest_results.json`); the loss/restart case runs with invulnerability disabled. Checks printed and recorded:
`start_screenshot`, `hero_walk`, `walk_path_ok`, `encounter_screenshot`, `combat_kill`, `pickup_collected`,
`boss_awake`, `boss_phase2`, `boss_defeated`, `win_results_screen`, `win_reached_grove_restored`,
`restart_after_victory_resets`, `loss_restart_resets_encounters` → `PLAYTEST_ALL_PASS`. Screenshots saved with
`get_viewport().get_texture().get_image().save_png()` into `screenshots/` (start, path, hero walk, encounter, pickup,
boss phase 1, boss phase 2, results, defeat).

## MCP tool proof

Godot MCP Pro tools (through `scripts/game_godot_mcp.py`, an MCP stdio client, not the CLI): `get_project_info`,
`build_csharp` (0 errors / 0 warnings, .NET 10), `play_scene`, `get_game_node_properties` (player position before/after
`simulate_action move_forward`), `get_game_screenshot` (`user://mcp_play.png`), `stop_scene`; logs in
`examples/proof_run_godot/logs/mcp_csharp_tools.json`.

## Generated assets and hero

- All eight template assets were generated through ComfyUI (`run_game_pipeline.py --only assets`: Qwen Image 2.1
  concept → TRELLIS.2 low-poly cleanup → UltraTex core or UltraTex Modular texture → LODTailor/TheMeshTrimmer high/low →
  BakeForger normal → unwrap → bake) and cleaned by `game_blender_cleanup.py` into `assets/props/*.glb` with 1 material
  each, bottom-centre pivot and template height / triangle budget.
- Hero: Qwen Image 2.1 hero design → Qwen-Edit-2511 T-pose → TRELLIS.2 core low-poly `Tavi` (19,998 tris, 1.2 m) +
  `Lumenbrand` weapon (1,498 tris, 0.62 m). SkinTokens `09_rig` (25 bones), the 10 clips from `blender_animate.py` +
  a `Block` clip (duplicated from Idle), and `game_blender_weapon_fit.py` attached the weapon at the `RightHand` bone
  (9/9 rigged fit checks pass; `Guard_synthetic` pose added in-script; only HeavyAttack still shows blade-body contact
  on some frames — reported in `stats/weapon_fit_report.json`). The proof game loads the rigged, animated combined GLB
  `Tavi.glb` (`hero_with_weapon_rigged.glb`): its `AnimationPlayer` drives Idle / Run / Jump / Block / LightAttack /
  HeavyAttack / Death, `AnimatePlayer` speeds attack clips to the combo timings, and the sword stays in the hero's
  right hand. `blender_animate.py` lowers the T-pose arms to the sides before swinging them (`arm_rot`/`fore_rot`),
  fixing the earlier arms-out T-pose look.

## Gameplay fixes from playtesting

- WASD is camera-relative: W/S map to the camera forward direction projected on XZ, A/D to the camera right vector
  (the old fixed +X mapping mirrored A/D because the chase camera looks along +Z). The hero faces its movement
  direction with the imported glTF front (+Z): `rotation.y = atan2(facing.x, facing.z)`.
- Ground level: the terrain GLB top is at y = 0.6 m (`GroundY`); the floor collider top, player start, props, pickups,
  enemies and boss are all placed on that surface, so the hero and Thornwarden stand on the grass instead of sinking.
- Boss attacks: the Thornwarden rears back and trembles during wind-up, whips forward/down into a slam with an
  expanding shockwave ring (`SpawnShockwave` / `UpdateShockwaves`), and rocks side-to-side while pursuing; it no longer
  only bounces in place via scale squashes.
- Enemy/boss facing: generated GLBs have their front on +Z, so enemies yaw toward the player with
  `atan2(dir.x, dir.z)` (dormant boss faces down the path, −Z/π). The boss's glowing eyes/chest core now face the
  hero instead of showing its back; slam wind-up/lunge signs match front +Z.
- Fence gate: prop collision boxes now rotate with the prop yaw, and the inner GardenFence pieces were moved apart
  (centres x = -1.85 / +2.15, outer -3.95 / +4.25) so the path opening gives a ~1.9 m visual gate and ~1.5 m of
  collision clearance (previously the unrotated boxes left only ~1.35 m, with the starting x = 0 line just 1 cm from
  the left box edge, so walking straight W felt blocked by an invisible wall).
- Duplicate invisible colliders: Godot's glTF importer converts Blender's `<Name>-colonly` helper meshes into hidden
  `StaticBody3D` nodes and renames them (so the old `-colonly` name check missed them). Those full-bounds bodies
  duplicated the manual colliders and stuck out invisibly around props/terrain. `RemoveCollisionHelpers` now removes
  imported `StaticBody3D` children as well; only the tight manual boxes and floor remain, all inside the visible
  geometry. Verified by a headless scene dump (only TerrainCollision, 4 edge walls and PropCollision boxes).
- Enemy labels + idle: all enemies (2 Dewblob, 2 Puffcap, boss Thornwarden) are present and now carry billboarded
  `Label3D` name tags (`Dewblob`, `Puffcap`, `Thornwarden`); labels hide on death. Idle motion is keyed with holds
  instead of a constant sine ping-pong: the boss uses a 7.5 s weight-shift/breath cycle (`BossIdlePose`), Dewblob uses
  a keyed breathe/squash with hold, and Puffcap does intermittent hops with a grounded rest between them.

## Known limits (this proof run)

- The hero's `Block` animation is a duplicated `Idle` (stand-in probe), and the guard pose used by the fit check is
  synthetic; HeavyAttack still brings the long blade into body contact on some frames (9 max), all other clips 0.
- Terrain is the scripted bevelled slab with vertex colours; path colour in the preset/template was tuned (`#8f8778`)
  after the first proof render came out too orange under Godot's GL Compatibility lighting (`FLOAT_COLOR` linear vertex
  colours). Blender-MCP hand-built terrain was not used.
- Automated playtest uses in-game InputMap actions (`Input.ActionPress` / `Input.action_press`) rather than OS-level
  input; the MCP `simulate_action` path is separately proven with a live movement check through the stdio MCP client.
- Audio/music and export builds were out of scope (same as the reference Kimi pipeline).
