# CLAUDE.md — Local Character Pipeline (AMD / ROCm edition)

This file drives an AI coding agent from concept image to a rigged, animated, textured game character, entirely locally,
on an AMD GPU with ROCm. It is the AMD edition of the PixelArtistry "local character pipeline"
(https://pixel-artistry.com/blog/local-character-pipeline/): stages 1–9 of the article, with article stage 10 (Game
engine export) out of scope. Everything is self-contained inside this repository folder: Python venv, ComfyUI, custom
nodes, models, scripts, workflow files (`scripts/setup.py` installs all of it). Paths in this file are relative to the
repository root; nothing is tied to one machine's directory layout.

## Machine (the configuration this repository was proven on)

- **GPU / VRAM:** AMD Radeon RX 7800 XT 16 GB (gfx1101, RDNA3), ROCm 10.2 / HIP 7.17, torch 2.15.0+rocm10.2.0,
  Windows 11, Ryzen 5 7600, 32 GB RAM. Other RDNA2/3/4 AMD cards should work with the matching `--gfx` extra in
  `setup.py`; only the RX 7800 XT combination was executed end to end.
- **Python:** `./venv` (Python 3.12) is created by `setup.py`; its interpreter runs ComfyUI and all scripts
  (`venv/Scripts/python.exe` on Windows, `venv/bin/python` elsewhere). torch and torchvision are pinned to the ROCm
  wheels `2.15.0+rocm10.2.0` / `0.29.2+rocm10.2.0` from `https://stable.repo.amd.com/rocm/whl-next/`. Never
  upgrade/downgrade torch.
- **ComfyUI:** `./comfyui` is cloned by `setup.py` at tag `v0.49.0` and launched only through
  `scripts/serve.py start` (runs `python -u main.py --listen 127.0.0.1 --port 8188 --cache-none` with
  `PYTHONUNBUFFERED=1` and `TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL=1`).
- **Blender:** Blender 5.2 LTS installed on the machine (Cycles HIP sees the RX 7800 XT). `setup.py` auto-detects it
  and records `blender_path` in `config.local.json`; override there or with `THREEDFLOW_BLENDER_PATH` if needed.
  Workflows carry the portable default `"blender"`; `scripts/run_pipeline.py` substitutes the configured path.
- **Config:** `config.example.json` holds defaults; `config.local.json` (git-ignored, written by `setup.py`) holds
  machine-local paths/choices; environment overrides are `THREEDFLOW_COMFYUI_DIR`, `THREEDFLOW_VENV_DIR`,
  `THREEDFLOW_MODELS_DIR`, `THREEDFLOW_BLENDER_PATH`, `THREEDFLOW_PORT`.

## Guardrails

- Use the installed stack. Users run `python setup.py` once (steps: `venv`, `comfyui`, `nodes`, `models`, `lato2`,
  `config`); it downloads everything sequentially, one file at a time, into this folder. Do not download in parallel.
- **Never set `PYTORCH_HIP_ALLOC_CONF` / `PYTORCH_CUDA_ALLOC_CONF` to `expandable_segments:True`** on this
  ROCm/Windows torch: it balloons host RAM (~23 GB) and hangs. Launchers and the LATO.2 runtime avoid it.
- If a stage's tool is missing or GPU-incompatible, stop and report what is missing, its size and where it comes
  from — or use the documented AMD variant below and record it as a deviation.
- Concept stage: generate 3 distinct designs, then normally **stop for the user's pick** (the one-command runner
  generates the default "Cinder Warden" concept; change the prompt/seed in `workflows/CharacterPipeline/api/01_concept.json`
  or the UI workflow for other designs).

## The stack that was actually used (AMD-proven)

