# HUMAN_GUIDE — running the CharacterPipeline by hand (or with one command)

This guide lets a person run every stage of the character pipeline on an AMD GPU (ROCm) without an AI agent. There are
two ways to run it: the **one-command runner** (`scripts/run_pipeline.py`), or **manually** — running each ComfyUI
workflow (from the terminal or directly in the ComfyUI UI) and each Blender/Python script in order. Both do the same
operations and produce the same files in the same stage folders.

All paths are relative to the repository root (the folder containing `setup.py`). Commands shown for PowerShell
(`pwsh`); on Linux use `venv/bin/python` and `pwsh` is not needed.

---

## 0. Prerequisites

- Windows 11 (proven) or Linux, with an **AMD GPU** (proven on Radeon RX 7800 XT 16 GB, gfx1101; ROCm 10.2).
- **Python 3.12** (to create the venv; the proven ROCm wheels are cp312; `setup.py` also accepts 3.10+ with a warning).
- **git**, ~110 GB free disk for the full install (models ~67 GB + INT8 3D models ~9 GB + LATO.2 ~6 GB + venv ~8 GB +
  working outputs), 32 GB RAM recommended, 16 GB VRAM recommended.
- **Blender 5.2 LTS** installed (Cycles HIP uses the AMD GPU). `setup.py` auto-detects it in the standard install
  location or on `PATH`; otherwise set `blender_path` in `config.local.json` (or `THREEDFLOW_BLENDER_PATH`).
- Internet access to GitHub, Hugging Face and AMD's wheel index (`https://stable.repo.amd.com/rocm/whl-next/`).

## 1. Setup (once)

```powershell
python setup.py
```

`setup.py` runs these steps in order, everything **inside this folder** (nothing is installed outside it):

| step | what it does |
|---|---|
| `venv` | creates `venv/` (Python 3.12) and installs `torch[device-<gfx>]==2.15.0+rocm10.2.0` + `torchvision[device-<gfx>]==0.29.2+rocm10.2.0` from the AMD ROCm index. `<gfx>` is detected from the GPU name (e.g. RX 7800 XT → gfx1101); force it with `--gfx gfx1100`. |
| `comfyui` | `git clone --branch v0.49.0` into `comfyui/`; installs `comfyui/requirements.txt` with torch pinned, then pipeline extras (`trimesh`, `easydict`, `huggingface_hub`, `scipy`, `numpy<2.3`, `timm`, `kornia`, `einops`, `scikit-image`, ...). |
| `nodes` | clones the 8 custom nodes into `comfyui/custom_nodes/` (see list below), installs their `requirements.txt`, and on Windows installs `ComfyUI-VecShape/requirements-amd-sage.txt` (optional SageAttention-ROCm + triton-windows; skip with `--no-sage`). |
| `models` | downloads every model file **sequentially, one at a time** into `comfyui/models/` (list below), then runs `ComfyUI-Direct3D-V3/setup_amd.py --stages 1536` for the INT8 Direct3D stage + DINOv3 encoder. |
| `lato2` | runs `ComfyUI-LATO2/install_lato2.py --models-dir comfyui/models/lato2`: clones LATO.2 code at its pinned commit, checks the ROCm venv as the runtime (no CUDA env is built on AMD), downloads LATO.2 weights (3.4 GB), DINOv2 (1.15 GB) and the image-to-mesh helper models (1.7 GB), writes `ComfyUI-LATO2/lato2_config.json`. |
| `config` | writes `config.local.json` with `blender_path` and the default repo-relative paths. |

Useful flags: `--only venv,comfyui,nodes,models,lato2,config` (run a subset), `--reuse-models DIR` (repeatable: hardlink
files you already have under a previous `ComfyUI/models` folder, a `ComfyUI-Direct3D-V3/models` folder, or a folder
containing `repos/LATO.2-AMD/ckpt` + `dino_hub`), `--skip-models`, `--torch-index-url URL`, `--blender-path PATH`. The
log is written to `logs/setup.log`.

Files installed under `comfyui/models/`:

- `diffusion_models/`: `qwen_image_2.1_int8_convrot`, `qwen_image_edit_2511_int8_convrot`, `flux-2-klein-base-9b_int8_convrot`
- `text_encoders/`: `qwen3vl_8b_int8_convrot`, `qwen_2.5_vl_7b_fp8_scaled`
- `vae/`: `qwen_image_2.1_vae_bf16`, `qwen_image_vae`, `ultratex_flux2_vae_fp32`
- `loras/`: `qwen-image-edit-2511-multiple-angles-lora`, `Qwen-Image-Edit-2511-Lightning-4steps-V1.0-bf16`,
  `flux-2-klein-9b_distill_lora_avg_rank_345_bf16`, `ultratex_flux2_klein_9b_albedo_lora_bf16`,
  `ultratex_flux2_klein_9b_metallic_roughness_lora_bf16`
- `embeddings/flux-2-klein-9b_empty_prompt.safetensors`; `checkpoints/skintokens_int8_convrot.safetensors`;
  `background_removal/birefnet.safetensors`; `facebook/dinov2-large/`; `VecShape_int8/` (INT8 DiT + VEA, from
  `MostAadTech/VecShape_int8`); `lato2/` (LATO.2 weights + DINOv2).
- `comfyui/custom_nodes/ComfyUI-Direct3D-V3/models/Direct3D-V3/` (INT8 stage 1536 + DINOv3 encoder).

