# Proof-run artefacts — GodotGamePipeline (small, tracked)

Evidence for the GodotGamePipeline module proof in [`docs/PROOF.md`](../../docs/PROOF.md) § *GodotGamePipeline module*.
Produced in the evaluation clone `3DFlow-AMD-eval\repo` on the AMD Radeon RX 7800 XT 16 GB machine with ComfyUI v0.49.0,
the optional UltraTex Modular fork, Blender 5.2.1, Godot 4.8 mono + standard, Godot MCP Pro v1.27.0 and .NET SDK 11.
Large GLBs/textures/runtimes are not tracked.

```
previews/ui_previews/            laid-out UI screenshots of the four ComfyUI graphs (overlaps=0 outside=0 titleOverflow=0)
previews/concepts/*.png          8 Qwen Image 2.1 asset concepts (01_concept_qwen_image21)
previews/hero_concept.png        Tavi hero concept (135.4 s) + hero_tpose.png (Qwen-Edit-2511, 113.0 s)
previews/assets/*.png            raw asset previews (front, three_quarter) for all 8 generated GLBs
previews/core/, previews/modular/ UltraTex core and Modular texture-result previews
previews/hero/                   hero/weapon previews, rigged + T-pose weapon-fit close-up renders
previews/game_csharp/*.png       final autoplaytest screenshots (all 8 GLBs + terrain visible, muted path, animated hero, 11_hero_attack, 12_boss_slam) and the
                                 earlier MCP get_game_screenshot (mcp_play.png, captured before all assets were imported)
previews/game_standard/*.png     GDScript/standard final autoplaytest screenshots (same scene, 13/13 PASS) + earlier MCP shots
maps/                            core + modular Dewblob 2048² basecolor/normal/roughness/metallic (and modular view sheet)
stats/                           cleanup metrics for all 8 assets + hero + weapon, terrain metrics, asset runner JSONs,
                                 hero clip metadata, rigged v2 + earlier T-pose weapon-fit reports, C# + GDScript playtest_results,
                                 runner logs, cleaned_assets_report.json
logs/                            concept/hero/asset runs (asset_runs/), weapon-fit + rig + animate logs, import logs,
                                 autoplaytest C# + GDScript, MCP tool-call logs, Blender-MCP cleanup, Mr. Mak desktop build,
                                 check_live.txt, setup logs, first failed modular attempt (for the fix record)
game_csharp/                     template, game-design.md, layout_manifest.json, project.godot, csproj, Game.cs,
                                 level.tscn, README (full C# proof game source; run with -- --autoplaytest)
game_standard/                   template, project.godot, Game.gd (full parity port), level.tscn (standard/GDScript)
```

Key numbers: all 8 assets generated via ComfyUI (core: Lumenbud 643.4 s, Mossrock 800.5 s, Glowbark 593.0 s,
Thornwarden 798.8 s, hero 460.6 s, weapon 296.0 s; modular: Puffcap 690.2 s, MossyHut 982.4 s, GardenFence 630.3 s,
Dewblob 742.5 s) and cleaned to 1,482–9,986 tris (hero 19,998, weapon 1,498). Hero rig 8.1 s; 10 clips + Block
duplicate; rigged weapon fit 9/9 checks (extreme-clip contacts reported), T-pose fit 0 body contacts. C# and
GDScript/standard both 13/13 PLAYTEST_ALL_PASS with the rigged animated hero (camera-relative WASD, grounded boss, slam + shockwave; 5 kills, 13 Lumenbuds, victory 12.7 s, defeat 7.3 s / 7.7 s, restart
resets); terrain 19,008 tris. MCP: 208 tools, build 0 errors / 0 warnings, simulate_action moved the player; Blender-MCP
Dewblob cleanup 2,000 tris matching script; Mr. Mak sync 376 files + Desktop exe/installer built. Scope limits: see
`docs/PROOF.md`.
