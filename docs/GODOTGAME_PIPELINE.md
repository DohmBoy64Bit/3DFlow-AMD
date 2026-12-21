# GodotGamePipeline — LLM-agnostic, game-agnostic game creation module

`workflows/GodotGamePipeline/` + `scripts/` bring PixelArtistry's **Kimi Game Pipeline** (concept → image-to-3D game
assets → Blender cleanup → Godot game + automated playtest) to this repository's AMD/ROCm PC, with deliberate changes:

- **LLM-agnostic.** No Kimi anywhere. The pipeline is ten Markdown prompts (`prompts/01..10`) plus a rules block that any
  AI agent or human can follow. The AI only needs file/shell access, ComfyUI on port 8188, the repo's scripts and Godot
  MCP Pro tools.
- **Game-agnostic.** The game is defined by a fillable JSON template: blank schema
  `templates/game_template.json` plus presets (`templates/presets/cozy_forest_action.json` = proof game *Lumenwood
  Grove*, `arena_wave.json` = *Cogspark Arena*, `moonlit_exploration.json` = *Tidepool Lanterns*). A human fills it by hand
  or an AI fills it from a one-line/short description, then `game_template.py` validates it and renders `game-design.md`.
- **Godot 4.8, C# or GDScript.** `godot.edition` = `mono` (runs C# and GDScript) or `standard` (GDScript only);
  `godot.language` = `csharp` or `gdscript`. The proof covers both a C# project on Godot 4.8 mono and a GDScript project
  on Godot 4.8 standard.
- **Godot MCP Pro by default, CLI optional.** Agents use the MCP tools (`godot-mcp-pro`, 208 tools: scenes, nodes,
  scripts, `build_csharp`, `play_scene`, input simulation, screenshots, runtime inspection). The bundled `godot-cli` is a
  fallback only. `scripts/game_godot_mcp.py` is a small stdio MCP helper used by deterministic scripts/proofs.
- **Everything in one organised folder.** `python setup.py --only game` stages Godot 4.8 standard + mono and your
  Godot MCP Pro package under `<repo>/tools/` (git-ignored); assets and the game project live in the user's project folder
  (`game_template.json`, `concepts/`, `hero/`, `props/`, `game/`, `prompts/`); ComfyUI runtime stays in `<repo>/comfyui`.

## What was copied/adapted from the Kimi Game Pipeline