| Stage | Tool / node stack | Key notes (AMD) |
|---|---|---|
| 1 Concept | ComfyUI core Qwen Image 2.1: `TextEncodeQwenImage21` + `QwenImage21Cache` + `UNETLoader(qwen_image_2.1_int8_convrot)` + `CLIPLoader(qwen3vl_8b_int8_convrot)` + `qwen_image_2.1_vae_bf16`. 1408×1408, 25 steps, cfg 1.0, euler/simple, seed 101 (variants 202/303 with other prompts). Quick check: only 101 exists as a graph; prompt enhancer model off. | int8_convrot runs natively on ROCm via comfy_kitchen. ~280–400 s/image. |
| 2 Turnaround | (a) A-pose front: Qwen 2.1 **Edit** — same model, `TextEncodeQwenImage21` with `images.image_1`, resolution 1408, 25 steps, cfg 1.0, seed 7001 (~10 min). (b) Views: `qwen_image_edit_2511_int8_convrot` + `qwen-image-edit-2511-multiple-angles-lora` (0.9) + `Qwen-Image-Edit-2511-Lightning-4steps` (1.0), `ModelSamplingAuraFlow(3.1)`, `CFGNorm`, `FluxKontextImageScale`, `qwen_2.5_vl_7b_fp8_scaled`, `qwen_image_vae`; 4 steps, cfg 1.0, 1024², prompts `<sks> back view / right side view / front-left quarter view / left side view + eye-level shot medium shot` (seeds 7102/7101/7103/7104, ~115 s each). | two `TextEncodeQwenImageEditPlus` (pos prompt / neg "") each through `FluxKontextMultiReferenceLatentMethod("index_timestep_zero")`; latent `VAEEncode(FluxKontextImageScale image)`. |
| 3 Image to 3D | **VecShape** (`VecShapeModelLoader` auto/auto/fp16_accum + `VecShapeSampler` 50 steps, guidance 5.0, 4096 latents, mask from BiRefNet `RemoveBackground` + `VecShapeDecode` 512) → **Direct3D-V3** `Direct3DV3RefineMultiview` (1536, 8 steps, guidance 4.0, `sharp_edges=True` dual contouring, `multiview_speed="quality"`, `max_tokens=150000`, `fit_large_meshes=True`, views front + back + right). | VecShape ~133 s → 1.49M faces. Direct3D multiview ~32 min → 13.5M faces, 243 MB GLB. Run in background; the unbuffered server streams worker logs into `logs/comfy_server.log`. |
| 4 Cleanup | `MeshReconstructWithQuad` (res 512, band 1.0, remove_floaters) → `WTiVoNativeMeshToMesh` (512/512, proxy 1,000,000, threads 8, keep_all) → `LODTailorTheMeshTrimmer` (Blender, target 300,000 tris, 3 passes, voxel rebuild) → `scripts/cleanup_islands.py` (0.5% floater rule + manifold check). | Whole chain ~58 s. Mesh-Quad runs through the `cumesh/` pure-torch shim in our AMD fork. End state: 299,992 faces, 0 open edges, 0 non-manifold, watertight, Euler 2. |
| 5 Retopo | **Two equal selectable variants:** (a) **LATO.2** via `LATO2Remesh` from https://github.com/ZGltYQ/ComfyUI-LATO2 (runs on the ROCm venv; pure-PyTorch stand-ins for o_voxel/torch_scatter/spconv/renderer), workflow `05a_retopo_lato2.json`; (b) **QuadriFlow** via `scripts/blender_quadriflow.py --faces 4400` (~5.5 s → 4,080 quads = 8,160 tris, closed) — the script variant that produced the original deliverable. Runner: `--retopo both|quadriflow|lato2`, `--lowpoly <variant>` chooses which one feeds UV/texture/rig. | LATO.2 is geometry only (no UVs) and is not guaranteed watertight; check the result with `scripts/blender_preview.py`. Our earlier AMD port of the CUDA LATO.2 repo was retired in favour of the ZGltYQ node. |
| 6 UVs | `scripts/blender_uv_chart.py`: 14-direction face buckets → edge-connected charts → merge small charts into heaviest adjacent chart → seams → ANGLE_BASED unwrap → **repair** (any face with inverted or zero UV signed area is planar-projected on its dominant normal axis into a positively oriented island; connected bad faces share one island; post-pack validation pass; metrics `uv_inverted_faces`, `uv_degenerate_faces`, `uv_repaired_faces`) → pack. Low-poly: `--dirs 14 --min-faces 20` (93 islands, 55.9% coverage, 0 inverted). High-poly 300k: `--min-faces 400 --no-render` (189 islands, 43.4%, ~28 s). | Never Smart UV Project. Targets: <100 islands (low-poly), >50% coverage (low-poly), 0 inverted/outside faces; checker render is produced by the script. The exporter clears the imported placeholder material before saving the GLBs (no `materials`): glTF then defaults `metallicFactor`/`roughnessFactor` to 1.0, whereas Blender's placeholder material exports `{"metallicFactor": 0}`, which ComfyUI keeps as an override that forces `metallicFactor: 0.0` on later `ApplyTextureToMesh`/`SaveGLB` outputs and makes BakeForger bake an all-zero metallic map. Do not re-add a metallic-0 material to UV GLBs. |
| 7 Texture | Core ComfyUI 0.49 **UltraTex** nodes in `workflows/CharacterPipeline/api/07_texture.json`: `Load3DAdvanced` → `Get3DComponents` → `CreateCameraOrbit` (count 4, poles `"top and bottom"` → 6 views) → `RenderMesh` world normal 1024 → `UltraTexConditioning` node 20 for the **albedo** pass (**extra_views = "on"**, reference = 512² padded front image + BiRefNet mask, plus `extra_views.right`, `extra_views.back`, `extra_views.left` = the right/back/left turnaround views each loaded with `LoadImage` at native 1024×1024, no resize) and a second `UltraTexConditioning` node 22 for the **MR** pass (**extra_views = "off"**, same normals/masks/reference) → `EmptyFlux2LatentImage(batch_size=6)` → albedo KSampler (4 steps, seed 1) with `flux-2-klein-base-9b_int8_convrot` + distill lora 0.5 + albedo lora; MR KSampler (8 steps, seed 4) + MR lora → `BakeTextureFromViews` 4096 → `SplitImageChannels` (green=roughness, blue=metallic) → `ApplyTextureToMesh` → `SaveGLB`. `BlockSparseAttention` selection `"sla"`, `selection.keep_percent` 20. | Input is the UV-unwrapped 300k high-poly + front A-pose reference + the three extra views (right/back/left); all three extra views are required on node 20. Keep extra views at native 1024: resizing them to 512 in a probe run produced flat grey dropouts on the back view tile. Keep node 22 at `extra_views: "off"`: the extra pictures are colour references and pollute the MR pass when shared (metallic jumped to crimson 0.57 / skin 0.45 / armour 0.73); with the clean MR conditioning metallic is armour ~0.43, crimson ~0.03, glow ~0.13, skin ~0.30 and roughness ~0.55/0.70/0.75. ~162 s on ROCm with extra_views off; ~250–290 s with the three views. **Optional high-fidelity variant** `07b_texture_ultratex_modular` (AMD fork `DohmBoy64Bit/UltraTex-ComfyUI-nodes`, installed with `python setup.py --only ultratex_modular`): 10 albedo views @2048 (6 canonical + 4 guided 45°) + Real-ESRGAN enhancer + MR 6 views @1536 + 8192 Quality bake → textured high-poly GLB; 13 min 45 s on RX 7800 XT → 76.6 MB GLB. Attention backend: `UTX_ATTENTION_BACKEND=auto|sparse|dense|sage` (Triton SLA when it probes OK, else SageAttention via `sageattention-rocm`, else dense SDPA). Uses native int8 models + released UltraTex PEFT adapters/decoder, no GGUF. |
| 8 Bake | `08a_bake.json`: `LODTailorBakeForger` (patched input types `FILE_3D_GLB → FILE_3D`) high = textured 300k GLB, low = UV'd low-poly GLB: normal 4096, base colour 4096, roughness 2048, metallic 2048, emission/AO **off**, `fallback_bake_mode="ALWAYS"`, `tight_cage_extrusion_factor=0.006`, `tight_max_ray_distance_factor=0.06`, `far_cage_extrusion_factor=0.04`, `far_max_ray_distance_factor=0.16`, margin 16 (default tight reach gave white miss patches). Then **Cycles AO** `scripts/blender_bake_ao.py --res 2048 --samples 64 --distance 0.25 --cage 0.03`. Then `scripts/pbr_postpass.py` (config `pbr_postpass`, enabled by default): colour-driven deterministic clean-up of residual metallic/gloss on dielectric regions (crimson cloth, ember glow, warm skin; neutral armour untouched) → `08_bake/bake_roughness_fixed.png` / `bake_metallic_fixed.png` + `pbr_postpass_report.json`, staged as `cp_roughness.png`/`cp_metallic.png`. Then `08b_assemble.json`: `ApplyTextureToMesh(base_color, normal_map, roughness, metallic, occlusion=AO)` → `08_bake/character_final_textured_lowpoly.glb`; then `pbr_postpass.py --glb` regression guard (material `metallicFactor`/`roughnessFactor` must be 1.0 with a non-empty ORM blue metallic channel; non-zero exit otherwise) → `08_bake/pbr_glb_report.json`. | BakeForger writes `baked_low.glb` + PNGs itself to `comfyui/output/LODTailorBakeForger/latest/`; its `baked_glb` output is not a ComfyUI MESH (do not feed `SaveGLB`). Baked metallic is real (fg mean ~0.37) because the UV GLBs carry no placeholder material and the MR pass has a clean conditioning; the post-pass only clamps dielectric contamination (crimson → 0, skin → ~0.04, glow → 0). Roughness maps are already linear and match the MR texture (fg mean ~0.548); no sRGB fix is involved. Always eyeball every map + a render before accepting. |
| 9 Rig | `09_rig.json`: `SkinTokensModelLoader(skintokens_int8_convrot)` → `SkinTokensGenerator` (`bone_names="mixamo"`, `skeleton_style="articulation"`, seed 0, beams 10) on the textured low-poly GLB. | ~8 s, 25 joints (no finger bones), 25 vertex groups, materials/textures preserved. |
| 10 Animation *(article stage 9)* | `scripts/blender_animate.py <rigged.glb> <out_prefix>`: 24 fps, armature-axis rotations, analytic 2-bone leg IK in the sagittal (Y,Z) plane; **no pelvis yaw** (hip rotation about X only so IK stays exact). 10 clips: Idle 96, Walk 24, Run 16, Jump 36, LightAttack 20, Combo 36, HeavyAttack 44, Roar 54, HitReact 16, Death 48. Exports one GLB with 10 actions (`export_animation_mode='ACTIONS'`). Proof frames: `scripts/blender_anim_proof.py`; sheets: `scripts/contact_sheets.py`. | Walk & Run foot slide must be **< 1 cm/s** (achieved 0.0/0.0). Ground speed in `_clips.json` (Walk 0.383, Run 1.25 units/s; character ≈0.95 units tall). Arms: `make_pose` lowers T-pose arms to the sides with `arm_rot` (RY lower, then RX swing; old RX-first rolled the outstretched arm → visual T-pose); elbows `fore_rot` bend about Z. Blender 5.x: iterate `action.layers[*].strips[*].channelbags[*].fcurves`; set the action slot when re-assigning; QuadriFlow props `use_preserve_sharp`, `use_preserve_boundary`. |
| — *(article stage 10 Game)* | **Out of scope.** | |

