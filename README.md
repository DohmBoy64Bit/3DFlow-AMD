# 3DFlow-AMD — Local Character Pipeline for AMD GPUs (ROCm)

Concept image → turnaround → image-to-3D → cleanup → retopology → UVs → AI texturing (UltraTex) → baking → rigging →
animation, run entirely on a local AMD GPU with ComfyUI + Blender. Self-contained: `setup.py` installs the Python venv
(ROCm PyTorch), ComfyUI v0.49.0, every custom node and every model **inside this folder**.

Proven end to end on an **AMD Radeon RX 7800 XT 16 GB (gfx1101, ROCm 10.2 / HIP 7.17, Windows 11)** with ComfyUI
v0.49.0 and Blender 5.2 LTS — producing the "Cinder Warden" character (8,160 tris, 25-bone Mixamo skin, 10 animation
clips, 3 PBR textures). Evidence: [`docs/PROOF.md`](docs/PROOF.md) and [`examples/proof_run/`](examples/proof_run/).

## Quick start

```powershell
# 0. Prerequisites: Python 3.12, git, Blender 5.2 LTS (in its standard install location or on PATH), AMD GPU with current driver
python setup.py                     # one-shot setup: venv + ROCm torch, ComfyUI v0.49.0, nodes, models, LATO.2, config
python scripts/serve.py start       # start ComfyUI (venv Python, --cache-none, unbuffered, ROCm env)
python scripts/check.py --live      # static + live validation (node classes, inputs, workflows, models)
python scripts/run_pipeline.py      # one command: concept -> turnaround -> 3D -> cleanup -> retopo -> UV -> texture -> bake -> rig -> animation
```