Source: [pixelartistry/PixelArtistry-Kimi-Game-Pipeline](https://github.com/pixelartistry/PixelArtistry-Kimi-Game-Pipeline)
(guide pages index/comfyui/prompts/tips; workflow JSON base MIT, © Comfy Org / PixelArtistry). Local3D was used only as
reference, never as source of truth.

| Kimi reference | This module |
|---|---|
| `Kimi_Concept_QwenImage21_API.json` (1024², Qwen 2.1) | **`01_concept_qwen_image21`** — same 1024²/25-step/cfg-1.0 concept pass on our installed `qwen_image_2.1_int8_convrot` + `QwenImage21Cache` stack; default prompt/negative replaced by the template's style prefix + first asset + framing; runner patches prompt/seed/prefix per asset. |
| `Kimi_T3e_Rowan_QwenEdit2511.json` (UI, GGUF edit model) | **`02_hero_tpose_qwen_edit2511`** — API graph with our `qwen_image_edit_2511_int8_convrot` + Lightning 4-step LoRA (no GGUF), AuraFlow 3.1, CFGNorm, Kontext scale, two `TextEncodeQwenImageEditPlus` + reference-latent method; generic T-pose edit prompt (proportions locked); runner stages `cp_hero_concept.png`. |
| `Kimi_LowPoly_GameAsset[_TRELLIS2].json` (Pixal3D/TRELLIS.2 switch, GGUF UltraTex, MemoryCleaner, WTiVoFastMergeByDistance, core/Save3DAdvanced nodes) | **`03_lowpoly_asset_trellis2_core`** and optional **`03b_lowpoly_asset_trellis2_modular`** — TRELLIS.2 fast profile 12 structure / 12 shape / 8 upsample steps at 1024, MeshQuad 1024 (remove inner faces), WTiVo 1024/1024, LODTailor high cap 50k (passes 100), low-poly trimmer with template `target_tris` (reference 6k default; budgets 1.5k–10k per asset), `UnwrapMesh` pec 1536, `MeshSmoothNormals` 180°, normal-only `LODTailorBakeForger` (2048 normal, AUTO fallback, reference cage factors 0.019/0.029/0.02/0.092, output slot **2** = normal), then **core UltraTex** (proven int8 FLUX.2 klein + LoRAs, 6 orbit views, 2048 bake) or **UltraTex Modular** (fork: 12 albedo + 6 MR views @1024, surface bake 2048, apply + export). |
| UltraTex GGUF low-VRAM stack (`UnetLoaderGGUF`, `CLIPLoaderGGUF`, Qwen3-8B, flux2-vae) | Not installed here. Replaced by our proven int8 stack: `UNETLoader(flux-2-klein-base-9b_int8_convrot)` + `ultratex_flux2_vae_fp32` + `UTXApplyForegroundDecoder` + `ConditioningLoader(flux-2-klein-9b_empty_prompt)`. No GGUF nodes needed. |
| `MemoryCleaner`, `WTiVoFastMergeByDistance` | Not available in the installed node set; removed (memory cleanup nodes are pass-through; fast-merge is an optional vertex-dedup optimisation). Documented deviation. |
| `Pixal3D` geometry branch + MoGe FOV helper | Dropped: our PC has TRELLIS.2 int8 (fast profile, 1024 cascade) rather than Pixal3D/MoGe downloads. The workflow keeps the reference's TRELLIS.2 numbers. |
| LODTailor-Bake-Forger with GLB sockets | Our AMD fork (DohmBoy64Bit/LODTailor-Bake-Forger, commit `5016bd7`) now accepts both `FILE_3D` (Load3DAdvanced) and `FILE_3D_GLB` (MeshToFile3D) so the game workflow can feed in-graph meshes directly. |
| `Blender MCP` interactive cleanup (stage 6) | **Deterministic scripts by default** (`game_blender_cleanup.py`, `game_blender_terrain.py`, `game_blender_lineup.py`); prompt 06 also documents the optional interactive Blender MCP path with identical outputs/checks. |
| Godot MCP wiring from `config/mcp.example.json` (`@coding-solo/godot-mcp`) | **Godot MCP Pro v1.27.0** installed in `tools/godot-mcp-pro`, plugin in the game project, AI-client config via its own `setup.js` (auto-detects Claude Code/Codex/Cursor/VS Code etc.), and tool-calling usage in prompts/helpers. |
| Prompt set (Kimi K3.1 Pro, Godot 4.7, hard-coded game) | Rewritten LLM-agnostically and game-agnostically (Godot 4.8, edition/language from template, template placeholders `{{PROJECT}}`, `{{AI_AGENT}}`, `{{GODOT_EDITION}}`, `{{LANGUAGE}}`); hard-coded asset lists replaced by `game_template.json` / `game-design.md`; stages 1–10 preserved in build order; stage 10 generalised to weapon attach/grip fit measurements. |

## Setup (once)

```powershell
# base stack (as for CharacterPipeline)
python setup.py                                      # venv + ComfyUI 0.49 + nodes + CharacterPipeline models + LATO.2
python setup.py --only trellis2                      # TRELLIS.2 int8 models (~8.5 GB, sequential)
python setup.py --only ultratex_modular              # optional: UltraTex Modular fork + PEFT adapters/decoder (for 03b)
# Godot 4.8 + MCP Pro into <repo>/tools
python setup.py --only game                          # downloads Godot 4.8 standard; downloads mono zip or --godot-mono-dir PATH;
                                                     # copies your Godot MCP Pro package with --godot-mcp-pro PATH
```

`tools/` layout (git-ignored):

```
tools/
  godot/4.8-standard/Godot_v4.8-stable_win64_console.exe   # GDScript on the standard build
  godot/4.8-mono/Godot_v4.8-stable_mono_win64.exe           # C# (and GDScript) on the .NET build + GodotSharp/
  godot-mcp-pro/                                           # your purchased Godot MCP Pro package (server + addon + bundled node)
```

Godot MCP Pro is a paid package and is not redistributed here. On this eval PC it was copied from a local folder into
`tools/godot-mcp-pro` (the server is a Node.js app; `runtime/win-x64/node.exe` is bundled). `.NET SDK 10` is required for
C# projects (Godot 4.8 targets `net10.0` / `Godot.NET.Sdk/4.8.0`); Node 18+ is required for the MCP server (Node 26 was
used here, the bundled node also works).