## Workflows and modules

- `workflows/CharacterPipeline/` — this pipeline: `api/` (API-format JSON, runnable with `scripts/comfy_run.py` or
  `scripts/run_pipeline.py`), `ui/` (professionally laid-out UI workflows, runnable directly in ComfyUI, also copied
  to `comfyui/user/default/workflows/CharacterPipeline/` by `scripts/layout_ui.py`), `layout/` (group/title specs
  used by the layout tool), `manifest.json` (stages, inputs/outputs, runner steps).
- One graph per stage as separate workflows: `01_concept`, `02a_front_apose` (Qwen 2.1 A-pose edit) and
  `02b_turnaround_views` (4 Qwen-Image-Edit-2511 views; kept as two graphs so the 19.5 GB 2511 stack never shares
  VRAM/RAM with the 2.1 edit model), `03_image_to_3d`, `04_cleanup`, `05a_retopo_lato2` (+ `05b` QuadriFlow script),
  `06_uv` (script), `07_texture` (extra views ON) + optional `07b_texture_ultratex_modular` (high-fidelity 8K variant,
  needs `python setup.py --only ultratex_modular`; selected in the runner with `--texture modular` or
  `pipeline.texture_backend="modular"`, default `core`; the runner swaps it into the same `step_texture` and feeds its
  GLB to the Stage 8 bake as `07_texture/character_highpoly_textured.glb`), `08a_bake` + `08c_assemble` (+ `08b` Cycles AO script), `09_rig`,
  `10_animation` (script). End-to-end graphs:
  `e2e_01_concept_to_04_cleanup` (includes a **1B image-input selector**: nodes 74/75/76 — `PrimitiveBoolean` OFF =
  text concept from lane 1, ON = uploaded image `cp_source_image.png`) and `e2e_08_bake_to_09_rig`
  (BakeForger → ApplyTextureToMesh (+AO) → SkinTokens → SaveGLB).
