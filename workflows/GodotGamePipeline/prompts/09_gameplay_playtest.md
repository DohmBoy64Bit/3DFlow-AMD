# 09 · Gameplay and the self-playing test

Add the gameplay from the game design so the level can be played from the start to the win state. Read `game-design.md`
(`design` and asset list) and `game/README.md`. Use the configured Godot language (`godot.language`) and edition.

Build, in this order:
1. **Hero combat** — combo count, hit windows and buffer from `design.combat` (use real clip lengths when a rigged
   hero exists; otherwise drive code-driven swing timing). Block reduces damage by
   `block_damage_multiplier`. Hero HP = `hero_hp`, hit protection = `hit_protection_s`, death/defeat state at 0 HP.
2. **Creatures** — simple state machines (idle, pursue, telegraph, attack, recover, hit, die) for each monster type in
   the asset list, with the code animation from the template (squash and stretch, hit flash, dissolve on death). Use the
   spawn markers. Check each marker: creatures must spawn on open, walkable ground.
3. **Loot** — drops and pickups from `design.loot`; pickups fly toward the hero when close and increment the HUD
   counter.
4. **Boss** — wakes when the hero enters the clearing, with readable ground telegraphs and a faster second phase below
   `boss_phase2_hp_fraction` HP (`boss_phase2_speed_multiplier`).
5. **HUD** — the elements listed in `design.hud`.
6. **Win and loss** — results panel with time, kills and pickups when the win condition is met; at 0 HP an immediate
   restart with encounters and pickups reset.
If time runs short, finish 1–3 and the win/loss loop before polishing the boss. Keep the frame rate playable (measure
it).

Check your work: write an automated playtest that drives the **real inputs** (movement, mouse aim, attacks, block) —
prefer Godot MCP Pro's runtime tools (`play_scene`, `simulate_key`/`simulate_action`, `capture_frames`,
`get_game_scene_tree`, `get_game_node_properties`) or a headless GDScript/C# test runner as fallback. It must clear each
encounter, collect loot, beat the boss to the results screen, and also test losing and restarting. Use invulnerability
or extra damage only inside the test and say so in the README. Print a pass/fail line per check. Take screenshots of
each encounter, a pickup, both boss phases, the HUD, the results screen and the restart. The game runs with no errors or
warnings.

Update `game/README.md`: controls, combat numbers, each creature's behaviour, test results, and what is still missing.