### MCP setup for the AI client (global or project)

For the Claude Code harness used in this eval, Godot MCP Pro is installed user-scoped:

```powershell
claude mcp add --scope user godot-mcp-pro -- `
  "F:/Projects/3DFlow-AMD/tools/godot-mcp-pro/runtime/win-x64/node.exe" `
  "F:/Projects/3DFlow-AMD/tools/godot-mcp-pro/server/build/index.js"
claude mcp list          # godot-mcp-pro ... Connected
```

Reload or restart the AI client after installing/configuring the server so the `godot-mcp-pro` tools appear.
`scripts/game_godot_project.py --project <dir> install-mcp` is the project-scoped equivalent: it runs Godot MCP Pro's
own `setup.js` with `--client auto` (detects Claude Code / Codex / Cursor / VS Code / Antigravity from environment markers
and home folders), installs the `addons/godot_mcp` plugin into the game project, writes `.mcp.json` (and client-specific
config when detected), copies the MCP skills guide into the project `.claude/skills.md`, and prints the "reload or
restart your client" note. Add `--global` to also register the server user-scoped for Claude Code
(`claude mcp add --scope user godot-mcp-pro -- <node> <server/build/index.js>`). Use `--client claude-code,codex` to
force clients, `doctor` to diagnose, `status` to show tool versions/paths. In this eval, `--client auto` detected `claude-code,codex` and wrote both configs.

## Project quick start (human or any AI)

```powershell
# 1. create your project folder with game_template.json
Copy-Item workflows\GodotGamePipeline\templates\presets\cozy_forest_action.json game_template.json      # or templates\game_template.json
Copy-Item -Recurse workflows\GodotGamePipeline\prompts prompts
# 2. validate the template and render the readable design document
python scripts\game_template.py validate game_template.json
python scripts\game_template.py render-design game_template.json game-design.md
# 3. scaffold the Godot 4.8 project (C# mono or GDScript standard per template) and install MCP into it
python scripts\game_godot_project.py --project . scaffold
python scripts\game_godot_project.py --project . install-mcp
# 4. run deterministic asset stages (ComfyUI + Blender), one job at a time
python scripts\run_game_pipeline.py --project . --only validate,design,concepts,hero_design,hero_tpose,hero_mesh,weapon_fit,assets,cleanup,terrain,lineup
# 5. open the project in Godot and ask your AI (MCP tools configured) to follow prompts/01..10 in order
```

`run_game_pipeline.py` steps: `validate`, `design`, `concepts` (one concept per template asset via 01), `hero_design`
(4 hero concepts), `hero_tpose` (02; use `--hero-concept PATH` to pick the chosen design, `--takes N` for candidates),
`hero_mesh` (hero + optional weapon through the chosen low-poly workflow), `weapon_fit` (`game_blender_weapon_fit.py`:
parents the cleaned weapon to the hero hand, measures grip/mirroring/body-contact/tip direction across all animation
clips and renders close-ups; metrics JSON + checks), `assets` (every asset through 03/03b selected by
`texture_backend`: per-asset `core`/`modular`/`default` → template `pipeline.texture_backend`; `--asset ID` filters,
`--texture core|modular` overrides), `cleanup` (per-asset script → `game/assets/props/<Name>.glb` + `.blend` + metrics),
`terrain`, `lineup`. Logs go to `<project>/<pipeline.output_dir>/runner_log.json` and per-stage logs.