Custom nodes (cloned from GitHub): `ComfyUI-VecShape` (our AMD fork), `ComfyUI-Direct3D-V3` (our AMD fork),
`ComfyUI-WTiVo-WatertightVoxel-AMD` (our fork with prebuilt ROCm `build/`), `ComfyUI-Mesh-Quad-Reconstruct-AMD` (our
fork with pure-PyTorch `cumesh/` shim), `LODTailor-The-Mesh-Trimmer-ComfyuiNode` (our fork), `LODTailor-Bake-Forger`
(our fork with `FILE_3D` inputs), `ComfyUI-SkinTokens` (upstream), `ComfyUI-LATO2` (ZGltYQ upstream). `ComfyUI-GGUF`
is not needed and not installed.

## 2. Start the server and validate

```powershell
venv\Scripts\python.exe scripts\serve.py start        # start (logs: logs/comfy_server.log, .err.log, pid file)
venv\Scripts\python.exe scripts\serve.py status       # up/down
venv\Scripts\python.exe scripts\serve.py restart      # after installing nodes/models
venv\Scripts\python.exe scripts\check.py --live       # static checks + live /object_info validation + model check
```

`serve.py` launches `venv\Scripts\python.exe -u main.py --listen 127.0.0.1 --port 8188 --cache-none` inside `comfyui/`
with `PYTHONUNBUFFERED=1` and `TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL=1`. **Do not** set
`PYTORCH_HIP_ALLOC_CONF`/`PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True` — it hangs this ROCm/Windows torch.

Open ComfyUI at http://127.0.0.1:8188 — the laid-out UI workflows are in the workflow sidebar under
`CharacterPipeline/` (copied there by `scripts/layout_ui.py`). To regenerate them: `scripts\layout_ui.py --all`
(needs Playwright with Edge/Chromium; `.ps1` users can use the checked-in `workflows/CharacterPipeline/ui/*.json`
directly, e.g. drag the file onto the ComfyUI canvas).

## 3. One-command run

```powershell
pwsh -NoProfile -File scripts\run_pipeline.ps1
# equivalent: venv\Scripts\python.exe -I scripts\run_pipeline.py
```

It starts the server if needed, runs `concept → turnaround → image_to_3d → cleanup → retopo → uv → texture → bake →
rig → animation → finalize`, stages every `cp_*` input into `comfyui/input/`, substitutes the configured Blender path
into the workflows, writes results into the stage folders and `final/`, and records timings/metrics in
`logs/pipeline_run.json`. Flags: `--only texture,bake,rig`, `--from cleanup --to rig`, `--retopo both|quadriflow|lato2`,
`--lowpoly quadriflow|lato2`, `--texture core|modular` (see §7b; default `core`, or `pipeline.texture_backend` in
config), `--no-previews`, `--no-server`, `--keep-server`, `--port N`, `--config PATH`.

Outputs: `final/cinder_warden_animated.glb`, `final/cinder_warden_rigged_textured.glb`,
`final/cinder_warden_clips.json`, plus per-stage results and previews (`previews/final_textured_*.png`,
`previews/final_rigged_*.png`, `previews/anim_sheet1..3.png`).

## 3b. Optional negative prompts (off by default)

Every shipped graph keeps the proven defaults: `negative_prompt: ""` and KSampler `cfg: 1.0`. At cfg 1.0 the
unconditional branch is multiplied by `1 - cfg = 0`, so negative text has no effect until you raise cfg. The runner can
apply a negative and cfg to the non-distilled image stages **in memory** (the checked-in workflows are never modified):

| Stages | Nodes patched | Works? |
|---|---|---|
| `01_concept` and `02a_front_apose` (Qwen Image 2.1 / 2.1 Edit) | `TextEncodeQwenImage21` node 5 `negative_prompt`; `KSampler` node 7 `cfg` | Yes — the natural place for a negative (try `"text, watermark, blurry, deformed, extra limbs"` with `--cfg 2.0` to `4.0`) |
| `02b_turnaround_views` (Qwen-Image-Edit-2511 + Lightning 4-step LoRA) | negative `TextEncodeQwenImageEditPlus` nodes 32/42/52/62 `prompt`; `KSampler` nodes 34/44/54/64 `cfg` | **Experimental** — the Lightning LoRA is distilled for cfg 1.0; a negative with cfg 1.5–2.0 may degrade quality/speed |
| `07_texture` (UltraTex / FLUX.2 klein) | none | No negative-prompt path in this model (empty-prompt conditioning) — leave as is |