- Other pipelines are sibling folders under `workflows/` (e.g. props or image-generation-only) — see `docs/MODULES.md`
  and the ready-to-copy `workflows/ModuleTemplate/`. Generators: `scripts/build_workflows.py`,
  `scripts/build_layouts.py`; layout tool: `scripts/layout_ui.py`.
- `scripts/run_pipeline.py` (or `scripts/run_pipeline.ps1` / `scripts/run_pipeline.sh`) is the one-command runner:
  starts the server, runs every step (stage API graphs + Blender scripts) and writes `logs/pipeline_run.json`.
- API input filenames are ComfyUI-relative (`cp_*` in `comfyui/input/`); workflows contain a portable
  `"blender_path": "blender"` placeholder that the runner replaces with the configured Blender path.
- **Negative prompts (optional, off by default):** every workflow keeps the proven `negative_prompt: ""`, `cfg: 1.0`.
  A negative only acts when `cfg > 1.0` (the unconditional branch is scaled by `1 - cfg`). The runner's
  `--negative TEXT` / `--cfg N` patch `01_concept` and `02a_front_apose` in memory (node 5 `TextEncodeQwenImage21`
  `negative_prompt`, node 7 KSampler `cfg`; cfg auto-raises 1.0 → 3.0 if `--cfg` is omitted). `--views-negative` /
  `--views-cfg` patch `02b_turnaround_views` (negative nodes 32/42/52/62 `prompt`, KSamplers 34/44/54/64 `cfg`; auto 2.0)
  and are **experimental** because the Lightning 4-step LoRA is distilled for cfg 1.0. `07_texture` (UltraTex) is an
  empty-prompt model with no negative path — do not patch it. Values can also live in `config.local.json` →
  `generation`; the runner logs active overrides (`generation`, `_generation_overrides` in `logs/pipeline_run.json`).
  Never edit the checked-in proven graphs for a one-off negative — use the runner flags or a separate variant graph.