## Game templates

- `templates/game_template.json` — fillable blank schema: `design` (genre/camera/setting/core loop/controls/combat/loot/
  win/loss/HUD/scope/risks), `style` (shared prefix, framing text for clean image-to-3D, negative prompt, palette),
  `generation` (1024², 25 steps, cfg 1, takes, seeds, T-pose 4 steps), `hero` (+ optional `weapon`), `assets` (id, name,
  kind monster/pickup/prop/boss, role, image prompt, `size_m` in metres [width X, height Y, depth Z], `target_tris`,
  `collision` none/box/convex_hull/cylinder_trunk, code animation, `texture_backend`, optional `rotation_z_deg`,
  `lowpoly_params`), `terrain` (slab size/bevel/colours/path), `godot` (`version` 4.8, `edition` mono|standard, `language`
  csharp|gdscript, `project_dir`, renderer, viewport, main scene, input actions), `pipeline` (workflow names, texture
  backend, output_dir) and `ai` placeholders.
- Presets: `cozy_forest_action.json` (proof: *Lumenwood Grove* — Tavi the lantern-keeper, Dewblob, Puffcap, Lumenbud,
  Mossrock, Glowbark, Mossy Hut, Thornwarden boss, Garden Fence; 8 assets + hero/weapon, core and modular backends),
  `arena_wave.json` (*Cogspark Arena*), `moonlit_exploration.json` (*Tidepool Lanterns*).
- `scripts/game_template.py` validates templates (including edition/language compatibility), renders `game-design.md`,
  prints combined prompts and lists assets.

## Prompts (LLM-agnostic)