or after setup, just: `pwsh -NoProfile -File scripts\run_pipeline.ps1` (Linux: `sh scripts/run_pipeline.sh`).
Setup flags: `--reuse-models DIR` (hardlink models already downloaded elsewhere), `--only venv,comfyui,nodes,models,lato2,config`,
`--gfx gfx1101` (auto-detected otherwise), `--no-sage` (skip optional SageAttention-ROCm), `--skip-models`.
Optional negative prompts (off by default; proven graphs keep `negative_prompt=""`, `cfg=1.0`): add `--negative "..."`
`--cfg 3.0` to the runner for `01_concept` + `02a_front_apose`, or `--views-negative` / `--views-cfg` for the
experimental 02b views path — see `docs/HUMAN_GUIDE.md` §3b. UltraTex (`07_texture`) has no negative-prompt path.
Optional high-fidelity texture pass (8K, 10 views, Real-ESRGAN): `python setup.py --only ultratex_modular` installs the
AMD fork of [UltraTex-ComfyUI-nodes](https://github.com/DohmBoy64Bit/UltraTex-ComfyUI-nodes) plus its released PEFT
adapters; the laid-out workflow `07b_texture_ultratex_modular` then produces an 8192² textured high-poly GLB
(proven on RX 7800 XT: 13 min 45 s, 76.6 MB GLB) — select it in the runner with `--texture modular` (or
`pipeline.texture_backend` in `config.local.json`; default `core`), see `docs/HUMAN_GUIDE.md` §7b and `docs/PROOF.md`.
Everything is downloaded **one file at a time** (sequential), and everything lands inside this folder.

Optional second module — **CharacterPipeline-Trellis2** (TRELLIS.2 image-to-3D via native ComfyUI 0.49 core nodes,
coarse or full cascade, built-in painter or UltraTex): `python setup.py --only trellis2` downloads the
`Comfy-Org/TRELLIS.2` int8_convrot weights (~8.5 GB, sequential), then
`venv\Scripts\python.exe -I scripts\run_pipeline_trellis2.py --trellis-mode full|coarse --texture ultratex|builtin`.
Full guide: [`docs/CHARACTERPIPELINE_TRELLIS2.md`](docs/CHARACTERPIPELINE_TRELLIS2.md).

Optional third module — **GodotGamePipeline** (LLM-agnostic, game-agnostic small 3D game pipeline adapted from
PixelArtistry's Kimi Game Pipeline): fill or pick a `game_template.json`, follow ten prompts with any AI agent (or use the
asset runner), and build/playtest the game in Godot 4.8 (C# mono or GDScript standard) with Godot MCP Pro tools as the
default interface. `python setup.py --only game` stages Godot 4.8 standard + mono and your Godot MCP Pro package under
`tools/`; `python setup.py --only mr_mak` optionally clones Mr. Mak Workspace and installs the `godot-game-pipeline`
skill. Full guide: [`docs/GODOTGAME_PIPELINE.md`](docs/GODOTGAME_PIPELINE.md).

Manual, step-by-step instructions (both the one-command way and clicking/running each workflow in ComfyUI and each
Blender script by hand): [`docs/HUMAN_GUIDE.md`](docs/HUMAN_GUIDE.md).

## What's in the box

| Path | Contents |
|---|---|
| `setup.py` | Installs venv + ROCm PyTorch 2.15.0+rocm10.2.0, ComfyUI v0.49.0, requirements, 8 custom nodes, all models, LATO.2 (ZGltYQ/ComfyUI-LATO2), detects Blender, writes `config.local.json`. |
| `scripts/` | `run_pipeline.py` (one-command runner), `run_pipeline_trellis2.py` (TRELLIS.2 module runner), `run_game_pipeline.py` + `game_*.py` (GodotGamePipeline asset runner, template/Godot/Blender/MCP helpers), `qwen_image_edit.py` (free-form Qwen-Image-Edit-2511 image editing + optional BiRefNet transparent cutout), `serve.py`, `comfy_run.py`, `check.py`, `blender_preview.py`, `blender_quadriflow.py`, `blender_uv_chart.py`, `blender_bake_ao.py`, `blender_animate.py`, `blender_anim_proof.py`, `cleanup_islands.py`, `contact_sheets.py`, `make_context_sheet.py`, `build_workflows.py`, `build_layouts.py`, `build_trellis2_workflows.py`, `build_trellis2_layouts.py`, `build_game_workflows.py`, `build_game_layouts.py`, `layout_ui.py`, `api_to_ui.py`, `flowlib.py` |
| `workflows/CharacterPipeline/` | `api/` (API-format ComfyUI graphs), `ui/` (laid-out UI workflows ready to open in ComfyUI), `layout/` (layout specs), `manifest.json` |
| `workflows/CharacterPipeline-Trellis2/` | Self-contained TRELLIS.2 module: shared stages mirrored + `03a`–`03d` native TRELLIS.2 graphs (coarse/full × ultratex/builtin painter), laid-out UI, layout specs, `manifest.json` |
| `workflows/GodotGamePipeline/` | LLM-agnostic game module: four ComfyUI game graphs (concept, hero T-pose, low-poly asset × core UltraTex / UltraTex Modular), fillable `templates/game_template.json` + presets, ten prompts, Mr. Mak skill; laid-out UI, layout specs, `manifest.json` |
| `workflows/ImageEditQwen/` | Free-form image editing graph (`graph/qwen_image_edit2511.json`, Qwen-Image-Edit-2511 int8 + Lightning 4-step) driven by `scripts/qwen_image_edit.py`, with optional BiRefNet transparent cutout; worked logo example in `examples/logo_edit/` |
| `workflows/ImageGenQwen/` | Qwen Image 2.1 generation graph (`graph/qwen_image21_ref.json`, text-to-image or reference-conditioned) driven by `scripts/qwen_image_generate.py`, with optional BiRefNet transparent cutout + matte clean-up; worked new-logo example in `examples/logo_gen/` |
| `workflows/ModuleTemplate/` | Skeleton + example for adding another pipeline (props, image-only, ...) — see `docs/MODULES.md` |
| `01_concept` … `10_animation`, `final/`, `logs/`, `previews/` | Stage outputs, final deliverables, logs, proof renders (created at runtime; git-ignored) |
| `docs/` | `HUMAN_GUIDE.md`, `MODULES.md`, `CHARACTERPIPELINE_TRELLIS2.md`, `GODOTGAME_PIPELINE.md`, `PROOF.md` (proof-run evidence ledger) |
| `examples/proof_run/` | Small artefacts of the proof run: previews, stats JSONs, clips JSON, logs |
| `examples/proof_run_trellis2/` | Small artefacts of the CharacterPipeline-Trellis2 proof runs (all four option combinations) |
| `examples/proof_run_godot/` | Small artefacts of the GodotGamePipeline proof (workflow UI previews, concept/hero images, asset previews, Lumenwood Grove game sources/screenshots, MCP logs, playtest results) |
| `examples/logo_edit/` | ImageEditQwen worked example (Cinder Rabbit logo edit: prompt, raw edit, transparent RGBA result, background previews, submitted API workflow) |
| `examples/logo_gen/` | ImageGenQwen worked example (new Cinder Rabbit logo generated by Qwen Image 2.1 from the supplied reference: prompt, raw output, transparent RGBA result, previews, workflow, metadata) |
| `trellis2/` | CharacterPipeline-Trellis2 runtime outputs (created by `run_pipeline_trellis2.py`; git-ignored) |
| `CLAUDE.md` | Agent-facing instructions for this pipeline on AMD (hardware, stack, rules, quirks) |

## Pipeline stages (workflows + scripts)

| Stage | Workflow (`workflows/CharacterPipeline/`) | Script (when outside ComfyUI) |
|---|---|---|
| 1 Concept | `01_concept` — Qwen Image 2.1 (1408², 25 steps, cfg 1.0) | — |
| 2 Turnaround | `02a_front_apose` — Qwen 2.1 A-pose edit; `02b_turnaround_views` — Qwen-Image-Edit-2511 with Angles + Lightning LoRAs ×4 views (back, right, three-quarter, left). Two graphs so the 19.5 GB 2511 stack has the GPU/RAM to itself. | — |
| 3 Image to 3D | `03_image_to_3d` — BiRefNet masks → VecShape (512, 50 steps) → Direct3D-V3 multiview refine (1536, 8 steps, dual contouring, front+back+right) | — |
| 4 Cleanup | `04_cleanup` — MeshQuad Reconstruct → WTiVo Watertight → LODTailor Trimmer 300k | `cleanup_islands.py` (0.5% floaters + manifold check) |
| 5 Retopo (two equal variants) | `05a_retopo_lato2` — LATO.2 Low-Poly Remesh node (ZGltYQ/ComfyUI-LATO2) | `blender_quadriflow.py --faces 4400` (variant B) |
| 6 UVs | — | `blender_uv_chart.py` (directional charting + unwrap + pack; low + high; exports material-less GLBs so ORM factors pass through) |
| 7 Texture | `07_texture` — UltraTex FLUX.2 klein 9B, **extra_views ON** for albedo (front reference + right/back/left required) and a clean **extra_views OFF** conditioning for the MR pass, bake 4096. Optional high-fidelity variant: `07b_texture_ultratex_modular` — UltraTex Modular (10 views @2048 + Real-ESRGAN + MR @1536 + 8192 Quality bake) | — |
| 8 Bake | `08a_bake` — BakeForger (normal/base colour 4096, roughness/metallic 2048, fallback ALWAYS); `08b_assemble` — ApplyTextureToMesh + AO; `pbr_postpass.py` — deterministic dielectric metal/gloss clean-up + GLB material check | `blender_bake_ao.py` (Cycles AO 2048/64), `pbr_postpass.py` |
| 9 Rig | `09_rig` — SkinTokens (Mixamo, articulation, 10 beams) | — |
| 10 Animation | — | `blender_animate.py` (10 clips, 24 fps, analytic leg IK), `blender_anim_proof.py`, `contact_sheets.py` |
| End-to-end 01–04 | `e2e_01_concept_to_04_cleanup` — concept **or 1B uploaded image** (switch node) → A-pose → 4 views → VecShape → Direct3D → cleanup | — |
| End-to-end 08–09 | `e2e_08_bake_to_09_rig` — BakeForger → ApplyTextureToMesh (+AO) → SkinTokens → SaveGLB | — |

### CharacterPipeline-Trellis2 module (stage 3 = native TRELLIS.2)

`workflows/CharacterPipeline-Trellis2/` + `scripts/run_pipeline_trellis2.py` reuse stages 1–2 and 4–10 unchanged and
replace image-to-3D with ComfyUI 0.49 **core** TRELLIS.2 nodes + `Comfy-Org/TRELLIS.2` int8_convrot weights (no custom
node pack / wheels). Stage 3 has two independent options: `--trellis-mode coarse` (512 shape only) or `full` (default;
512 + upsample cascade to 1024), and `--texture builtin` (TRELLIS.2 built-in painter: texture slat → voxel bake 2048,
UltraTex skipped) or `ultratex` (default; stage 03 mesh feeds the established `07_texture` UltraTex pass). Graphs:
`03a_trellis2_coarse_mesh`, `03b_trellis2_full_mesh`, `03c_trellis2_coarse_builtin_paint`, `03d_trellis2_full_builtin_paint`.
Outputs go to `trellis2/` (override with `--output-dir`), logs to `logs/trellis2/`. Details, commands and proof:
[`docs/CHARACTERPIPELINE_TRELLIS2.md`](docs/CHARACTERPIPELINE_TRELLIS2.md).

### GodotGamePipeline module (LLM-agnostic local game creation)

`workflows/GodotGamePipeline/` adapts PixelArtistry's Kimi Game Pipeline to this PC without any LLM lock-in or game
lock-in: game definitions live in a fillable `game_template.json` (blank schema + presets), ten prompts drive any AI agent
or human, and four adapted ComfyUI workflows produce concepts (`01_concept_qwen_image21`), a hero T-pose
(`02_hero_tpose_qwen_edit2511`) and game low-poly assets via TRELLIS.2 fast profile + normal bake + either core UltraTex
(`03_lowpoly_asset_trellis2_core`) or the optional UltraTex Modular fork (`03b_lowpoly_asset_trellis2_modular`). Blender
cleanup/terrain/lineup scripts are deterministic (optional Blender MCP path documented); Godot 4.8 projects can be C# on
the mono build or GDScript on the standard or mono build; Godot MCP Pro tools are the default interface (CLI optional).
Setup: `python setup.py --only game` (Godot 4.8 + MCP Pro under `tools/`) and optionally `--only mr_mak`. Details:
[`docs/GODOTGAME_PIPELINE.md`](docs/GODOTGAME_PIPELINE.md).

### ImageEditQwen module (free-form image editing + transparent cutout)

`workflows/ImageEditQwen/graph/qwen_image_edit2511.json` is the same proven Qwen-Image-Edit-2511 int8 + Lightning
4-step stack used by the hero T-pose graph, parameterised for any input image and edit instruction by
`scripts/qwen_image_edit.py`. The CLI uploads the source to ComfyUI, fills the prompt/seed/save prefix, can append the
core BiRefNet `RemoveBackground` → `InvertMask` → `JoinImageWithAlpha` nodes for a transparent RGBA PNG, resizes back
to the input size and writes metadata. Worked example: `examples/logo_edit/` (Cinder Rabbit logo: circuit traces
removed, subtitle replaced with `AI AGENT WORKSPACE`, black background made transparent). Details:
[`workflows/ImageEditQwen/README.md`](workflows/ImageEditQwen/README.md).

Companion **ImageGenQwen** module (`workflows/ImageGenQwen/graph/qwen_image21_ref.json` + `scripts/qwen_image_generate.py`)
uses Qwen Image 2.1 itself for text-to-image or reference-conditioned generation (a new logo based on an existing
one) with the same BiRefNet transparent cutout and optional matte smoothing/unpremultiply; worked example in
`examples/logo_gen/`. Details: [`workflows/ImageGenQwen/README.md`](workflows/ImageGenQwen/README.md).

Every workflow exists twice: `api/<name>.json` (API format, as submitted) and `ui/<name>.json` (UI format for ComfyUI's
graph editor, laid out in coloured stage groups, copied to `comfyui/user/default/workflows/CharacterPipeline/`).
Workflows contain no machine-specific paths: inputs are `cp_*` names staged into `comfyui/input/`, and Blender nodes
use the portable `"blender_path": "blender"` placeholder that the runner replaces with your configured Blender.

## AMD notes

- **ROCm PyTorch**: `torch[device-gfxXXXX]==2.15.0+rocm10.2.0`, `torchvision[device-gfxXXXX]==0.29.2+rocm10.2.0` from
  `https://stable.repo.amd.com/rocm/whl-next/` (GPU architecture auto-detected from the GPU name or `--gfx`).
- **Never** set `PYTORCH_HIP_ALLOC_CONF`/`PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True` — it balloons host RAM and
  hangs on this ROCm/Windows build. `serve.py` and the LATO.2 runtime do not set it.
- Optional SageAttention-ROCm (`ComfyUI-VecShape/requirements-amd-sage.txt`: `sageattention-rocm`, `triton-windows`,
  `rocm-sdk-devel`) is installed on Windows; without it VecShape/Direct3D fall back to SDPA (`auto`).
- Custom AMD forks (public, under `DohmBoy64Bit`):
  [VecShape-ComfyUI-nodes-AMD](https://github.com/DohmBoy64Bit/VecShape-ComfyUI-nodes-AMD),
  [Direct3D-V3_Comfyui_Nodes_AMD](https://github.com/DohmBoy64Bit/Direct3D-V3_Comfyui_Nodes_AMD),
  [ComfyUI-WTiVo-WatertightVoxel-AMD](https://github.com/DohmBoy64Bit/ComfyUI-WTiVo-WatertightVoxel-AMD),
  [ComfyUI-Mesh-Quad-Reconstruct](https://github.com/DohmBoy64Bit/ComfyUI-Mesh-Quad-Reconstruct),
  [LODTailor-Bake-Forger](https://github.com/DohmBoy64Bit/LODTailor-Bake-Forger),
  [LODTailor-The-Mesh-Trimmer-ComfyuiNode](https://github.com/DohmBoy64Bit/LODTailor-The-Mesh-Trimmer-ComfyuiNode).
  Upstream: [ComfyUI-SkinTokens](https://github.com/Aero-Ex/ComfyUI-SkinTokens),
  [ComfyUI-LATO2](https://github.com/ZGltYQ/ComfyUI-LATO2), ComfyUI `v0.49.0`.
- `ComfyUI-GGUF` is intentionally not installed (`int8_convrot` models run natively via `comfy_kitchen`).

## Licence

MIT for this repository's own code and docs (see `LICENSE`); third-party projects, models and weights keep their own
licences (noted in `LICENSE`). PixelArtistry's original article describes the reference pipeline.