## Rules for every stage

1. One folder per stage (`01_concept`, `02_turnaround`, `03_image_to_3d`, `04_cleanup`, `05_retopo`, `06_uv`,
   `07_texture`, `08_bake`, `09_rig`, `10_animation`, `final`); never overwrite an earlier result. API workflows live
   under `workflows/<Pipeline>/api/`, scripts in `scripts/`, logs in `logs/`.
2. **One heavy GPU job at a time.** Check free VRAM/RAM first. Do not run heavy sampling while a multi-GB model
   download is writing to the same drive (RAM/disk thrash → 68 s/it instead of 10 s/it); the server must be launched
   with `--cache-none`.
3. Submit ComfyUI graphs only through `scripts/comfy_run.py <workflow.json> [--validate] [--timeout N]` (returns
   outputs/status; `--object-info` dumps schemas; `--blender-path` substitutes the configured Blender). Keep terminal
   output filtered/short.
4. Inspect every result yourself: render previews with `scripts/blender_preview.py` (geometry proof = forced mid-grey
   clay, AgX, lights at 0.25×; `--keep-materials` for texture proofs; `--wire` for topology). **Look at the image** and
   check `IMGSTATS` (clipped-pixel fraction); a job that finished without an error is not a checked result.
5. Measure, don't guess: tri counts, boundary/non-manifold edges, components, UV islands/coverage/inverted faces,
   foot slide cm/s, ground speed, texture/atlas sizes, timings. Write metrics JSON next to each asset.
6. Max 3 retries per stage, one change per retry, recorded in the run log; after the third, stop and report.
7. Small choices: decide and log one line. Stop only for the concept pick, installs/downloads not already approved,
   or anything deleting files.
8. Maintain a run log (per-stage start/end, tools/settings, GPU jobs, retries, decisions, checked vs unchecked) and a
   proof ledger (evidence). Report honestly: still-image checks, skipped steps and deviations must be flagged.
9. API-format workflow quirks in ComfyUI 0.49 (all hit in this project):
   - **DynamicCombo V3** inputs are a plain option string plus dotted sub-inputs, e.g. `"selection": "sla",
     "selection.keep_percent": 20.0`, `"poles": "top and bottom"`, `"extra_views": "on"` with `"extra_views.right":
     [id, 0]`, `"format": "png", "format.bit_depth": "8-bit", "format.input_color_space": "sRGB",
     "format.channels": "auto"`. `--validate` WARNs on those sub-inputs — ignore.
   - `Load3D` needs `image`/`mask`/`normal` to be real filenames (e.g. `"example.png"`), `recording: ""`;
     `Load3DAdvanced` takes `viewport_state: {}`.
   - `EmptyFlux2LatentImage.batch_size = 6` when 6 camera views feed the KSampler pair.
   - Type mismatches: `Load3D*` outputs generic `FILE_3D`; BakeForger was patched to accept `FILE_3D`; `SaveGLB` cannot
     take BakeForger's `_BakedFile3D`.
   - `Load3D`'s file combo only lists `input/3d/`, but any path relative to `ComfyUI/input` validates and loads.
10. AMD specifics: enable optional SageAttention with `ComfyUI-VecShape/requirements-amd-sage.txt` (installed by
    `setup.py` on Windows; without it `auto` falls back to SDPA). `Direct3D-V3` runs its worker in the same venv;
    `DIRECT3D_V3_ATTENTION=sdpa` forces the fallback. LATO.2 (`ComfyUI-LATO2`) uses this venv as its ROCm runtime and
    writes `lato2_config.json`; check it with the `LATO2SetupCheck` node.