`workflows/GodotGamePipeline/prompts/`:
`_rules.md` (standing rules: installed tools only, ComfyUI 8188 one job at a time, Godot MCP tools first with CLI optional,
measure don't guess, inspect visuals, no running jobs at turn end, summary), `README.md`, and
`01_game_design.md`, `02_concept_images.md`, `03_hero_tpose.md`, `04_optimize_3d_workflow.md`,
`05_generate_game_assets.md`, `06_blender_cleanup.md` (scripts default + optional Blender MCP window path),
`07_godot_level.md`, `08_polish.md`, `09_gameplay_playtest.md`, `10_weapon_attach_fix.md`. Save the files in the project
as `prompts/` and tell any AI to read each prompt in order with `_rules.md`.

## Godot helpers and MCP

- `scripts/game_godot_project.py --project DIR scaffold` writes `project.godot` (name, main scene, renderer, viewport,
  input actions from the template), directories, `scenes/level.tscn` placeholder, and for C#: `*.csproj`
  (`Godot.NET.Sdk/4.8.0`, `net10.0`, `Nullable=enable`, `EnableDynamicLoading`), `*.sln`, and a `NuGet.Config` with the
  bundled local `GodotSharp/Tools/nupkgs` source plus nuget.org.
- `scripts/game_godot_project.py --project DIR install-mcp|doctor|status` (see above).
- `scripts/game_godot_mcp.py --project GAME call <tool> --args-json '{...}'` / `list-tools` / `describe <tool>` is a tiny
  MCP stdio client used by scripts and the proof: it speaks the MCP protocol to `tools/godot-mcp-pro/server/build/index.js`
  with `GODOT_MCP_PROJECT` set, invokes tools by name (not the CLI), e.g. `get_project_info`, `build_csharp`,
  `play_scene`, `get_game_scene_tree`, `get_game_node_properties`, `simulate_action`, `get_game_screenshot`, `stop_scene`.
  An AI client with Godot MCP Pro configured calls the same tools directly (the default in the prompts). This machine's
  Claude Code has the server user-scoped, so the tools appear directly; the stdio helper remains for headless/scripted
  use. Live-input MCP tools (`simulate_action`/mouse) drive the real desktop/focused game window, so for unattended
  automation prefer the in-game `--autoplaytest` or run the helper while the game window is focused.
- Optional Blender MCP: prompt 06 documents the interactive window workflow for AI clients that have Blender MCP
  connected (this machine's client also exposes a `blender` MCP server); scripts remain the proven default.

## Optional: Mr. Mak Workspace harness

[witnesstodark/mr-mak-workspace](https://github.com/witnesstodark/mr-mak-workspace) (MIT) is a desktop workspace for running
CLI coding agents (Claude Code, Codex, Antigravity, OpenCode, Kimi Code, …) in project tabs with skills/cards/reports. It is
optional; the module works with any AI client or none. Setup:

```powershell
python setup.py --only mr_mak            # clones into tools/mr-mak-workspace (or --mr-mak-dir <local clone>)
```

The step clones the workspace, installs our `godot-game-pipeline` skill into `.agents/skills/godot-game-pipeline/SKILL.md`
and `.claude/skills/godot-game-pipeline/SKILL.md` (identical copies, matching its `npm run skills:sync` layout; the
workspace's own `node scripts/sync-skills.mjs --check` reports all 376 skill files identical) and adds
`processes/godot-game-pipeline.md`. Launch Mr. Mak with its installer / `Setup.ps1 -Mode Desktop` / `Start Mr. Mak.cmd`,
open your game project folder, pick your installed CLI agent, make sure Godot MCP Pro is configured for it
(`scripts/game_godot_project.py --project . install-mcp`, or `claude mcp add --scope user ...`), reload/restart the client
if needed, and ask the agent to use the `godot-game-pipeline` skill. Mr. Mak's `.mcp.json` starts empty by design; project
and global MCP servers are listed in its MCP panel.

## Proof, artifacts and honest gaps

See [`PROOF.md`](PROOF.md) § *GodotGamePipeline module* and [`examples/proof_run_godot/`](../examples/proof_run_godot/):
the four laid-out workflows (all `overlaps=0 outside=0 titleOverflow=0`); **all eight preset assets** generated through
ComfyUI (TRELLIS.2 + UltraTex core or Modular) and cleaned into GLBs; hero Tavi + Lumenbrand weapon generated, rigged
(SkinTokens), animated (10 clips + Block stand-in) and measured with the stage-10 weapon-fit script (9/9 rigged checks,
T-pose fit 0 body contacts, only HeavyAttack blade contacts 9); the **Lumenwood Grove** proof game in Godot 4.8 C#
(mono) **and** a full-parity GDScript/standard port, both playing the rigged/animated hero (`AnimationPlayer`: Idle,
Run, Jump, LightAttack, HeavyAttack, Block, Death) with camera-relative WASD, terrain-top grounding and a rearing/
slamming Thornwarden boss with shockwave, and both passing the **13/13 autoplaytest** with every GLB asset visible
(screenshots inspected); MCP tool calls via the stdio helper (`get_project_info`, `build_csharp` 0 errors 0 warnings,
`play_scene`, input simulation, screenshot, runtime properties); Blender-MCP cleanup of Dewblob; and an optional
Mr. Mak Desktop source build (exe + NSIS installer). Remaining limits (Block Idle-copy stand-in / synthetic guard
pose, HeavyAttack blade contacts, lineup script unexercised, Mr. Mak GUI not launched) are listed in `PROOF.md`.

After regenerating any `game/assets/**/*.glb`, run Godot's importer before playing
(`Godot_... --headless --path <game> --import`); running the game directly does not re-import changed GLBs.