```powershell
# runner: negative prompt for concept + A-pose edit; cfg is raised 1.0 -> 3.0 automatically if --cfg is omitted
pwsh -NoProfile -File scripts\run_pipeline.ps1 --only concept,turnaround --negative "text, watermark, blurry, deformed" --cfg 3.0
# experimental negative for the 4 views (cfg auto 1.0 -> 2.0 if --views-cfg is omitted)
pwsh -NoProfile -File scripts\run_pipeline.ps1 --only turnaround --views-negative "text, watermark, blurry" --views-cfg 2.0
```
Or put the same values in `config.local.json` under `"generation"` (`negative_prompt`, `cfg`, `views_negative_prompt`,
`views_cfg`; see `config.example.json`). The runner prints the applied override and records it in
`logs/pipeline_run.json` (`generation`, `_generation_overrides`), so any run that deviates from the proven cfg 1.0 is
traceable. To run a negative by hand instead, edit the widgets directly in the UI workflow (`01_concept` / `02a_front_apose`:
`Prompt · Concept` / `Prompt · A-pose edit` node's negative prompt and the KSampler cfg) or the same inputs in the API
JSON; always inspect the resulting image against the cfg 1.0 baseline.

## 4. Manual run (stage by stage)

Run the stages in order. Before each ComfyUI workflow, copy the listed files into `comfyui/input/` with the `cp_*`
names (the runner does this for you). Submit API workflows with:

```powershell
venv\Scripts\python.exe -I scripts\comfy_run.py workflows\CharacterPipeline\api\<name>.json --timeout 7200 --blender-path "<blender exe>"
# add --validate to check node classes/inputs against the running server first
```

Or open `workflows/CharacterPipeline/ui/<name>.json` in ComfyUI (drag the file onto the canvas, or pick it from the
sidebar). Pick the `cp_*` files in the `Load Image` / `Load 3D` widgets, set the `blender_path` widget in the
trimmer/BakeForger nodes if Blender is not on `PATH`, and press **Queue**. ComfyUI writes to `comfyui/output/…`.

**One heavy GPU job at a time.** Don't sample while a multi-GB download is running.

### Stage 1 — Concept
- Workflow: `01_concept` (Qwen Image 2.1 text-to-image, 1408², 25 steps, cfg 1.0, euler/simple, seed 101, prompt in
  node 5). Output: `comfyui/output/01_concept/concept_*.png`.
- Copy to `01_concept/concept.png` and to `comfyui/input/cp_concept.png`.
- Optional (article step): make 3 distinct designs by changing prompt + seed (e.g. seeds 202/303) and pick the best.

### Stage 2 — Turnaround
Two graphs, run in order (the runner restarts ComfyUI between them so the 19.5 GB Qwen-Image-Edit-2511 stack gets
all the VRAM/RAM to itself; do not queue them back-to-back on a 16 GB card with other apps open).
- `02a_front_apose` — input `comfyui/input/cp_concept.png` (= chosen concept). Qwen 2.1 Edit A-pose (seed 7001,
  25 steps, cfg 1.0, 1408²) → `comfyui/output/02_turnaround/front_apose_*.png`. Copy to `02_turnaround/front_apose.png`
  and to `comfyui/input/cp_front_apose.png`. **Restart the server** (`scripts\serve.py restart`) before the next graph.
- `02b_turnaround_views` — input `comfyui/input/cp_front_apose.png`. Qwen-Image-Edit-2511 + Multiple-Angles LoRA 0.9
  + Lightning 4-step LoRA 1.0, AuraFlow shift 3.1, CFGNorm, 4 steps, cfg 1.0, 1024², seeds back 7102 / right_side 7101 /
  three_quarter 7103 / left_side 7104 → outputs `02_turnaround/{back,right_side,three_quarter,left_side}_*.png`.
- Copy outputs to `02_turnaround/{back,right_side,three_quarter,left_side}.png` and into `comfyui/input/` as
  `cp_back.png`, `cp_right_side.png`, `cp_three_quarter.png`, `cp_left_side.png`.
- Build the character **context sheet** (concept + A-pose front + four views, labelled, one PNG; the runner does this
  automatically at the end of its turnaround step and also copies it to `previews/context_sheet.png`):
  ```powershell
  venv\Scripts\python.exe -I scripts\make_context_sheet.py "concept=01_concept\concept.png" "front A-pose=02_turnaround\front_apose.png" back=02_turnaround\back.png "right side=02_turnaround\right_side.png" "three-quarter=02_turnaround\three_quarter.png" "left side=02_turnaround\left_side.png" 02_turnaround\context_sheet.png --cols 3 --cell 512 --title "Cinder Warden — context sheet"
  ```
  For an uploaded-image (1B) run without `01_concept/concept.png`, add `--allow-missing` to skip that tile.

### Stage 3 — Image to 3D
- Workflow: `03_image_to_3d`. Inputs: `cp_front_apose.png`, `cp_back.png`, `cp_right_side.png`.
- BiRefNet masks → `VecShapeModelLoader` (`VecShape_int8`, dinov2 `facebook/dinov2-large`) → `VecShapeSampler`
  (50 steps, guidance 5.0, 4096 latents, seed 0) → `VecShapeDecode` (512) → `SaveGLB` (`03_image_to_3d/vecshape_coarse`).
- `Direct3DV3RefineMultiview` (1536, 8 steps, guidance 4.0, `sharp_edges` = dual contouring, max_tokens 150000,
  fit_large_meshes, front + back + right) → `SaveGLB` (`03_image_to_3d/direct3d_refined`). ~32 min on RX 7800 XT.
- Copy outputs to `03_image_to_3d/vecshape_coarse.glb` and `03_image_to_3d/direct3d_refined.glb`; copy the refined GLB
  to `comfyui/input/cp_refined.glb`.
- Inspect: `blender --background --factory-startup --python scripts\blender_preview.py -- <glb> previews\stage3 --views front,three_quarter`.

### Stage 4 — Cleanup
- Workflow: `04_cleanup`. Input `cp_refined.glb` → `MeshReconstructWithQuad` (512, band 1.0) →
  `WTiVoNativeMeshToMesh` (512/512, keep_all) → `LODTailorTheMeshTrimmer` (300k tris, 3 passes, voxel rebuild;
  `blender_path` widget) → `SaveGLB` (`04_cleanup/clean_raw_300k`).
- Copy to `04_cleanup/clean_raw_300k.glb`, then remove floaters + check manifold:
  ```powershell
  venv\Scripts\python.exe -I scripts\cleanup_islands.py 04_cleanup\clean_raw_300k.glb 04_cleanup\character_clean_300k.glb 0.005
  ```
  Result: `04_cleanup/character_clean_300k.glb` (299,992 faces, watertight). Copy to `comfyui/input/cp_clean_300k.glb`.

### Stage 5 — Retopo (two equal variants, run one or both)
- **Variant A — LATO.2** (node, geometry only): workflow `05a_retopo_lato2`, input `cp_clean_300k.glb` →
  `LATO2Remesh` (vertex_count 5000, seed 42, rebuild_surface on) → `SaveGLB` (`05_retopo/lato2`). Copy output to
  `05_retopo/character_lowpoly_lato2.glb`. Check the `LATO2SetupCheck` node if it fails and run
  `venv\Scripts\python.exe comfyui\custom_nodes\ComfyUI-LATO2\install_lato2.py --models-dir comfyui\models\lato2`.
- **Variant B — QuadriFlow** (script):
  ```powershell
  blender --background --factory-startup --python scripts\blender_quadriflow.py -- 04_cleanup\character_clean_300k.glb 05_retopo\character_lowpoly --faces 4400
  ```
  → `05_retopo/character_lowpoly_quadriflow.glb` + `.blend` + `_quadriflow.json` (4,080 quads = 8,160 tris, closed).
- Preview either: `blender --background --factory-startup --python scripts\blender_preview.py -- <glb> previews\stage5 --wire`.
- The downstream stages use one chosen low-poly (`--lowpoly quadriflow` or `lato2`; config
  `pipeline.lowpoly_for_texture`). The original deliverable used QuadriFlow.

### Stage 6 — UVs (scripts)
```powershell
# low-poly (chosen variant) -> UV atlas + checker renders
blender --background --factory-startup --python scripts\blender_uv_chart.py -- 05_retopo\character_lowpoly_quadriflow.glb 06_uv\character_lowpoly_uv.glb 06_uv\character_lowpoly_uv.blend 06_uv\uv_low --dirs 14 --min-faces 20 --check-res 512 --samples 10
# high-poly 300k (for texturing)
blender --background --factory-startup --python scripts\blender_uv_chart.py -- 04_cleanup\character_clean_300k.glb 06_uv\character_highpoly_uv.glb 06_uv\character_highpoly_uv.blend 06_uv\uv_high --dirs 14 --min-faces 400 --no-render
```
Targets: low-poly <100 islands, >50% coverage, 0 inverted/zero-area faces, 0 outside 0–1; inspect `06_uv/uv_low_checker_*.png`.
After unwrap, the script repairs any face left with inverted or zero UV signed area (common with TRELLIS.2/QuadriFlow
meshes): connected bad faces are planar-projected on their dominant normal axis into positively oriented islands and
repacked; the JSON reports `uv_inverted_faces`, `uv_degenerate_faces`, `uv_repaired_faces` and `uv_faces_outside_0_1`.
Both runners (`run_pipeline.py`, `run_pipeline_trellis2.py`) gate step `uv` on those metrics and stop the run if any
inverted/degenerate/outside face remains.
The script exports the UV GLBs **without any material** on purpose (it clears the imported Blender placeholder material
before saving; glTF then defaults `metallicFactor`/`roughnessFactor` to 1.0, so texture-packed ORM channels pass through
unchanged). A Blender placeholder material writes `{"metallicFactor": 0}`, which ComfyUI keeps as a material override and
which would force `metallicFactor: 0.0` on every textured GLB and make BakeForger bake an all-zero metallic map.
Copy `06_uv/character_highpoly_uv.glb` → `comfyui/input/cp_highpoly_uv.glb`.

### Stage 7 — Texture (UltraTex, extra views ON)
- Inputs in `comfyui/input/`: `cp_highpoly_uv.glb`, `cp_front_apose.png` (reference, resized+padded to 512 + BiRefNet
  mask), **and all three extra views** `cp_right_side.png`, `cp_back.png`, `cp_left_side.png` (wired to
  `UltraTexConditioning.extra_views.right/back/left` directly at their native 1024×1024 — downscaling them to 512
  caused flat grey dropouts on the back view tile in a probe run, see `docs/PROOF.md`).
- Workflow: `07_texture` (see CLAUDE.md for the node stack: FLUX.2 klein 9B + distill/albedo/MR LoRAs, SLA 20%,
  6 orbit views, albedo 4 steps seed 1, MR 8 steps seed 4, bake 4096, ApplyTextureToMesh, SaveGLB). It has **two**
  `UltraTexConditioning` nodes: node 20 feeds the albedo KSampler with `extra_views = on` (right/back/left connected),
  node 22 feeds the MR KSampler with `extra_views = off`. The extra turnaround views are colour references for albedo
  only — sharing them with the MR pass pushes metallic onto cloth/skin (crimson ~0.57, skin ~0.45 instead of ~0.03).
- Outputs under `comfyui/output/07_texture/`: `textured_*.glb`, `albedo_*.png`, `roughness_*.png`, `metallic_*.png`,
  `views_albedo_*.png`. Copy them to `07_texture/`; name the GLB `07_texture/character_highpoly_textured.glb` and
  copy it to `comfyui/input/cp_textured.glb`. The MR texture is now semantically meaningful (armour neutral metallic
  ~0.43, crimson cloth ~0.03, ember glow ~0.13, roughness 0.54–0.75) and the GLB material is
  `metallicFactor: 1.0, roughnessFactor: 1.0` (the packed ORM blue/green values are used directly).
- Build the UltraTex **view sheet** and render the **textured high-poly model** proof images (the runner does both
  automatically at the end of its texture step):
  ```powershell
  # 6 generated albedo views in native order -> 07_texture\views_sheet.png (also copy to previews\stage7_views_sheet.png)
  venv\Scripts\python.exe -I scripts\contact_sheets.py comfyui\output\07_texture previews\stage7_views_sheet.png --glob "views_albedo_*.png" --order "" --sort natural --cols 3 --rows 2 --max 6 --cell 512 --single --title "Cinder Warden — UltraTex albedo views (extra_views ON)"
  Copy-Item previews\stage7_views_sheet.png 07_texture\views_sheet.png
  # textured 300k high-poly renders (materials kept, AgX +0.9 EV)
  blender --background --factory-startup --python scripts\blender_preview.py -- 07_texture\character_highpoly_textured.glb previews\stage7_highpoly_textured --views front,three_quarter,back --res 768 --samples 24 --keep-materials --exposure 0.9 --json previews\stage7_highpoly_textured_stats.json
  ```

### Stage 7b (optional) — High-fidelity texture pass: UltraTex Modular (8K, 10 views, Real-ESRGAN)
An optional richer texture path that complements (does not replace) the core `07_texture` stage: 6 canonical + four
guided 45° albedo views at 2048, Real-ESRGAN view enhancement (`realesr-general-x4v3`), a separate MR pass (6 views
@1536) and an 8192 px `Quality` bake, producing a textured **high-poly** GLB (and an 8192² base colour PNG) directly.

- **Install (once)**: `python setup.py --only ultratex_modular` — clones the AMD fork
  [DohmBoy64Bit/UltraTex-ComfyUI-nodes](https://github.com/DohmBoy64Bit/UltraTex-ComfyUI-nodes) into
  `comfyui/custom_nodes/UltraTex-ComfyUI-nodes`, installs its requirements (`moderngl`, `glcontext`, ...), and downloads
  the released UltraTex PEFT adapters + foreground decoder (`rekuen/Ultratex-Flux2-Klein` mirror of the publisher files,
  SHA-256 checked) and `realesr-general-x4v3.pth` into `comfyui/models/{loras,ultratex,upscale_models}`. The rest of the
  models are the normal ones already installed by `setup.py` (flux-2-klein int8, UltraTex VAE, empty-prompt embedding,
  BiRefNet). Restart ComfyUI afterwards. No ComfyUI-GGUF is needed.
- **Inputs in `comfyui/input/`**: `cp_highpoly_uv.glb` (UV-unwrapped 300k) and `cp_front_apose.png` (front reference).
- **Run** (UI: `workflows/CharacterPipeline/ui/07b_texture_ultratex_modular.json`; API tested on RX 7800 XT in
  **13 min 45 s** → 76.6 MB GLB, 91.5% surface coverage):
  ```powershell
  venv\Scripts\python.exe -I scripts\comfy_run.py workflows\CharacterPipeline\api\07b_texture_ultratex_modular.json --timeout 5400 --tag texture_modular8k
  ```
  Outputs under `comfyui/output/07_texture/modular8k/`: `textured_8k_*.glb` (8192² albedo + MR textures),
  `basecolor_8k_*.png` (8192²), `albedo_contact_*.png` (all 10 views), `mr_contact_*.png`. Copy to `07_texture/modular8k/`.
  Inspect with `blender_preview.py --keep-materials --exposure 0.9`.
- **Attention backend on AMD**: the fork probes Triton sparse attention first (works on this stack), then falls back to
  SageAttention (`sageattention-rocm`'s `sageattn`), then to ComfyUI dense SDPA — no hard failure if the sparse kernel
  cannot run. Force one with the environment variable `UTX_ATTENTION_BACKEND=auto|sparse|dense|sage` before
  `scripts\serve.py restart`.
- **Through the runner** (optional argument): add `--texture modular` to `scripts\run_pipeline.py` /
  `scripts\run_pipeline.ps1` (or set `pipeline.texture_backend` to `"modular"` in `config.local.json`; default `core`).
  `step_texture` then stages only `cp_highpoly_uv.glb` + `cp_front_apose.png`, submits `07b_texture_ultratex_modular.json`,
  copies `comfyui/output/07_texture/modular8k/*` to `07_texture/modular8k/`, writes the same downstream contract
  `07_texture/character_highpoly_textured.glb` for the Stage 8 bake, saves `previews/stage7_modular8k_views_contact.png`
  and renders `previews/stage7_modular8k_{front,three_quarter,back}.png`; `logs/pipeline_run.json` records
  `texture.backend = "modular"`. If the optional install is missing the runner stops before any heavy work and tells you
  to run `python setup.py --only ultratex_modular`. Example (texture pick-up + rest of pipeline with the 8K pass):
  ```powershell
  pwsh -NoProfile -File scripts\run_pipeline.ps1 --from texture --texture modular --restart-between-steps
  ```
- **Using the result downstream**: the modular pass outputs a textured *high-poly* GLB (8192² atlas, 300k tris). The
  runner hands it to Stage 8 as `07_texture/character_highpoly_textured.glb` (same slot the core pass uses), so
  `--from texture --texture modular` continues through BakeForger → AO → assemble → rig → animation. That bake path with
  the modular GLB has not been re-executed end-to-end (only the modular graph itself was proven, in the evaluation
  clone); the core `07_texture` pass remains the default and the proven bake input. `--texture modular` needs the same
  two stage inputs as the core pass: `06_uv/character_highpoly_uv.glb` and `02_turnaround/front_apose.png`.

### Stage 8 — Bake + AO + Assemble
- `comfyui/input/`: `cp_textured.glb` (textured 300k) and `cp_lowpoly_uv.glb` (UV'd low-poly).
- Workflow `08a_bake` → `BakeForger` maps (`comfyui/output/08_bake/basecolor_*.png`, `normal_*.png`,
  `roughness_*.png`, `metallic_*.png`) and the node's own folder `comfyui/output/LODTailorBakeForger/latest/`.
  Copy PNGs to `08_bake/bake_basecolor.png`, `bake_normal.png`, `bake_roughness.png`, `bake_metallic.png` and into
  `comfyui/input/` as `cp_basecolor.png`, `cp_normal.png`, `cp_roughness.png`, `cp_metallic.png`; copy `latest/` to
  `08_bake/bakeforger_latest/`.
- Cycles AO:
  ```powershell
  blender --background --factory-startup --python scripts\blender_bake_ao.py -- 07_texture\character_highpoly_textured.glb 06_uv\character_lowpoly_uv.glb 08_bake\cycles_ao --res 2048 --samples 64 --distance 0.25 --cage 0.03
  ```
  Copy `08_bake/cycles_ao_ao.png` → `08_bake/cycles_ao_ao.png` (done) and `comfyui/input/cp_ao.png`.
- **Deterministic PBR post-pass** (the runner runs this automatically after the AO bake, before `08b_assemble`):
  ```powershell
  venv\Scripts\python.exe -I scripts\pbr_postpass.py --basecolor 08_bake\bake_basecolor.png --roughness 08_bake\bake_roughness.png --metallic 08_bake\bake_metallic.png --ao 08_bake\cycles_ao_ao.png --out-dir 08_bake --report 08_bake\pbr_postpass_report.json
  Copy-Item 08_bake\bake_roughness_fixed.png comfyui\input\cp_roughness.png -Force
  Copy-Item 08_bake\bake_metallic_fixed.png comfyui\input\cp_metallic.png -Force
  ```
  It reads the baked base colour, roughness, metallic and AO maps and applies configurable rules (section
  `pbr_postpass` in `config.example.json` / `config.local.json`; set `enabled: false` to use the raw maps): metallic is
  scaled down and roughness clamped to a floor on colour-classified dielectric regions — crimson cloth (×0, rough ≥0.70),
  ember glow (×0, rough ≥0.70), warm skin (×0.15, rough ≥0.50) — while neutral armour pixels keep the model's own
  values. Optional `metal_noise_amplitude` (default 0) adds deterministic roughness micro-variation on metal.
  It writes `bake_roughness_fixed.png`, `bake_metallic_fixed.png` and `pbr_postpass_report.json` (before/after stats
  per region). The baked metallic map is now a real mask (armour metallic ~0.45, cloth/skin ~0 before the clean-up):
  the old all-zero/black metallic map was a material-override bug, see `docs/PROOF.md`.
- Build the **Stage 8 map sheet** (the five final maps side by side for eyeballing; the runner does this automatically
  after the AO bake + post-pass, and copies it to `previews\stage8_maps_sheet.png`):
  ```powershell
  venv\Scripts\python.exe -I scripts\make_context_sheet.py "base colour 4096=08_bake\bake_basecolor.png" "normal 4096=08_bake\bake_normal.png" "roughness 2048=final=08_bake\bake_roughness_fixed.png" "metallic 2048 (black = non-metal, final)=08_bake\bake_metallic_fixed.png" "AO 2048 (Cycles)=08_bake\cycles_ao_ao.png" 08_bake\maps_sheet.png --cols 3 --cell 512 --title "Cinder Warden — Stage 8 baked maps (high → low)"
  Copy-Item 08_bake\maps_sheet.png previews\stage8_maps_sheet.png
  ```
  On the metallic map light/white areas are metal (armour) and black is non-metal (cloth, skin, glow).
- Workflow `08b_assemble` (inputs `cp_lowpoly_uv.glb` + `cp_basecolor/normal/roughness/metallic/ao.png`) →
  `SaveGLB` (`08_bake/final_lowpoly`). Copy to `08_bake/character_final_textured_lowpoly.glb` and to
  `comfyui/input/cp_rig_input.glb`. Run the GLB material guard (the runner does this automatically):
  ```powershell
  venv\Scripts\python.exe -I scripts\pbr_postpass.py --glb 08_bake\character_final_textured_lowpoly.glb --report 08_bake\pbr_glb_report.json
  ```
  It checks the final material keeps `metallicFactor`/`roughnessFactor` 1.0 with the packed ORM texture and that the
  blue (metallic) channel is non-empty (exit code 1 otherwise). Look at the maps and a textured render before accepting.

### Stage 9 — Rig
- Workflow `09_rig`, input `cp_rig_input.glb` → `SkinTokensModelLoader(skintokens_int8_convrot)` →
  `SkinTokensGenerator` (Mixamo, articulation, seed 0, 10 beams) → `SaveGLB` (`09_rig/rigged`). Copy to
  `09_rig/character_rigged.glb`.

### Stage 10 — Animation + final deliverables
```powershell
blender --background --factory-startup --python scripts\blender_animate.py -- 09_rig\character_rigged.glb 10_animation\cinder_warden
blender --background --factory-startup --python scripts\blender_anim_proof.py -- 10_animation\cinder_warden.blend previews\anim_frames 320 8
venv\Scripts\python.exe -I scripts\contact_sheets.py previews\anim_frames previews\anim_sheet --cols 4 --max 36
```
Outputs: `10_animation/cinder_warden.glb` (10 clips), `cinder_warden_clips.json`, `cinder_warden.blend`,
`previews/anim_frames/*.png`, `previews/anim_sheet1..3.png`. Verify in the log that Walk/Run foot slide is < 1 cm/s.
Copy final deliverables to `final/` (`cinder_warden_animated.glb`, `cinder_warden_rigged_textured.glb`,
`cinder_warden_clips.json`); the runner does this in its `finalize` step.

### End-to-end graphs
- `e2e_01_concept_to_04_cleanup`: one graph for stages 1–4. `comfyui/input/cp_source_image.png` is the 1B input; the
  `PrimitiveBoolean` switch (node 75, OFF by default) selects text concept (lane 1) vs uploaded image (lane 1B).
  It writes everything under `comfyui/output/e2e/` (`01_concept_source`, `02_front_apose`, `02_back`, `02_right_side`,
  `02_three_quarter`, `02_left_side`, `03_vecshape_coarse`, `04_clean_300k`). ~55–70 min on RX 7800 XT.
- `e2e_08_bake_to_09_rig`: stages 8–9 in one graph (inputs `cp_textured.glb`, `cp_lowpoly_uv.glb`, `cp_ao.png`;
  the AO PNG must be produced first with `blender_bake_ao.py`). Output `comfyui/output/e2e/final_rigged_*.glb` (~45 s).

## 5. Preview and measure

```powershell
# geometry proof (mid-grey clay, AgX, lights 0.25x): prints IMGSTATS (clipping check) and writes JSON stats
blender --background --factory-startup --python scripts\blender_preview.py -- <mesh.glb> previews\name --views front,three_quarter,back --wire --json previews\name_stats.json
# textured proof
blender --background --factory-startup --python scripts\blender_preview.py -- <mesh.glb> previews\name --keep-materials --exposure 0.9
```
A job that finished without an error is not a checked result: open the PNGs and check `IMGSTATS` (fraction of clipped
pixels), tri/vert counts, boundary/non-manifold edges (printed by the Blender scripts as `STATS`/`QFSTATS`), UV
metrics JSON, clip JSON and foot slide.

## 5b. CharacterPipeline-Trellis2 module (TRELLIS.2 image-to-3D)

A second module next to CharacterPipeline: same stages 1–2 and 4–10, but stage 3 is TRELLIS.2 through ComfyUI 0.49
**core** nodes + `Comfy-Org/TRELLIS.2` int8 weights. Full reference: `docs/CHARACTERPIPELINE_TRELLIS2.md`.

```powershell
# one-time: 4 TRELLIS.2 model files (~8.5 GB, sequential) into comfyui/models
python setup.py --only trellis2

# one command (defaults: full shape 512->1024 cascade, UltraTex texturing, output folder trellis2/)
venv\Scripts\python.exe -I scripts\run_pipeline_trellis2.py
venv\Scripts\python.exe -I scripts\run_pipeline_trellis2.py --trellis-mode coarse --texture builtin
venv\Scripts\python.exe -I scripts\run_pipeline_trellis2.py --trellis-mode full --texture ultratex
venv\Scripts\python.exe -I scripts\run_pipeline_trellis2.py --trellis-mode coarse --texture ultratex
venv\Scripts\python.exe -I scripts\run_pipeline_trellis2.py --trellis-mode full --texture builtin
venv\Scripts\python.exe -I scripts\run_pipeline_trellis2.py --output-dir trellis2_myrun --only trellis2,cleanup,retopo,uv,texture,bake,rig,animation,finalize
```

- `--trellis-mode coarse` = 512 shape stage only; `full` = 512 + `Trellis2UpsampleStage` cascade to 1024.
- `--texture builtin` = TRELLIS.2 built-in painter at stage 03 (texture slat → voxel colours → `UnwrapMesh` 2048 →
  `BakeTextureFromVoxel` 2048 → textured GLB); the UltraTex `07_texture` graph is skipped. `ultratex` = stage 03
  saves the mesh only and `07_texture` textures the UV high-poly as usual.
- Defaults can live in `config.local.json` under `trellis2` (`mode`, `texture`, `ultratex_variant`, `output_dir`,
  `character`, `steps`). All outputs go under `<output_dir>/` (stage folders identical to the main pipeline); logs and
  the run record go to `logs/trellis2/`.
- Manual ComfyUI run: stage `comfyui/input/cp_trellis2_input.png` (front A-pose image), open
  `workflows/CharacterPipeline-Trellis2/ui/03{a,b,c,d}_*.json` (or submit the API JSON with `scripts/comfy_run.py`),
  outputs appear in `comfyui/output/trellis2/03_trellis2/` (`mesh_*.glb`, and `textured_*.glb` for 03c/03d).
  Then continue with Stage 4 (`cp_refined.glb` = mesh) and Stage 8 (`cp_textured.glb` = textured GLB for builtin).

## 5c. GodotGamePipeline module (LLM-agnostic local game creation)

A third module adapted from PixelArtistry's Kimi Game Pipeline; full reference:
`docs/GODOTGAME_PIPELINE.md`. Setup tools once, then start a project:

```powershell
python setup.py --only trellis2                 # TRELLIS.2 models (if not done yet)
python setup.py --only ultratex_modular         # optional: UltraTex Modular for 03b
python setup.py --only game                     # Godot 4.8 standard + mono + Godot MCP Pro into ./tools
python setup.py --only mr_mak                   # optional: Mr. Mak Workspace harness + our skill

# in your project folder
Copy-Item workflows\GodotGamePipeline\templates\presets\cozy_forest_action.json game_template.json
Copy-Item -Recurse workflows\GodotGamePipeline\prompts prompts
python scripts\game_template.py validate game_template.json
python scripts\game_template.py render-design game_template.json game-design.md
python scripts\game_godot_project.py --project . scaffold
python scripts\game_godot_project.py --project . install-mcp      # project-scoped; then reload/restart your AI client
python scripts\run_game_pipeline.py --project . --only validate,design,concepts,assets,cleanup,terrain,lineup
```

Game-agnostic templates: blank `playbooks`: `workflows/GodotGamePipeline/templates/game_template.json` + presets
`cozy_forest_action.json`, `arena_wave.json`, `moonlit_exploration.json`; `game_template.py` validates and renders the
design. LLM-agnostic prompts: `prompts/README.md`, `_rules.md`, `01_game_design.md` … `10_weapon_attach_fix.md`
(main default: Godot MCP Pro tools; `godot-cli` optional fallback). Godot 4.8 edition/language (`mono`+`csharp` or
`standard`/`mono`+`gdscript`) comes from the template `godot` block. ComfyUI workflows: `01_concept_qwen_image21`,
`02_hero_tpose_qwen_edit2511`, `03_lowpoly_asset_trellis2_core`, optional `03b_lowpoly_asset_trellis2_modular`.

## 6. Troubleshooting

| Symptom | Fix |
|---|---|
| `venv python missing` / `ComfyUI missing` | run `python setup.py` (see step 1) |
| Server exits at start | read `logs/comfy_server.err.log`; check `venv\Scripts\python.exe -c "import torch;print(torch.__version__, torch.cuda.is_available(), torch.cuda.get_device_name(0))"` |
| GPU not visible in torch | wrong `--gfx` extra during setup; delete `venv/` and re-run `python setup.py --only venv,comfyui,...` with `--gfx <your arch>` (e.g. gfx1100, gfx1101, gfx1201) |
| `PROMPT REJECTED` / missing node class | run `scripts\check.py --live`; a node failed to import — see `logs/comfy_server.log`; restart server after installing nodes |
| `TRELLIS.2 stage needs the optional trellis2 model pack` | run `python setup.py --only trellis2` (downloads the four `Comfy-Org/TRELLIS.2` files sequentially, ~8.5 GB), restart the server if it was already running |
| Godot MCP tools missing after `install-mcp` | reload or restart the AI client so it reads the new MCP config (`scripts/game_godot_project.py --project . status` shows `.mcp.json`/addon presence; `doctor` diagnoses); the Godot editor must be open on the project with the plugin enabled |
| `godot-mcp-pro` server not found | provide your purchased package: `python setup.py --only game --godot-mcp-pro <folder>` (not redistributed) |
| C# build fails (`NETSDK1045`) | install .NET SDK 10+ (Godot 4.8 mono targets `net10.0`); or pick `godot.language: "gdscript"` with `godot.edition: "standard"` |
| `ultratex_modular` workflow missing UTX nodes | run `python setup.py --only ultratex_modular` and restart ComfyUI; or use `texture_backend: "core"` |
| `LATO.2 is not set up` | run `venv\Scripts\python.exe comfyui\custom_nodes\ComfyUI-LATO2\install_lato2.py --models-dir comfyui\models\lato2 --python venv\Scripts\python.exe`, restart server, run `LATO2SetupCheck` |
| Blender path error in Trimmer/BakeForger | set `blender_path` in `config.local.json` (or pass `--blender-path` to `comfy_run.py`; the runner substitutes the config value automatically) |
| Out of VRAM / extremely slow iteration | another heavy job is running, or a model download was active while sampling; run one heavy job at a time and always launch the server through `serve.py` (`--cache-none`). On a 16 GB card with a busy desktop, restart the server between heavy graphs (`scripts\serve.py restart` or `run_pipeline.py --restart-between-steps`): a 300 s/it A-pose edit is usually the 19.5 GB 2511 stack competing for VRAM/RAM |
| Host RAM balloons / hangs | `PYTORCH_HIP_ALLOC_CONF` or `PYTORCH_CUDA_ALLOC_CONF` has `expandable_segments:True` — remove it from your environment |
| White patches in baked maps | keep the wider cage/ray factors and `fallback_bake_mode="ALWAYS"` already set in `08a_bake` |
| Plastic/wet look, all-black metallic map, `metallicFactor: 0.0` in the GLB | fixed: UV GLBs must have **no material** (`blender_uv_chart.py` clears it; a placeholder material exports `metallicFactor: 0` which zeroes the ORM metallic channel), the MR pass must use its own `UltraTexConditioning` with `extra_views = off` (node 22), and the runner runs `pbr_postpass.py` after AO + the `--glb` guard after assembly. If you reuse old UV/textured GLBs, re-export them or check with `pbr_postpass.py --glb` |

## 7. Resetting

- Re-run a stage: `python scripts\run_pipeline.py --only <step>` (results are overwritten inside that stage folder).
- Clean runtime: stop the server (`scripts\serve.py stop`) and delete `venv/`, `comfyui/`, `downloads/`, `logs/`,
  `previews/`, `final/`, `config.local.json` and the contents of `01_concept/` … `10_animation/` (keep `.gitkeep`);
  for the TRELLIS.2 module also delete `trellis2/` (and any `--output-dir` folder you created).
- Separate module pipelines (props, image-only, ...) live in sibling folders under `workflows/` — see
  `docs/MODULES.md`. The TRELLIS.2 character variant is `workflows/CharacterPipeline-Trellis2/` (see §5b).