## Setup order (agent quick reference)

1. `python setup.py` (system Python 3.10+; creates venv with ROCm PyTorch, clones ComfyUI v0.49.0, installs
   requirements, clones the 8 custom-node repos, downloads all models sequentially, installs LATO.2, writes
   `config.local.json`). Useful flags: `--reuse-models DIR` (hardlink already downloaded models), `--only
   venv,comfyui,nodes,models,lato2,config`, `--gfx gfx1101`, `--no-sage`, `--skip-models`.
2. `python scripts/check.py --live` (with the server running via `scripts/serve.py start`).
   Optional high-fidelity texture pack (8K/10-view/Real-ESR): `python setup.py --only ultratex_modular`, then restart the
   server and run `workflows/CharacterPipeline/api/07b_texture_ultratex_modular.json` manually.
3. `python scripts/run_pipeline.py` (full run) — or `scripts/run_pipeline.ps1` / `scripts/run_pipeline.sh`.
4. `docs/HUMAN_GUIDE.md` has the same steps manually; `docs/PROOF.md` is the evidence ledger of the proof run in this
   repository; `examples/proof_run/` holds its small artefacts (previews, stats JSONs, clips JSON, logs).

## Custom nodes installed by setup.py

| Folder | Source | AMD change |
|---|---|---|
| `ComfyUI-VecShape` | https://github.com/DohmBoy64Bit/VecShape-ComfyUI-nodes-AMD | SageAttention-ROCm/SDPA handling, INT8 loader, ROCm workflow |
| `ComfyUI-Direct3D-V3` | https://github.com/DohmBoy64Bit/Direct3D-V3_Comfyui_Nodes_AMD | ROCm SDPA + large-output fixes, `setup_amd.py` (INT8 stages + DINOv3 encoder) |
| `ComfyUI-WTiVo-WatertightVoxel-AMD` | https://github.com/DohmBoy64Bit/ComfyUI-WTiVo-WatertightVoxel-AMD | prebuilt `build/` for ROCm 10.2 / torch 2.15.0 (no build step) |
| `ComfyUI-Mesh-Quad-Reconstruct-AMD` | https://github.com/DohmBoy64Bit/ComfyUI-Mesh-Quad-Reconstruct | pure-PyTorch `cumesh/` shim + ROCm guard/loader |
| `LODTailor-The-Mesh-Trimmer-ComfyuiNode` | https://github.com/DohmBoy64Bit/LODTailor-The-Mesh-Trimmer-ComfyuiNode | fork (link) of upstream |
| `LODTailor-Bake-Forger` | https://github.com/DohmBoy64Bit/LODTailor-Bake-Forger | `FILE_3D` sockets, wider cage/ray ROCm notes |
| `ComfyUI-SkinTokens` | https://github.com/Aero-Ex/ComfyUI-SkinTokens | upstream, unchanged |
| `ComfyUI-LATO2` | https://github.com/ZGltYQ/ComfyUI-LATO2 | upstream, unchanged (ROCm via the venv Python) |
| `UltraTex-ComfyUI-nodes` *(optional, `--only ultratex_modular`)* | https://github.com/DohmBoy64Bit/UltraTex-ComfyUI-nodes | AMD fork of Mstafa-awad/UltraTex-ComfyUI-nodes: `UTX_ATTENTION_BACKEND=auto|sparse|dense|sage` fallback chain (Triton sparse → SageAttention-ROCm → dense SDPA); native int8 + `ConditioningLoader` wiring documented; `moderngl` works on RX 7800 XT |

`ComfyUI-GGUF` is not installed (int8_convrot models run natively).

## End-to-end workflows

- `workflows/CharacterPipeline/api/e2e_01_concept_to_04_cleanup.json` — text concept (or 1B uploaded image) → A-pose
  edit → 4× 2511 views → BiRefNet masks → VecShape → Direct3D multiview → MeshQuad → WTiVo → Trimmer (stages 01–04).
- `workflows/CharacterPipeline/api/e2e_08_bake_to_09_rig.json` — BakeForger → ApplyTextureToMesh (+AO PNG) →
  SkinTokens → SaveGLB (stages 08–09).
- Stage workflows: `01_concept`, `02a_front_apose`, `02b_turnaround_views`, `03_image_to_3d`, `04_cleanup`,
  `05a_retopo_lato2`, `07_texture`, `08a_bake`, `08c_assemble`, `09_rig`
  (+ Blender scripts for 05b, 06, AO, animation).
- UI versions of all of the above are in `workflows/CharacterPipeline/ui/`; proof-run artefacts in `examples/proof_run/`.

