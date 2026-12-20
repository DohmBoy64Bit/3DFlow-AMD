# PROOF — 3DFlow-AMD CharacterPipeline proof run

Workflow reproduced from the PixelArtistry local character pipeline (https://pixel-artistry.com/blog/local-character-pipeline/,
stages 1–9; article stage 10 "Game" out of scope). This ledger records the run that proved **this repository as shipped**:
a fresh `venv`, a fresh ComfyUI `v0.49.0` clone, fresh clones of the 8 custom-node repositories and fresh config, all
installed by `setup.py` inside the repository folder itself, driven by `scripts/run_pipeline.py` stage by stage. Model
weights were hardlinked from the machine's earlier proof setup with `setup.py --reuse-models` (same files, no copy), so
the clean-download path of `setup.py` was configured/validated but not re-downloaded during this run (see "Honest
gaps" at the end).

Machine: Windows 11, Ryzen 5 7600, 32 GB RAM, **AMD Radeon RX 7800 XT 16 GB (gfx1101)**, ROCm 10.2 / HIP 7.17.26434,
torch 2.15.0+rocm10.2.0 / torchvision 0.29.2+rocm10.2.0, ComfyUI v0.49.0, Blender 5.2.1 LTS (Cycles HIP).
Small artefacts: [`examples/proof_run/`](../examples/proof_run/) (previews, stats JSONs, clips JSON, logs).

## Result — finished character

| Deliverable (deleted from the cleaned repo; produced by the run) | Size / facts |
|---|---|
| `final/cinder_warden_animated.glb` | 25.09 MB · 1 mesh (5,609 v / 8,160 tris) · 1 skin / 25 joints · 1 material / 3 images · **10 animations** (Idle, Walk, Run, Jump, LightAttack, Combo, HeavyAttack, Roar, HitReact, Death) |
| `final/cinder_warden_rigged_textured.glb` | 24.66 MB · same mesh, material, textures, 25-joint Mixamo skin (rest pose) |
| `final/cinder_warden_clips.json` | 10 clips; Walk/Run foot slide **0.0 / 0.0 cm/s**, ground speed 0.383 / 1.25 units·s⁻¹ |

Total stage time **6,990 s (116.5 min)**, of which 3,273 s was the 1408 px A-pose edit slowed by desktop apps holding
~6 GB VRAM (see Stage 2). On a quiet desktop that stage ran in ~575 s in the earlier proof. Per-stage timings:
[`examples/proof_run/stats/pipeline_run.json`](../examples/proof_run/stats/pipeline_run.json).

## Setup (fresh runtime in this folder)

`python setup.py --reuse-models <old ComfyUI/models> --reuse-models <old Direct3D-V3/models> --reuse-models <old repo>`
finished in ~5 min (`examples/proof_run/logs/setup.log`):

- `venv/` created with Python 3.12; `torch[device-gfx1101]==2.15.0+rocm10.2.0` and `torchvision[device-gfx1101]==0.29.2+rocm10.2.0`
  installed from `https://stable.repo.amd.com/rocm/whl-next/`; GPU visible (`torch 2.15.0+rocm10.2.0 HIP 7.17.26434 gpu True AMD Radeon RX 7800 XT`).
- ComfyUI cloned at tag `v0.49.0`; its `requirements.txt` installed with torch pinned by a constraints file; pipeline extras installed.
- Custom nodes cloned: `ComfyUI-VecShape` (fork), `ComfyUI-Direct3D-V3` (fork, sparse clone of its node subfolder),
  `ComfyUI-WTiVo-WatertightVoxel-AMD` (fork with prebuilt ROCm `build/`), `ComfyUI-Mesh-Quad-Reconstruct-AMD` (fork
  with pure-PyTorch `cumesh/` shim), `LODTailor-The-Mesh-Trimmer-ComfyuiNode` (fork), `LODTailor-Bake-Forger` (fork,
  `FILE_3D` inputs), `ComfyUI-SkinTokens` (upstream), `ComfyUI-LATO2` (ZGltYQ upstream). `ComfyUI-GGUF` not installed.
- Models hardlinked: 16 Hugging Face files (Qwen 2.1, Qwen-Edit-2511, UltraTex/FLUX.2 klein, SkinTokens, BiRefNet),
  `facebook/dinov2-large`, `VecShape_int8` (MostAadTech INT8), Direct3D-V3 weights (1536 stage + encoder, all stages present).
- LATO.2: `install_lato2.py --models-dir comfyui/models/lato2 --only repo,env,config` detected the ROCm venv as its
  runtime (`PyTorch 2.15.0+rocm10.2.0 ROCm 7.17.26434 AMD Radeon RX 7800 XT`), pinned the LATO.2 code and wrote
  `ComfyUI-LATO2/lato2_config.json` pointing at `venv/Scripts/python.exe`.
- Blender 5.2 auto-detected and written to `config.local.json`.

Validation: `scripts/check.py --live` → **static checks: OK · model check: OK · live check: done** (every node class of
the 8 custom nodes loaded by the server, every API input name in schema, no absolute paths in workflows, no node
overlaps / outside-group nodes in any UI workflow, all API workflows have UI + layout files).

UI workflows: `scripts/layout_ui.py --all` generated 12 laid-out UI workflows (11 CharacterPipeline + ModuleTemplate
example) in the live ComfyUI frontend; every one reported `overlaps=0 outside=0 titleOverflow=0 -> OK`; screenshots in
`examples/proof_run/previews/ui_previews/`.

## Stage-by-stage evidence

### Stage 1 — Concept (Qwen Image 2.1 text-to-image) — PROVEN
- `01_concept.json` (1408², 25 steps, cfg 1.0, euler/simple, seed 101, prompt enhancer off): **310.4 s** (10 s/it),
  `01_concept/concept.png` (2.34 MB). Inspected: horned iron great-helm, ember-orange chest core, layered pauldrons,
  crimson waist cloth, full body on plain grey, centred.

### Stage 2 — Turnaround (Qwen 2.1 Edit + Qwen-Image-Edit-2511) — PROVEN (split into 02a + 02b)
- Decision: the first run executed a combined A-pose+views graph (`02_turnaround`) and ran at **112 s/it** — with
  desktop apps (DWM, a Blender window, browser, Steam) holding ~6 GB of the 16 GB VRAM, the 2511 stack's loaders
  competed with the 2.1 edit model. The stage was split into the two graphs the original proof used:
  `02a_front_apose` and `02b_turnaround_views` (identical nodes, parameters, seeds), and the runner restarts ComfyUI
  between them (`--restart-between-steps` does this between every stage).
- 02a (Qwen 2.1 Edit, seed 7001, 25 steps, cfg 1.0, 1408²): **3,272.7 s** (~120 s/it — still slowed by the ~6 GB VRAM
  held by other desktop apps; on a quiet desktop the earlier proof measured 25.6 s/it ≈ 575 s). Output
  `02_turnaround/front_apose.png` (2.54 MB). Inspected: same Cinder Warden, arms 45°, open hands, legs apart, centred.
- 02b (Qwen-Image-Edit-2511 int8 + Angles LoRA 0.9 + Lightning 4-step LoRA 1.0, AuraFlow 3.1, CFGNorm, 4 steps,
  cfg 1.0, 1024², seeds 7102/7101/7103/7104): **443.6 s total** (19.5 GB model load + four 4-step samplings at ~3.6 s/it
  and VAE decodes). Outputs `back.png`, `right_side.png`, `three_quarter.png`, `left_side.png` — all four inspected:
  consistent turnaround of the same character (armour, ember core in three-quarter/side, crimson cloth, horned helm).

### Stage 3 — Image to 3D (VecShape → Direct3D-V3 multiview) — PROVEN
- `03_image_to_3d.json`: BiRefNet masks of front/back/right → VecShape (INT8 `VecShape_int8`, `facebook/dinov2-large`,
  50 steps, guidance 5.0, 4096 latents, decode 512; SageAttention active, 49 steps at ~26 it/s ≈ 4 s) → coarse
  `03_image_to_3d/vecshape_coarse.glb` 25.56 MB · **744,293 verts / 1,488,870 tris** (identical to the original proof).
- `Direct3DV3RefineMultiview` 1536, 8 steps, guidance 4.0, dual contouring, max_tokens 150k, fit_large_meshes, views
  front+back+right → `03_image_to_3d/direct3d_refined.glb` 231.55 MB · **6,702,956 verts / 13,529,800 tris** (identical
  to the original proof; mesh output via SaveGLB). Whole stage **2,269.8 s**.
- Preview renders inspected: `stage3_vecshape_three_quarter.png`, `stage3_direct3d_front.png` — clean Cinder Warden
  clay (helm, horn, pauldrons, chest-core recess, layered plates, cloth, fingers, boots); IMGSTATS 0 clipped pixels
  (max 163–184). Stats JSONs in `examples/proof_run/stats/stage3_*.json`.

### Stage 4 — Cleanup (MeshQuad → WTiVo → Trimmer → cleanup_islands.py) — PROVEN
- `04_cleanup.json` (MeshReconstructWithQuad res 512 band 1.0 → WTiVoNativeMeshToMesh 512/512 keep_all → LODTailor Trimmer
  300k 3 passes voxel rebuild, configured Blender substituted for the portable `"blender"` placeholder), then
  `cleanup_islands.py 0.005`: **69.3 s** total.
- Raw: 299,998 faces, 4 components (299,992 + 4 + 1 + 1), 6 boundary edges. After: **149,998 verts / 299,992 faces,
  1 component, 0 boundary edges, 0 non-manifold, watertight, winding consistent, Euler 2** (identical to the original proof).
  Metrics: `examples/proof_run/stats/04_cleanup_clean_300k_metrics.json`, log `logs/cleanup_islands.log`.

### Stage 5 — Retopo — BOTH variants PROVEN (equal variants)
- **Variant A · LATO.2** via the ZGltYQ/ComfyUI-LATO2 node (`05a_retopo_lato2.json`, `LATO2Remesh` on the ROCm venv,
  vertex_count 5000, seed 42, rebuild_surface on): **133.1 s** → `05_retopo/character_lowpoly_lato2.glb` 0.18 MB ·
  **5,194 verts / 10,384 faces**, 0 boundary edges, 0 non-manifold, watertight, Euler 2; 2 closed components
  (10,288 + 96 faces); winding not fully consistent (the node's docs note ~10% of edges may join opposite faces).
  Clay + wire previews inspected (`stage5_lato2_front.png`, `stage5_lato2_front_wire.png`): smooth closed low-poly with
  the Cinder Warden silhouette, chest recess, pauldrons and cloth.
- **Variant B · QuadriFlow** (`scripts/blender_quadriflow.py --faces 4400`): **8.5 s** (operator 5.6 s) →
  `05_retopo/character_lowpoly_quadriflow.glb` **4,082 verts / 4,080 quads = 8,160 tris**, 1 component, 0 boundary,
  0 non-manifold, watertight, winding consistent, Euler 2. Preview inspected (`stage5_quadriflow_three_quarter_wire.png`).
- `config.local.json` / `--lowpoly` selects which low-poly feeds UV/texture/rig; the proof used **quadriflow** (the
  variant of the original deliverable). Metrics: `examples/proof_run/stats/05_retopo_*`.

### Stage 6 — UVs (custom directional charting) — PROVEN
- `scripts/blender_uv_chart.py` low-poly (`--dirs 14 --min-faces 20 --check-res 512 --samples 10`, 6.4 s):
  **93 UV islands, 55.9% atlas coverage, 0 inverted faces, 0 faces outside 0–1**; checker renders inspected
  (`previews/…/uv_low_checker_*.png`, uniform texel density).
- High-poly 300k (`--min-faces 400 --no-render`, 29.3 s): **189 islands, 43.4% coverage, 0 inverted, 0 outside**.
  Metrics: `examples/proof_run/stats/06_uv_{low,high}_metrics.json`.

### Stage 7 — Texture (UltraTex, extra views ON) — PROVEN, with a documented model limitation
- `07_texture.json`: FLUX.2 klein base 9B int8 + distill 0.5 + albedo LoRA / MR LoRA, SLA keep 20%, 6 orbit normal
  views 1024, `EmptyFlux2LatentImage` batch 6, albedo 4 steps seed 1, MR 8 steps seed 4, `BakeTextureFromViews` 4096,
  `UltraTexConditioning` **extra_views = "on"** with `extra_views.right` (`cp_right_side.png`), `extra_views.back`
  (`cp_back.png`), `extra_views.left` (`cp_left_side.png`) all three connected (required by the workflow and check.py).
- Accepted run: **286.9 s** → `07_texture/character_highpoly_textured.glb` 48.98 MB (300k high-poly, 1 material,
  UV layer), `albedo_00001.png` 8.95 MB (4096²), `roughness_00001.png` 3.08 MB, `metallic_00001.png` 2.98 MB,
  `views_albedo_00001..6.png`. Six-view sheet: `examples/proof_run/previews/stage7_views_sheet.png`; final textured
  renders inspected (front/three-quarter clean full Cinder Warden; back shows the back plate cloth).
- **Reference resolution finding:** with the three extra references first resized+padded to 512 (`ResizeAndPadImage`),
  the back view tile came out with flat light-grey "torn" dropouts (upper back plate + cloth centre; reproduced across
  seeds 1/2, SLA 20/60, with a rendered-albedo reference, and independent of which image occupied the back slot). At
  native 1024×1024 the same inputs reproduce the baseline back view: no grey/white dropout, only the soft brown smear
  over the back plate/cloth centre that is **also present in the original proof's back view with extra_views OFF**
  (the earlier setup's `stage7_ultratex_views_albedo_00003.png` was compared side by side). The shipped
  workflow therefore wires the extra references at native 1024. The smear is a limitation of UltraTex + this mesh
  (not removed by seeds, reference source, or SLA density); on the low-poly bake it reads as worn/mottled dark iron
  and is visible in the back render.

### Stage 8 — Bake + Cycles AO + Assemble — PROVEN
- `08a_bake.json` (BakeForger, high = textured 300k, low = UV low-poly, normal/base colour 4096, roughness/metallic
  2048, emission/AO off, fallback ALWAYS, cage 0.006 / ray 0.06 / far 0.04 / 0.16, margin 16): maps
  `bake_basecolor.png` 9.75 MB, `bake_normal.png` 10.53 MB, `bake_roughness.png` 1.23 MB, `bake_metallic.png` 0.01 MB
  (in the original run the metallic map was near-black/zero — this turned out to be the `metallicFactor: 0`
  placeholder-material bug fixed afterwards; with the fix baked metallic is a real mask, foreground mean ~0.375, see
  **PBR material fix** below), plus the node's own
  `LODTailorBakeForger/latest/`.
- `scripts/blender_bake_ao.py --res 2048 --samples 64 --distance 0.25 --cage 0.03` (Cycles, HIP GPU): `cycles_ao_ao.png` 2.89 MB.
- `08b_assemble.json` (ApplyTextureToMesh base colour + normal + roughness + metallic + occlusion) →
  `08_bake/character_final_textured_lowpoly.glb` 24.54 MB. Bake stage total **64.3 s**.
- Final textured low-poly + rigged previews inspected (`final_textured_*`, `final_rigged_*`): IMGSTATS 0 clipped
  pixels (max 211–220), dark iron armour, glowing ember core, crimson cloth, skin arms, readable back plate. (The
  tracked previews/stats in `examples/proof_run/` were refreshed from the fixed evaluation run described under
  **PBR material fix** — metallic restored, final ORM blue 0.281 mean, max 0.918.)

### Stage 9 — Rig (SkinTokens) — PROVEN
- `09_rig.json` (SkinTokens int8, Mixamo, articulation, seed 0, 10 beams): **8.2 s** → `09_rig/character_rigged.glb`
  24.66 MB: 1 mesh 5,609 v / 8,160 tris, UV layer, **25 vertex groups / 25 joints** (Hips…Toe_End), 1 material,
  3 images; preview stats `examples/proof_run/stats/final_rigged_stats.json`.

### Stage 10 — Animation (Blender Python, 10 clips) — PROVEN
- `scripts/blender_animate.py` + `blender_anim_proof.py` + `contact_sheets.py`: **38.1 s**.
  Clips: Idle 96 (loop), Walk 24 (loop, 0.383 u/s, **slide mean 0.0 / max 0.0 cm/s**), Run 16 (loop, 1.25 u/s, **0.0 / 0.0**),
  Jump 36, LightAttack 20, Combo 36, HeavyAttack 44, Roar 54, HitReact 16, Death 48 (24 fps).
  `10_animation/cinder_warden.glb` 25.09 MB with **10 glTF animations**, 25-joint skin, 1 material, 3 images.
- 36 proof frames rendered; contact sheets `anim_sheet1..3.png` inspected — Idle/Walk/Run/Jump/attacks/Roar/HitReact/Death
  poses read correctly, full textures visible, 0 clipped pixels. Clips JSON: `examples/proof_run/stats/10_animation_clips.json`.

## End-to-end graphs and module template
- `e2e_01_concept_to_04_cleanup.json` (66 nodes: text concept **or 1B uploaded image** selector 74/75/76 → A-pose edit →
  4× 2511 views → masks → VecShape → Direct3D multiview → MeshQuad → WTiVo → Trimmer) and
  `e2e_08_bake_to_09_rig.json` (9 nodes) pass the static checks, the live `/object_info` check and the UI layout
  check. They were **not executed as single graphs** in this proof run: stages 1–10 were executed individually through
  the stage workflows with identical nodes/settings (e2e_08_bake_to_09_rig's nodes are a subset of stages 8–9;
  e2e_01_concept_to_04_cleanup combines both Qwen stacks in one queue, which on this 16 GB card with other apps open is
  slower than the split stage graphs).
- `ModuleTemplate` example text-to-image workflow passes the same checks (`ui/example_text_to_image.json`, screenshot in
  `ui_previews/example_text_to_image.png`); it was not executed in this run.

## Optional high-fidelity texture pass — UltraTex Modular (AMD fork) — PROVEN
An optional, higher-fidelity alternative to the core `07_texture` stage was evaluated on the same machine in a separate
evaluation clone of this repo (outside the repository folder; fresh venv/ComfyUI/nodes from `setup.py` with the main
models hardlinked from the earlier runtime; the folder was removed afterwards). It does not change the core proof above.

- **Pack**: upstream `Mstafa-awad/UltraTex-ComfyUI-nodes` @ `8b37156`, forked publicly to
  https://github.com/DohmBoy64Bit/UltraTex-ComfyUI-nodes with AMD changes committed as **`0837341`** (no upstream node
  behaviour changed when Triton sparse attention works):
  - `vendor/optim.py`: `sage_attention_override()` (dense attention through `sageattention-rocm`'s `sageattn`, returns
    None when unavailable);
  - `core/sampling.py`: `UTX_ATTENTION_BACKEND=auto|sparse|dense|sage` (aliases `sdpa`, `sageattention`), `choose_backend()`
    probes the Triton SLA kernel first, then SageAttention, then ComfyUI dense SDPA; `sample_workset` accepts `auto`;
  - `simple.py`: `UTXGenerateTextureViewsV23` requests `auto`; `extension.py`: `UTXSampleLatents` backend options
    `auto/sparse/dense/sage/dense_debug`; README AMD/ROCm section.
- **AMD environment**: RX 7800 XT 16 GB (gfx1101), ROCm 10.2 / HIP 7.17, torch 2.15.0+rocm10.2.0, ComfyUI v0.49.0,
  `triton-windows` 3.9.0.post30, `sageattention-rocm` 2.2.0.post2, `moderngl`/`glcontext` (standalone OpenGL 3.3 context
  works: "AMD Radeon RX 7800 XT | 3.3.0 Core Profile Context 26.8.1.260810").
- **Native-model wiring (no ComfyUI-GGUF, no GGUF weights)**: `UNETLoader(flux-2-klein-base-9b_int8_convrot.safetensors)`
  → `UTXApplyTextureLora` (released PEFT adapters `ultratex_flux2.safetensors` / `ultratex_flux2_mr.safetensors`,
  downloaded from the `rekuen/Ultratex-Flux2-Klein` mirror; SHA-256 `3b191517…` and `13e94f5a…` match the hashes the pack
  pins for the publisher files), `VAELoader(ultratex_flux2_vae_fp32.safetensors)` →
  `UTXApplyForegroundDecoder(ultratex_flux2_decoder.pt)`, `ConditioningLoader(flux-2-klein-9b_empty_prompt.safetensors)`
  for the 512×12288 empty-prompt conditioning (shape validated by the pack).
- **Attention backend tests** (6 albedo views @1024, cache cleared between runs):
  auto → sparse Triton SLA **56.6 s**; forced `dense` (SDPA) **60.4 s**; forced `sage` (SageAttention-ROCm) **50.5 s**;
  contact sheets of all three inspected — clean, equivalent Cinder Warden views. The first upstream (unpatched) baseline
  run took 84.9 s including model load.
- **Full high-fidelity workflow** (`07b_texture_ultratex_modular.json`, 20 nodes; `docs/HUMAN_GUIDE.md` §7b): 10 albedo
  views at 2048 (6 canonical + 4 guided 45°), `UTXIntelligentViewEnhancer` with Real-ESRGAN
  `realesr-general-x4v3.pth`, MR pass 6 views at 1536, `UTXFastSurfaceTextureBaker` 8192 / Quality.
  **Executed successfully in 826.3 s (13 min 46 s)** on the RX 7800 XT (`examples/proof_run/logs/ultratex_modular_8k_run.log`);
  bake took 92.5 s and reported 91.5 % surface coverage. Outputs: `textured_8k_00001_.glb` **76.6 MB** (8192² albedo +
  MR textures, 299,992-tri high-poly), `basecolor_8k_00001.png` 25.70 MB (8192²), albedo contact sheet with all ten
  views and MR contact sheet. Renders inspected (`examples/proof_run/previews/stage7_modular8k_{front,three_quarter,back}.png`,
  299,992 tris / 899,628 UV-split verts, 1 material, 3 images, IMGSTATS max 231–242, 0 clipped pixels): glossy iron plate,
  crisp ember core, crimson cloth, skin arms, and a **clean back plate with central boss + rivets and cloth folds — the
  soft brown back smear of the core 4096 path is absent**; ten-view contact sheet (`stage7_modular8k_views_contact.png`)
  inspected. Versus the core `07_texture` pass (287 s, 4096 bake, 48.98 MB GLB): ~3× the runtime, 4× the atlas texels,
  noticeably higher surface detail.
- **Packaging in this repo**: `python setup.py --only ultratex_modular` clones the fork, installs its pip requirements
  (moderngl/glcontext/threadpoolctl...), downloads the two PEFT adapters, foreground decoder and Real-ESRGAN weights one
  file at a time (SHA-256 checked) and writes them under `comfyui/models/{loras,ultratex,upscale_models}`; `check.py`
  verifies those files when the node folder is present; `07b_texture_ultratex_modular` has API + laid-out UI + layout
  spec and a manifest entry (optional). The optional setup step was exercised manually in the evaluation clone (same
  files/paths) but not re-run through `setup.py --only ultratex_modular` after the runtime was removed; the workflow's
  API graph is the exact graph executed in the 826 s run (only input/output prefixes changed to `cp_*` / `07_texture/`).
- **Runner wiring (added after the evaluation, statically tested only):** `scripts/run_pipeline.py --texture modular`
  (or `pipeline.texture_backend: "modular"` in config; default `core`) selects `07b_texture_ultratex_modular.json` inside
  `step_texture`: it checks the optional node/models first (clear error pointing at `setup.py --only ultratex_modular`),
  stages only `cp_highpoly_uv.glb` + `cp_front_apose.png`, copies `output/07_texture/modular8k/*` to
  `07_texture/modular8k/`, writes `07_texture/character_highpoly_textured.glb` for the Stage 8 bake (the same contract as
  the core pass), copies the albedo contact sheet to `previews/stage7_modular8k_views_contact.png`, renders
  `previews/stage7_modular8k_{front,three_quarter,back}.png` and records `texture.backend="modular"` in
  `logs/pipeline_run.json`. Because the evaluation clone was removed after the 8K run, this runner glue (and baking the
  modular GLB through Stage 8) was verified statically (`py_compile`, unit checks of backend resolution/prerequisites,
  `scripts/check.py`) and not re-executed on the GPU; the modular graph itself, including the identical outputs it copies,
  was executed as reported above. The default `core` path and the core proof are unchanged.

## PBR material fix — metallic restored (post-proof, evaluated in temp clone, then ported and verified statically)
The original run's final GLB had **no metallic** (`metallicFactor: 0.0`, ORM blue = 0) and read as glossy dielectric
("plastic/wet"). A temp evaluation clone (fresh runtime from `setup.py` + seeded earlier proof stage assets) diagnosed
and fixed it; the changes were then ported to this repo (commit after `b4d24ba`).

Diagnosis (numbers from the eval clone):
- **Roughness/encoding were already correct:** baked roughness foreground mean 0.548 / p50 0.545 vs UltraTex MR
  texture G mean 0.551; decoding the PNG as sRGB-encoded would give 0.278 — it does not. ORM G matches raw baked values
  (no sRGB shift; `SaveImageAdvanced.input_color_space` only tags the PNG). `bake_metallic.png` was **0.0 everywhere**.
- **Root cause 1 — material override:** `blender_uv_chart.py` exported the UV GLBs with Blender's placeholder material
  `{"metallicFactor": 0}`. ComfyUI's glTF reader keeps that as an override and `SaveGLB` re-applied it after adding the
  ORM texture (`metallicFactor` 1.0 → overridden back to 0.0), so the textured high-poly GLB imported into BakeForger
  with Metallic unlinked/default 0 → baked metallic zero, and the final GLB multiplied its ORM metallic channel by 0.
- **Root cause 2 — MR conditioning polluted by extra views:** feeding the `extra_views ON` conditioning to both passes
  gave metallic mean 0.679 (armour 0.728, **crimson 0.572, skin 0.448, glow 0.180**, roughness 0.716). Giving the MR
  KSampler its own `UltraTexConditioning` with `extra_views: "off"` restored the model's clean separation: metallic
  armour 0.428 / crimson 0.029 / skin 0.296 / glow 0.133, roughness 0.545 / 0.702 / 0.445 / 0.746. Extra turnaround views
  are colour references for albedo only.

Changes ported:
1. `scripts/blender_uv_chart.py` clears the imported placeholder material before saving/exporting the UV GLBs (checker
   preview material is still added after export for renders). UV GLBs have no `materials`; textured GLBs then carry
   `metallicFactor: 1.0, roughnessFactor: 1.0` and BakeForger bakes the real metallic map.
2. `scripts/build_workflows.py` / `build_layouts.py` + regenerated `07_texture` api/ui/layout: new node **22**
   `UltraTexConditioning` (`extra_views: "off"`, same normals/masks/reference) feeds MR KSampler 40; albedo KSampler 30
   keeps node 20 with all three extra views ON (native 1024). UI relaid out in live ComfyUI: `nodes=34 links=54 groups=7
   overlaps=0 outside=0 titleOverflow=0 -> OK` (`examples/proof_run/previews/ui_previews/07_texture.png`).
3. New `scripts/pbr_postpass.py` + `step_bake` hook (config `pbr_postpass`, enabled by default): deterministic
   colour-driven clean-up of residual metallic/gloss on colour-classified dielectric regions — crimson cloth metal×0 /
   rough floor 0.70, ember glow ×0 / 0.70, warm skin ×0.15 / 0.50; neutral armour untouched; optional metal roughness
   noise default 0 — writes `08_bake/bake_roughness_fixed.png`, `bake_metallic_fixed.png`, `pbr_postpass_report.json` and
   stages the fixed maps for `08b_assemble`; the map sheet shows the final maps. After assembly `pbr_postpass.py --glb`
   verifies `metallicFactor`/`roughnessFactor` 1.0 with a non-empty ORM blue metallic channel (`pbr_glb_report.json`,
   non-zero exit on failure; it fails the old proof GLB and passes the fixed one).

Verified in the eval clone (fixed scripts): UV→texture→bake→finalize 512.6 s, bake→finalize 160.7 s. Baked metallic
foreground mean 0.375 → post-pass 0.351; segments before→after: crimson 0.030→0.000, skin 0.245→0.037, glow 0.088→0.000,
armour 0.446→0.427; roughness overall 0.548→0.557. Final GLB `metallicFactor 1.0 / roughnessFactor 1.0`, ORM
R(AO) 0.549 · G(rough) 0.627 · B(metal) 0.281 (max 0.918, 51 % of atlas texels >0.1); GLB check `ok: true`. Renders
inspected (0 clipped pixels): dark iron armour with metal highlights, matte crimson cloth, natural skin, glowing ember
core. Refreshed artefacts in `examples/proof_run/`: `final_rigged_*`, `final_textured_*`, `final_*_stats.json`,
`stage8_maps_sheet.png` (final maps with real metallic mask), `pbr_postpass_report.json`, `pbr_glb_report.json`,
`pbr_fix_before_after.png` (neutral-exposure old-vs-fixed), `ui_previews/07_texture.png`, logs
`pbr_postpass.log`, `pbr_glb_check.log`, `pbr_eval_run_*.log`.
Not picked: heuristic metal-mask replacement (model metallic already sound), albedo highlight flattening (positive
painted deviation mean only 0.018), extra detail-normal noise (normal xy deviation 0.27), emission map (no emission input
on core ApplyTextureToMesh 0.49 — deferred), MR steps/seed/LoRA tweaks (unnecessary). Honest gaps: the main repo's own
runtime had been removed before the fix, so porting was validated with `py_compile`, `build_workflows.py --check`,
`build_layouts.py --check`, `check.py` static checks (OK) and the refreshed artefacts come from the eval clone seeded with
the earlier proof's stage assets; the optional `07b_texture_ultratex_modular` output was not re-checked with
`pbr_postpass --glb`.

## Added after the proof run — optional negative prompts
Optional negative-prompt support was added after the proof run as a runner/parameter hook, not a graph change: the
checked-in workflows keep `negative_prompt: ""` and `cfg: 1.0`, so the proof results above remain the output of those
proven settings. `scripts/run_pipeline.py` now accepts `--negative TEXT` / `--cfg N` (patched in memory into
`01_concept` and `02a_front_apose`: `TextEncodeQwenImage21` node 5 `negative_prompt`, KSampler node 7 `cfg`; cfg
auto-raises 1.0 → 3.0 if omitted) and `--views-negative` / `--views-cfg` for `02b_turnaround_views` (negative
`TextEncodeQwenImageEditPlus` nodes 32/42/52/62, KSamplers 34/44/54/64; **experimental** because the Lightning 4-step
LoRA is distilled for cfg 1.0; auto 2.0). `07_texture` (UltraTex) has no negative-prompt path and is never patched.
The same values can be set under `generation` in `config.local.json`. This feature was validated statically
(`py_compile`, `scripts/check.py`, unit check of the in-memory patching on the checked-in API graphs) but **not
re-executed on the GPU** because the runtime had been cleaned; any run using it records the overrides in
`logs/pipeline_run.json` (`generation`, `_generation_overrides`) so it is visibly a deviation from the proven cfg 1.0
baseline.

## Added after the proof run — context sheet, texture view sheet, high-poly textured renders
The proof run itself was cleaned down to this repo before these three presentation hooks existed; their runner code
(`step_turnaround`, `step_texture`), the scripts (`scripts/make_context_sheet.py`, the extended
`scripts/contact_sheets.py`) and the manual commands in `docs/HUMAN_GUIDE.md` are in place for every future run, but
the changing of `scripts/run_pipeline.py` was not re-executed end-to-end (runtime removed). The proof artefacts
shipped for them are therefore produced as follows and flagged accordingly:
- `examples/proof_run/previews/context_sheet.png` (1,592×1,192, six tiles: concept, front A-pose, back, right side,
  three-quarter, left side) was generated with the new `scripts/make_context_sheet.py` from the earlier proof's copies
  of the same seed-101 concept / turnaround outputs (new run's copies were cleaned; new run used identical graphs,
  seeds and parameters and its `02a`/`02b` outputs matched).
- `examples/proof_run/previews/stage7_views_sheet.png` is the accepted run's six-view sheet (built before the script
  existed with an equivalent inline Pillow montage; the new `contact_sheets.py --order "" --sort natural --single`
  path reproduces the same 3×2 layout/title on future runs).
- `examples/proof_run/previews/stage7_highpoly_textured_{front,three_quarter,back}.png` were rendered now with the
  shipped `scripts/blender_preview.py --keep-materials --exposure 0.9` from the earlier proof's textured high-poly
  GLB (299,992 tris · 899,628 verts after UV split · 1 material, 1 UV layer, 3 images; IMGSTATS max 221–225,
  0 clipped pixels; `examples/proof_run/stats/stage7_highpoly_textured_stats.json`). That GLB is the extra_views-OFF
  output of the original proof; the new run's extra_views-ON textured high-poly GLB was cleaned with the runtime and
  is represented here by its six raw albedo views (`stage7_views_sheet.png`) and the final low-poly renders.
- Future runs of `scripts/run_pipeline.py` write all three automatically: `02_turnaround/context_sheet.png` +
  `previews/context_sheet.png` at the end of Stage 2, and `07_texture/views_sheet.png` +
  `previews/stage7_views_sheet.png` + `previews/stage7_highpoly_textured_*.png` at the end of Stage 7.
- Stage 8 **map sheet** hook (`step_bake` → `08_bake/maps_sheet.png` + `previews/stage8_maps_sheet.png`, built with
  `scripts/make_context_sheet.py` from `bake_basecolor/normal/roughness/metallic.png` + `cycles_ao_ao.png`) was added
  after the proof run and repo cleanup as well; it is validated statically and unit-checked with the new script, and
  will run on the next runtime restoration. The tracked proof artefact
  `examples/proof_run/previews/stage8_maps_sheet.png` was generated with the new script from the **earlier proof's**
  five bake maps (`BakeLow_*.png` + `cycles_ao_ao.png`, same pipeline, same models; the new run's `08_bake/` maps were
  cleaned with the runtime). Label notes: metallic is near-black because black = non-metal.

## Deviations / decisions vs. the original proof setup
1. Stage 2 shipped as two workflows (`02a_front_apose`, `02b_turnaround_views`) instead of one combined graph (memory
   isolation on 16 GB; identical proven parameters).
2. Stage 7 runs with `extra_views = "on"` and all three views (right/back/left) wired at native 1024 (new requirement;
   see Stage 7 finding).
3. Retopology variant A uses the ZGltYQ/ComfyUI-LATO2 node (upstream, native AMD support on the ROCm venv) instead of
   the retired local LATO.2 port; QuadriFlow remains the second equal variant.
4. `setup.py` installs ComfyUI/AI models from public sources into the repo; on this machine the weights were hardlinked
   from the earlier proof setup instead of re-downloaded (same files).
5. PBR material fixes ported after the proof run (from the temp eval clone): UV GLBs exported without placeholder
   material (`blender_uv_chart.py`), separate MR conditioning with `extra_views: "off"` in `07_texture`, and the
   deterministic `pbr_postpass.py` + GLB material guard in `step_bake` (see **PBR material fix**).
6. Sample timings differ from the original proof only where noted (A-pose edit slowed by desktop VRAM use; 2511 views
   443.6 s here vs ~115 s per view earlier; texture with extra views 286.9 s vs 162.4 s without).

## Honest gaps
- `setup.py` was exercised in `--reuse-models` mode: venv creation, ROCm torch install, ComfyUI clone + requirements,
  node clones + requirements, LATO.2 code/config and config.local.json were all executed fresh; the Hugging Face download
  loop, Direct3D INT8 `setup_amd.py` download and the LATO.2 weights/DINOv2/image-model download were skipped because
  the files were present (their manifests and presence are checked by `check.py`). A clean machine running plain
  `python setup.py` performs those documented downloads sequentially but that exact path was not re-run here.
- The Direct3D-V3 model files used in the proof are the original-format weights from the earlier setup, not the INT8
  MostAadTech checkpoints that `setup.py`'s clean path downloads; both are what the AMD fork's README covers.
- e2e graphs and the ModuleTemplate example were validated but not executed as whole graphs (see above).
- The back-view soft brown smear is a visible texture limitation of the accepted output (present in the original proof too).