## CharacterPipeline-Trellis2 module (optional, native core TRELLIS.2)

- Location: `workflows/CharacterPipeline-Trellis2/` (shared stages mirrored: `01_concept`, `02a_front_apose`,
  `02b_turnaround_views`, `04_cleanup`, `05a_retopo_lato2`, `07_texture`, `08a_bake`, `08b_assemble`, `09_rig`) plus four
  new stage-3 graphs built by `scripts/build_trellis2_workflows.py` (+ `scripts/build_trellis2_layouts.py`): 
  `03a_trellis2_coarse_mesh`, `03b_trellis2_full_mesh`, `03c_trellis2_coarse_builtin_paint`,
  `03d_trellis2_full_builtin_paint`. Runner: `scripts/run_pipeline_trellis2.py`; output default `trellis2/`
  (git-ignored), logs `logs/trellis2/`; docs `docs/CHARACTERPIPELINE_TRELLIS2.md`, proof `examples/proof_run_trellis2/`.
- Models (`python setup.py --only trellis2`, ~8.5 GB sequential, `Comfy-Org/TRELLIS.2`):
  `diffusion_models/trellis_2_int8_convrot.safetensors` (5.25 GB), `clip_vision/dino_v3_vit_l.safetensors` (1.21 GB),
  `vae/trellis_2_shape_vae_bf16.safetensors` (1.10 GB), `vae/trellis_2_texture_vae_bf16.safetensors` (0.95 GB).
  Core ComfyUI 0.49 nodes only (no custom TRELLIS node pack, no wheels, no pip installs). Comfy-Org names, not the
  Local3D wrapper/FP8 set; Local3D was reference only.
- Options: `--trellis-mode coarse` (512 shape latent only) | `full` (default; + `Trellis2UpsampleStage` 1024 cascade);
  `--texture ultratex` (default; 03a/03b mesh → 04 cleanup → 05 retopo → 06 UV → `07_texture` UltraTex) | `builtin`
  (03c/03d TRELLIS.2 built-in painter: texture slat → `VaeDecodeTextureTrellis` → `UnwrapMesh` pec/2048 →
  `BakeTextureFromVoxel` 2048 → `ApplyTextureToMesh`; runner copies that textured GLB to
  `07_texture/character_highpoly_textured.glb` and skips UltraTex). Outputs `final/<character>_{animated,rigged_textured,
  trellis2_mesh,trellis2_textured_highpoly}.glb` under `<output_dir>/final/`.
- Stage-3 graph: BiRefNet `RemoveBackground` → `ImageCropToMask` 1024² (pad 1.1, black) → `Trellis2Conditioning`;
  structure KSampler 12 st cfg 7.5 (CFGOverride 1.0 @0.667–1.0, RescaleCFG 0.7, ModelSamplingSD3 5); shape KSampler
  20 st cfg 7.5 (CFGOverride 1.0 @0.769–1.0, RescaleCFG 0.5); upsample KSampler 12 st cfg 7.5 euler/simple at 1024;
  texture KSampler 12 st cfg 1.0 euler/normal on raw UNET (seed 43); RemeshMesh 768/solid fill 20/band 1/smooth 20,
  DecimateMesh 700000 midpoint, MeshSmoothNormals 180°, UnwrapMesh pec/2048/pad 2/weld 0.0002, BakeTextureFromVoxel 2048.
  Measured on RX 7800 XT: 03a ~67 s, 03b ~115 s, 03c ~87 s, 03d ~190 s.
- Checked-in UI files for the four 03* graphs come from `scripts/layout_ui.py --pipeline CharacterPipeline-Trellis2`
  against a live server (system Python with Playwright); `check.py` now also runs both trellis2 builders with `--check`
  and flags partial trellis2 model packs.
- Reference repos noted during research (not copied, not runtime deps): `TwelveNights/ComfyUI-3D-rocm`,
  `Xipong/ComfyUI-Trellis2-AMD-3DMultiView`, `TwelveNights/ComfyUI-nunchaku-rocm`.

## GodotGamePipeline module (optional, LLM-agnostic, game-agnostic)

- Location: `workflows/GodotGamePipeline/` (`api/`, `ui/`, `layout/`, `templates/game_template.json` + `templates/presets/`,
  `prompts/01..10` + `_rules.md`, `mr_mak_skill/`), scripts `build_game_workflows.py`, `build_game_layouts.py`,
  `game_template.py`, `run_game_pipeline.py`, `game_blender_cleanup.py`, `game_blender_terrain.py`,
  `game_blender_lineup.py`, `game_godot_project.py`, `game_godot_mcp.py`; docs `docs/GODOTGAME_PIPELINE.md`; proof
  `examples/proof_run_godot/`.
- Adapted from PixelArtistry-Kimi-Game-Pipeline (MIT template base) for our stack; no Kimi/LLM lock-in: game definitions
  in fillable `game_template.json` (blank schema + presets cozy_forest_action, arena_wave, moonlit_exploration) + ten
  generic prompts. Godot 4.8 (`godot.edition` mono|standard, `godot.language` csharp|gdscript); Godot MCP Pro tools are
  the default Godot interface (`godot-cli` optional). Tools staged under `<repo>/tools/` by
  `python setup.py --only game` (Godot 4.8 standard + mono zip downloads, MCP Pro via `--godot-mcp-pro` / `--godot-mono-dir`);
  optional `python setup.py --only mr_mak` clones Mr. Mak Workspace into `tools/mr-mak-workspace` and installs our
  `godot-game-pipeline` skill into `.agents/skills` + `.claude/skills` + `processes/`.
- ComfyUI graphs: `01_concept_qwen_image21` (1024², 25 st, cfg 1, Qwen 2.1 int8 + QwenImage21Cache),
  `02_hero_tpose_qwen_edit2511` (Qwen-Edit-2511 int8 + Lightning 4-step, 4 st), `03_lowpoly_asset_trellis2_core`
  (TRELLIS.2 fast 12/12/8 upsample 1024 → MeshQuad 1024 → WTiVo 1024/1024 12M proxy → LODTailor high cap 50k passes 100 →
  low trimmer target_tris (reference 6000) → UnwrapMesh pec 1536 → MeshSmoothNormals 180 → normal-only BakeForger 2048
  (AUTO, cage 0.019/0.029/0.02/0.092, normal output slot **2**) → core UltraTex 6-view 2048 → ApplyTextureToMesh →
  SaveGLB), `03b_lowpoly_asset_trellis2_modular` (same geometry → UTXFileToMesh(baked_glb) → keep_existing UV →
  UTXPrepareTextureV25 → UTXGenerateTextureViewsV23 12 albedo/6 MR @1024 → UTXFastSurfaceTextureBaker 2048 Fast →
  UTXApplyMaterials → UTXCreate3DFile → UTXCacheCleaner → SaveGLB; GGUF/Pixal3D/MoGe/MemoryCleaner/WTiVoFastMergeByDistance
  removed, flux2 klein int8 + UltraTex FP32 VAE + decoder + empty prompt embedding). `LODTailor-Bake-Forger` fork commit
  `5016bd7` accepts both `FILE_3D` and `FILE_3D_GLB`.
- Runner `run_game_pipeline.py --project <dir>` steps validate/design/concepts/hero_design/hero_tpose/hero_mesh/assets/
  cleanup/terrain/lineup; logs `<project>/<pipeline.output_dir>/runner_log.json`. Godot helper:
  `game_godot_project.py --project <dir> scaffold|install-mcp|doctor|status` (scaffold writes project.godot + input map +
  C# csproj/sln/NuGet.Config; install-mcp runs MCP Pro setup.js with `--client auto` harness detection + copies
  `.claude/skills.md`; prints reload/restart note). MCP helper `game_godot_mcp.py --project <game_dir>
  list-tools|describe|call` speaks MCP stdio to `tools/godot-mcp-pro/server/build/index.js` with `GODOT_MCP_PROJECT`.
  In this eval Godot MCP Pro was added user-scoped: `claude mcp add --scope user godot-mcp-pro -- <tools/godot-mcp-pro/
  runtime/win-x64/node.exe> <tools/godot-mcp-pro/server/build/index.js>`; reload/restart client after config changes.
- Proof game: Lumenwood Grove (preset cozy_forest_action) — all 8 assets generated via ComfyUI + cleaned to GLB, hero
  Tavi + Lumenbrand weapon generated, SkinTokens-rigged, 10 clips + Block (Idle copy), stage-10 weapon fit 9/9 rigged
  checks + unrigged T-pose fit 0 contacts. C# mono Godot 4.8 and full-parity GDScript standard port both pass the
  13/13 in-game autoplaytest; MCP tools via stdio helper (`get_project_info`, `build_csharp`, `play_scene`,
  `simulate_action`, screenshot, runtime properties). Re-run `--headless --path <game> --import` after regenerating GLBs.
  Check `docs/PROOF.md` for numbers and remaining limits (Block Idle-copy stand-in / synthetic guard pose, HeavyAttack
  blade contacts, lineup script not exercised, Mr. Mak Desktop built but GUI not launched).
