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

---

# CharacterPipeline-Trellis2 module — TRELLIS.2 image-to-3D (proof in a fresh eval clone)

The second pipeline module (`workflows/CharacterPipeline-Trellis2/` + `scripts/run_pipeline_trellis2.py`) was proven in a
separate clone of the repository (`3DFlow-AMD-eval\repo`, fresh `venv/`, fresh ComfyUI v0.49.0, fresh custom-node clones
seeded from the CharacterPipeline models, Windows 11 / Ryzen 5 7600 / 32 GB / **AMD Radeon RX 7800 XT 16 GB**, ROCm 10.2,
Blender 5.2.1). The module runs stage 3 with ComfyUI's native core TRELLIS.2 nodes and `Comfy-Org/TRELLIS.2` int8_convrot
weights — no custom TRELLIS.2 node pack, no custom wheels, no pip installs. Local3D's TRELLIS2 setup was used as a
reference only; the graph, option layout, runner, manifest, layouts, docs and proof are this repository's own. Small
artefacts: [`examples/proof_run_trellis2/`](../examples/proof_run_trellis2/) (per-run previews, stats JSONs, logs).

## Setup and model downloads

- `python setup.py --only trellis2` was exercised by downloading the four `Comfy-Org/TRELLIS.2` files **sequentially**
  (one at a time) into a staging folder, then hardlinking them into `comfyui/models/`: `diffusion_models/trellis_2_int8_convrot.safetensors`
  5009.7 MB in 549 s · `clip_vision/dino_v3_vit_l.safetensors` 1156.4 MB in 114 s ·
  `vae/trellis_2_shape_vae_bf16.safetensors` 1045.1 MB in 88 s · `vae/trellis_2_texture_vae_bf16.safetensors` 904.5 MB in 82 s
  (≈8.1 GiB total, `/tmp`-free staging log `dl_trellis_models.log`). The other CharacterPipeline models came from the
  existing runtime via `setup.py --reuse-models … --skip-models` (same files). Note: the eval runtime did not link the
  LATO.2 weights, so `lato2` retopo models are reported missing by `check.py` there — the proof runs used `--retopo quadriflow`.
- New UI layouts for the four stage-3 graphs were generated in the live ComfyUI frontend with
  `scripts/layout_ui.py --pipeline CharacterPipeline-Trellis2 --workflow …`: every graph reported
  `overlaps=0 outside=0 titleOverflow=0 -> OK` (03a: 23 nodes/30 links/4 groups · 03b: 25/38/5 · 03c: 31/49/5 · 03d: 33/57/6).
  Screenshots: `examples/proof_run_trellis2/previews/ui_previews/03*.png`. The nine shared workflows and UI files are
  byte-identical to `CharacterPipeline` (SHA-256 equal for API and UI), so their proven layouts were mirrored.
- Validation: `scripts/check.py --live` in the eval clone → **static checks: OK · live check: done** (log
  `examples/proof_run_trellis2/logs/check_live.txt`). The only live-check messages were the two expected unrelated ones:
  missing LATO.2 weights in this reuse setup and the optional `UTX*` classes of `07b_texture_ultratex_modular` (its custom
  node pack is not installed here). Every node class and every input name of the four TRELLIS.2 graphs and all shared
  graphs validated against `/object_info`; `comfy_run.py --validate` on 03a and 03d reported `missing classes: 0`.
- Input image: the earlier proven Cinder Warden front A-pose image (`front_apose_00001_.png`, 2,537,409 B) staged as
  `comfyui/input/cp_trellis2_input.png`. The graph crops it with BiRefNet + `ImageCropToMask` (1024², pad factor 1.1, black).

## Standalone stage-3 graph runs (all four option workflows executed)

Each graph was submitted once directly with `scripts/comfy_run.py` (`--timeout 3600`) to the eval server, on the RX 7800 XT:

| Workflow | Graph | Wall time | Outputs (tris / verts / size) |
|---|---|---|---|
| `03a_trellis2_coarse_mesh` | 23 nodes | **66.6 s** | `mesh_00001_.glb`: 699,612 tris / 349,592 v / 16.01 MB |
| `03b_trellis2_full_mesh` | 25 nodes | **119.0 s** | `mesh_00002_.glb`: 699,706 tris / 349,773 v / 16.02 MB |
| `03c_trellis2_coarse_builtin_paint` | 31 nodes | **86.8 s** | `mesh_00004_.glb` + `textured_00002_.glb` |
| `03d_trellis2_full_builtin_paint` | 33 nodes | **189.7 s** | `mesh_00003_.glb`: 699,752 tris / 349,796 v; `textured_00001_.glb`: 699,752 tris / 422,125 v / 23.08 MB |

The 03d `textured_00001_.glb` clay+material render was inspected: dark plate armour, crimson tabard, ember chest core and
skin arms are all present in the TRELLIS.2 built-in painter output (`stage3_trellis2_textured` renders in proof_run_trellis2).

## Full option-matrix proof runs (stage 03 → 10 via the module runner)

Each run used `scripts/run_pipeline_trellis2.py --trellis-mode <coarse|full> --texture <ultratex|builtin> --output-dir trellis2_runs/<run> --only trellis2,cleanup,retopo,uv,texture,bake,rig,animation,finalize --retopo quadriflow --lowpoly quadriflow`
with the proven turnaround images seeded in `<output>/02_turnaround/` (the runner's 01–02 steps are mirrored graphs and
were skipped in the matrix runs; see gaps). Every run finished `DONE` (exit 0):

| Run | Options | Workflow | Total | Stage 3 | Cleanup 300k | Retopo (QuadriFlow) | UV low islands / cov / inv | UV high islands / cov / inv | Texture | Final animated GLB |
|---|---|---|---|---|---|---|---|---|---|---|
| `full_ultratex` | full + ultratex | 03b | **700.0 s** | 136.7 s (699,707 tris) | 299,986 f, 1 comp, watertight, Euler −8 | 3,905 quads = 7,810 tris, 12 boundary edges | 85 / 56.5% / 14 | 157 / 45.2% / 489 | UltraTex 322.3 s, 50.32 MB high-poly | 28.09 MB (7,810 tris) |
| `full_builtin` | full + builtin | 03d | **511.4 s** | 246.7 s (699,700 tris; textured 24.2 MB) | 299,976 f, 1 comp, watertight, Euler −12 | 4,121 quads = 8,242 tris, 14 boundary edges | 102 / 54.5% / 0 | 159 / 44.9% / 593 | builtin (stage 03) 21.2 s copy/preview | 25.15 MB (8,242 tris) |
| `coarse_ultratex` | coarse + ultratex | 03a | **633.2 s** | 87.3 s (699,592 tris) | 299,986 f, 1 comp, watertight, Euler −4 | 4,316 quads = 8,632 tris, 0 boundary edges | 94 / 55.8% / 5 | 167 / 44.8% / 102 | UltraTex 296.8 s, 50.88 MB | 27.52 MB (8,632 tris) |
| `coarse_builtin` | coarse + builtin | 03c | **434.4 s** | 148.1 s (699,604 tris; textured 22.5 MB) | 300,000 f, 1 comp, watertight, Euler −4 | 4,269 quads = 8,538 tris, 0 boundary edges | 86 / 56.6% / 2 | 160 / 44.7% / 30 | builtin (stage 03) 22.6 s copy/preview | 24.25 MB (8,538 tris) |

Per-stage seconds (`full_ultratex`: cleanup 60.2, retopo 7.8, uv 41.3, texture 322.3, bake 63.0, rig 10.2, animation 38.0,
finalize 20.4 · `full_builtin`: 63.2, 8.8, 43.7, 21.2, 63.9, 6.1, 37.0, 20.7 · `coarse_ultratex`: 67.6, 8.7, 41.7, 296.8,
63.8, 8.1, 38.0, 21.1 · `coarse_builtin`: 66.9, 9.9, 43.7, 22.6, 68.3, 10.1, 41.8, 22.9). Machine-readable records:
`examples/proof_run_trellis2/<run>/stats/pipeline_run.json` (runner) + cleanup metrics, QuadriFlow JSON, UV metrics,
BakeForger result, PBR post-pass + GLB reports, animation clips and preview stats.

All four runs:
- Stage 8 BakeForger (normal/base colour 4096, roughness/metallic 2048, 42–43 s) → Cycles AO 2048 → `pbr_postpass.py` →
  `08b_assemble` → `pbr_postpass.py --glb` guard **ok=true** with `metallicFactor=1.0`, `roughnessFactor=1.0`, ORM
  texture 2048², metallic non-empty. ORM channel means (R occlusion / G roughness / B metallic):
  `full_ultratex` 0.528 / 0.641 / 0.243 (max 0.886) · `full_builtin` 0.508 / 0.736 / 0.560 (max 1.0) ·
  `coarse_ultratex` 0.524 / 0.624 / 0.290 (max 0.886) · `coarse_builtin` 0.523 / 0.744 / 0.583 (max 0.953).
- SkinTokens rig ran on the assembled low-poly (6.1–10.2 s); `blender_animate.py` produced the 10 clips (`cinder_warden_trellis2_clips.json`,
  Walk/Run foot slide **0.0 / 0.0 cm/s** in every run), 36 proof frames per run (`anim_sheet*.png`), and finalize copied
  `final/cinder_warden_trellis2_{animated.glb,clips.json,rigged_textured.glb,trellis2_mesh.glb}` (+ `…trellis2_textured_highpoly.glb`
  on the built-in-painter runs). SkinTokens vertex-group counts varied by run (25 / 33 / 60 / 66); all clips exported and
  animated without errors.
- Preview renders were opened and checked (`IMGSTATS` clipped fraction 0.0 in every final render): full-mode geometry is
  visibly crisper (helmet, pauldrons, finger plates) than coarse; UltraTex base colour is rich with clean PBR separation,
  while the built-in painter is flatter and its metallic channel is over-bright (foreground metallic mean 0.56–0.58 after
  post-pass vs 0.24–0.29 with UltraTex), so the built-in option reads more uniformly metallic/glossy. In coarse mode the
  built-in painter lost the glowing chest core (dark disc) and the coarse mesh shows minor perforations in the thin cloth
  tassets; full + built-in and both UltraTex runs keep the ember core and red tabard.

## What was reused unchanged vs. new

New: four stage-3 graphs (`build_trellis2_workflows.py`), their layout specs (`build_trellis2_layouts.py`) and UI files,
runner `run_pipeline_trellis2.py` (with `--trellis-mode`, `--texture`, `--output-dir`, `--character`, `trellis2` config
block, model pre-flight), `setup.py --only trellis2`, manifest/docs, `check.py` trellis2 generator + node-class checks.
Shared (mirrored byte-identical API/UI, executed by the module runner in every matrix run): `01_concept`, `02a_front_apose`,
`02b_turnaround_views`, `04_cleanup`, `05a_retopo_lato2`, `07_texture`, `08a_bake`, `08b_assemble`, `09_rig`; scripts
`cleanup_islands.py`, `blender_quadriflow.py`, `blender_uv_chart.py`, `blender_bake_ao.py`, `pbr_postpass.py`,
`blender_animate.py`, `blender_anim_proof.py`, `contact_sheets.py`, `make_context_sheet.py`.

## Honest gaps / observations for the Trellis2 module

- The matrix runs did not execute the module's `concept`/`turnaround` steps (01–02): they are the proven CharacterPipeline
  graphs mirrored byte-identically and validated against the live server, and the proof runs were seeded with the earlier
  proof's front A-pose/views so all four options could be compared on the same input. Running a full `concept → finalize`
  default run through `run_pipeline_trellis2.py` was not repeated here (the shared-stage code paths are the same as the
  main runner; `02b` still needs its 19.5 GB model).
- `05a_retopo_lato2` and the optional `07b_texture_ultratex_modular` graph were not executed inside this module (identical
  mirrored/shared workflows; LATO.2 weights and the optional modular node pack were not installed in the eval runtime).
  The `lato2` retopo variant and `trellis2.ultratex_variant=modular` option are wired through the runner but only the
  QuadriFlow + core-UltraTex + built-in-painter paths were run in the module proof.
- QuadriFlow outputs are not closed on the two full-mode runs (12 and 14 boundary edges; 0 on coarse runs). UV charting
  reported small numbers of inverted faces on low-poly (0–14 of ~8k faces) and more on the 300k high-poly (30–593 of ~300k
  faces; 0 faces outside 0–1) in the original proof runs. These metrics differ from the original proof's 0-inverted /
  closed QuadriFlow result because TRELLIS.2 generates a different 300k surface (Euler −4…−12, i.e. genus > 0 handles)
  than VecShape/Direct3D; they are reported as measured, not hidden. **Fixed post-proof** by the UV repair pass in
  `scripts/blender_uv_chart.py` — see *UV repair pass* below (all four proof assets now 0 inverted, 0 degenerate,
  0 outside; checker render inspected).
- The built-in painter's PBR maps are approximate (high metallic across the foreground); `pbr_postpass.py` clamps
  crimson/skin/glow regions but the neutral armour stays highly metallic. Use the UltraTex option when PBR material
  separation matters.
- TRELLIS.2 is driven by a single front image; the back view is inferred. The back of the character is plausible but
  less detailed (visible in `final_textured_back.png`). TRELLIS.2's raw mesh is not watertight (standalone tests and the
  cleanup input are non-watertight / multi-component); the existing cleanup chain makes it watertight before retopo.
- VRAM was not separately instrumented beyond `/system_stats` (allocator reserves most of the 16 GB card while sampling);
  timings in the tables are wall-clock from this machine and vary with server model-cache state (stage 3 took 67–148 s
  coarse and 137–247 s full across runs).
- The eval clone's `setup.py --only trellis2` download path is represented by the sequential `huggingface_hub` downloads
  of the same four repo files into staging then hardlink (the `setup.py` function contains the same sequential loop); a
  clean cold `python setup.py --only trellis2` into an empty `comfyui/models` was not itself re-run end-to-end.
- `examples/proof_run_trellis2/*/logs/console.log` are the raw runner console captures; `logs/check_live.txt` is the
  eval-clone `check.py --live` output and includes the two unrelated expected missing items listed above.

## UV repair pass (post-proof fix for the module's inverted UV faces)

Diagnosis of the proof UV GLBs showed the inverted faces were not flipped charts: on the 300k high-poly meshes almost all
were isolated micro-slivers (UV area ≤ 1% of the median face area, 489/490, 594/594 and 103/103 single-face clusters) left
by the ANGLE_BASED unwrap; low-poly had 0–14 inverted faces (one 12-face cluster plus isolated faces). `scripts/blender_uv_chart.py`
now runs a repair pass after unwrap and before `pack_islands`: every polygon with signed UV area ≤ 1e-12 (inverted or
zero-area) has its edges flagged as seams and is planar-projected on the cluster's dominant normal axis with forced positive
orientation (bad faces connected by shared vertices share one projection/island; disagreeing or fully degenerate 3D faces
get an individual island). The atlas is re-packed, then validated, and a post-pack pass repairs any borderline sliver that
packing rescaled below the epsilon. New metrics: `uv_degenerate_faces`, `uv_repaired_faces` (next to `uv_inverted_faces`,
`uv_faces_outside_0_1`). Both runners (`run_pipeline.py`, `run_pipeline_trellis2.py`) now gate their `uv` step on these
metrics and stop if any inverted, degenerate or outside face remains. No chart merge/unwrap settings changed, so meshes that already had 0 inverted faces (the
CharacterPipeline proof assets) take the same path as before apart from recording the new counters.

Re-run on the four TRELLIS.2 proof inputs in the eval clone (`examples/proof_run_trellis2/uv_repair/uv_repair_metrics.json`;
per-run low-poly checker previews in `uv_repair/previews/`):

| Run | Low-poly before → after | High-poly before → after |
|---|---|---|
| `full_ultratex` | inv 14 → **0**, deg 0, repaired 14, islands 85 → 94, cov 56.5% → 57.6% | inv 489 → **0**, deg 0, repaired 601, islands 157 → 372, cov 45.2% → 45.1% |
| `full_builtin` | inv 0 → **0**, deg 0, repaired 0, islands 102 → 102, cov 54.5% → 54.5% | inv 593 → **0**, deg 0, repaired 844, islands 159 → 526, cov 44.9% → 45.3% |
| `coarse_ultratex` | inv 5 → **0**, deg 0, repaired 5, islands 94 → 99, cov 55.8% → 56.1% | inv 102 → **0**, deg 0, repaired 120, islands 167 → 211, cov 44.8% → 44.0% |
| `coarse_builtin` | inv 2 → **0**, deg 0, repaired 2, islands 86 → 88, cov 56.6% → 56.4% | inv 30 → **0**, deg 0, repaired 40, islands 160 → 169, cov 44.7% → 44.4% |

All four: `uv_inverted_faces = 0`, `uv_degenerate_faces = 0`, `uv_faces_outside_0_1 = 0`; low-poly islands 88–102 (<100
except `full_builtin`'s pre-existing 102, unchanged because that mesh had no bad faces), coverage > 50%. The added atlas
entries are the tiny repaired islands (high-poly island counts rise because each cluster of bad faces becomes its own
island; coverage changes are < 1 percentage point).

Downstream regression (`trellis2_runs/full_ultratex_uvfix` in the eval clone, runner `--only uv,texture,bake,rig`,
full + ultratex, fixed inputs, total **447.3 s**): UV 47.9 s (low 94 islands/57.55%, high 372 islands/45.12%, both
0 inverted/degenerate/outside) → UltraTex `07_texture` 325.8 s, 50.26 MB textured high-poly GLB → Stage 8 bake 63.1 s,
27.21 MB final low-poly, `pbr_postpass --glb` **ok=true** (`metallicFactor=1`, `roughnessFactor=1`, ORM R 0.537 / G 0.636 /
B 0.248, max 0.886) → SkinTokens rig 10.4 s, 27.33 MB. The textured high-poly render and Stage 8 map sheet
(`examples/proof_run_trellis2/uv_repair/previews/regression_stage7_highpoly_textured_front.png`,
`regression_stage8_maps_sheet.png`) were inspected and match the original proof quality (render IMGSTATS clipped fraction
0.0). Not done: the original CharacterPipeline proof assets were not re-run with the patched script (that proof data was
cleaned from the repo; the repair pass is a no-op when no face has signed area ≤ 1e-12); QuadriFlow boundary edges on the
TRELLIS.2 full-mode runs (12/14) are a retopo matter and remain as documented.

---

# GodotGamePipeline module — Kimi game pipeline adapted for our PC (LLM-agnostic, game-agnostic)

Proven in the temp eval clone (`3DFlow-AMD-eval\repo`, same RX 7800 XT / ROCm 10.2 / ComfyUI 0.49 runtime, Python 3.12,
Blender 5.2.1, Node 26, .NET SDK 11, Windows 11). The reference PixelArtistry Kimi Game Pipeline was read from its site
(pages index/comfyui/prompts/tips; setup skipped) and public repo; Local3D/Mr. Mak were reference only. Small artefacts:
[`examples/proof_run_godot/`](../examples/proof_run_godot/).

## Setup and validation

- Optional tool install (`python setup.py --only game` in the eval repo, present-tools path): Godot 4.8 **standard**
  downloaded from the official GitHub release (`Godot_v4.8-stable_win64.exe.zip`, 66.8 MB, extracted to
  `tools/godot/4.8-standard/`) and verified `4.8.stable.official.6b1d9928d`; local mono folder
  `F:\Godot_v4.8-stable_mono_win64` copied to `tools/godot/4.8-mono/` (`4.8.stable.mono.official.6b1d9928d`); Godot MCP
  Pro v1.27.0 copied from `F:\godot-mcp-pro-v1.27.0` to `tools/godot-mcp-pro/` (102.2 MB incl. bundled node.exe).
  The mono release zip URL was HEAD-checked (200, 101.3 MB) for the clean-download path. `setup.py --only mr_mak` cloned /
  copied Mr. Mak Workspace into `tools/mr-mak-workspace`, installed the `godot-game-pipeline` skill into
  `.agents/skills` + `.claude/skills` and `processes/godot-game-pipeline.md`; its `node scripts/sync-skills.mjs --check`
  reported **376 skill files verified identical for Codex and Claude**. UltraTex Modular fork + adapter/decoder installed
  via `setup.py --only ultratex_modular` (loras 478.2 MB ×2 with SHA256 verified, decoder, Real-ESRGAN 4.9 MB, moderngl).
- MCP: Godot MCP Pro installed **user-scoped in Claude Code** with `claude mcp add --scope user godot-mcp-pro -- <tools
  node.exe> <tools server/build/index.js>`; `claude mcp list` → Connected. Project-scoped `game_godot_project.py install-mcp
  --client auto` detected `claude-code,codex`, installed the plugin into the game project, wrote `.mcp.json` + Codex
  config, copied `.claude/skills.md`, and reported the reload/restart instruction. 208 MCP tools exposed.
- `scripts/check.py --live --no-models` on the main repo with the eval server: **static checks: OK · live check: done**
  (all 4 game workflows + all existing workflows validated against `/object_info`, presets + prompts checked);
  `scripts/check.py --no-models` static also OK with server down.
- UI layouts via `scripts/layout_ui.py --pipeline GodotGamePipeline` in the live frontend: `01_concept_qwen_image21`
  9 nodes/9 links/1 group · `02_hero_tpose_qwen_edit2511` 16/21/3 · `03_lowpoly_asset_trellis2_core` 56/89/5 ·
  `03b_lowpoly_asset_trellis2_modular` 50/76/5 — all `overlaps=0 outside=0 titleOverflow=0 -> OK`; screenshots in
  `examples/proof_run_godot/previews/ui_previews/`.

## ComfyUI workflows (measured on RX 7800 XT)

All eight template assets were generated by `run_game_pipeline.py --only assets --asset <id>` (concept 1024² → TRELLIS.2
low-poly → UltraTex core or Modular → LODTailor/Trimmer → BakeForger normal → unwrap → bake), then cleaned by
`game_blender_cleanup.py` and imported into Godot. The GPU was idle during this asset loop (no concurrent Godot tests);
runner logs: `logs/asset_runs/runner_*.json`, full log `logs/asset_runs/progress.log`.

| Workflow | Runs (seconds are ComfyUI workflow elapsed) | Result |
|---|---|---|
| `01_concept_qwen_image21` | 8 asset concepts 99–124 s each; dewblob 123.6 s; hero design 135.4 s; weapon concept 99.1 s | all 9 concepts inspected; `previews/concepts/*.png`, `previews/hero_concept.png` |
| `02_hero_tpose_qwen_edit2511` | hero concept → T-pose: **113.0 s** | `hero_tpose.png` inspected (symmetric T-pose, same hood/proportions) |
| `03_lowpoly_asset_trellis2_core` | **clean idle timings**: Lumenbud 643.4 s, Mossrock 800.5 s, Glowbark 593.0 s, Thornwarden 798.8 s (~10–13 min), hero Tavi 460.6 s, Lumenbrand weapon 296.0 s. Dewblob original proof run 1375.9 s is kept as `logs/core_run_old_contended.log` (it overlapped Godot editor tests; an earlier uncached pass was 789.8 s) | raw GLBs 6.5–9.9 MB; maps basecolour/normal/roughness/metallic 2048² (normal uses BakeForger output slot **2**; BakeForger fork accepts `FILE_3D_GLB`, commit `5016bd7`); previews inspected for every asset |
| `03b_lowpoly_asset_trellis2_modular` | Puffcap 690.2 s, Mossy Hut 982.4 s, Garden Fence 630.3 s, Dewblob 742.5 s workflow / 752.9 s runner | outputs `*_ultratex_only.glb` + final GLB + 2048² maps; `upscale_mode="Fast"` (fork exposes Fast/Quality), 12 albedo + 6 MR views @1024; previews inspected |

Adaptation fixes found during proof: (1) BakeForger inputs widened to `FILE_3D,FILE_3D_GLB` in our fork (`5016bd7`);
(2) normal image is BakeForger output slot 2; (3) modular `UTXFileToMesh` rejected the custom `_BakedFile3D` object
(`'…' has no attribute 'is_disk_backed'`), so the modular graph feeds the low-poly `MESH` (node 126) directly to
`UTXUnwrapMeshUVV25`/`UTXApplyMaterials` and passes the BakeForger normal image to `UTXApplyMaterials.normal`.
Removed unsupported/unneeded reference nodes: `MemoryCleaner`, `WTiVoFastMergeByDistance`, `UTXFileToMesh`,
Pixal3D/MoGe/Pixal3D switch, GGUF loaders.

## Blender scripts, terrain, hero rig/animation and weapon fit

- **Cleaned game assets** (`examples/proof_run_godot/stats/cleaned_assets_report.json`; bottom-centre pivot, one material,
  textures kept, target height/tri budget from template): Dewblob 2,000 tris 0.8 m; Puffcap 2,500/0.9 m; Lumenbud
  1,482/0.55 m; Mossrock 1,991/1.2 m (`Mossrock-colonly` convex hull); Glowbark 5,985/5.0 m (`Glowbark-colonly`
  cylinder trunk); MossyHut 9,825/3.6 m (`MossyHut-colonly` box); Thornwarden 9,986/3.2 m; GardenFence 1,489/1.1 m
  (`GardenFence-colonly` box); hero Tavi 19,998 tris 1.2 m; Lumenbrand 1,498 tris longest axis 0.62 m (weapon cleanup
  scales by the longest axis rather than the height target). Each asset's `_metrics.json` + previews are collected.
- **Terrain** (`game_blender_terrain.py`): 40 × 0.6 × 40 m bevelled slab, vertex colours (FLOAT_COLOR linear),
  `terrain_mat`, `Terrain-colonly`: 9,506 verts / 19,008 tris, ~2.4 s. First Godot render showed a too-bright orange path
  (BYTE_COLOR + overly saturated preset colour); fixed by switching to `FLOAT_COLOR` and muting the path colour to
  `#8f8778` in `templates/game_template.json` and `presets/cozy_forest_action.json`. Final screenshots show a muted
  sandy path (sampled pixel ~RGB 164,166,129) and green ground.
- **Hero rig / animation**: SkinTokens `09_rig` ran on the textured low-poly hero in **8.1 s** (`logs/hero_rig.log`,
  25 vertex groups/bones, textures preserved). `blender_animate.py` exported 10 clips (`Idle` 96, `Walk` 24, `Run` 16,
  `Jump` 36, `LightAttack` 20, `Combo` 36, `HeavyAttack` 44, `Roar` 54, `HitReact` 16, `Death` 48 frames @24 fps;
  `stats/hero_rigged_anim_clips.json`). A `Block` clip was added by duplicating `Idle` (`hero_rigged_anim_block.glb`) —
  it is a stand-in, not bespoke blocking animation. **Arm-axis fix (after playtest):** the first clips rotated the arms
  about armature X before lowering (a roll on the T-pose arm), so the hero stayed visually in a T-pose while the legs
  moved. `make_pose` now lowers the arms to the sides about armature Y (`ARM_DOWN = 64°`) and then swings them about X;
  elbows bend about Z in the correct direction (see `arm_rot` / `fore_rot` in `scripts/blender_animate.py`).
- **Stage 10 weapon fit** (`game_blender_weapon_fit.py`, `logs/weapon_fit.log`, `stats/weapon_fit_report.json`):
  on the rigged animated hero (v2 arm-fix clips) the weapon is parented at the `RightHand` bone, measured against all
  10 clips plus a `Guard_synthetic` pose (right arm rotated in-script to align the current blade axis to up/forward).
  **All 9 checks pass**: grip within 2 cm (0.0 m), not mirrored, rest no body contact (0 contacts, 0.32 m gap), clips
  checked, block clip present, Idle/Walk/Run/Block contact-free, tip above hand in block, tip forward in block, tip
  forward in attacks. Honest limits: only `HeavyAttack` still touches the body at some frames (max 9 contacts); all
  other clips (Block, Combo, Death, HitReact, Idle, Jump, LightAttack, Roar, Run, Walk) and `Guard_synthetic` report 0
  contacts. The guard pose is synthetic. The unrigged T-pose fit (`stats/weapon_fit_tpose_report.json`,
  `logs/weapon_fit_tpose.log`) remains as the earlier static-hero measurement (0 body contacts, 0.053 m gap). The proof
  games now use the **rigged, animated combined GLB** (`hero_with_weapon_rigged.glb`, 11 clips incl. `Block` and
  `HeroWeapon` under `RightHand`) copied to `assets/props/Tavi.glb`.
- `game_blender_lineup.py` was added and syntax/static-checked but not exercised in the proof run.

## Godot 4.8 proof game — Lumenwood Grove (C# / mono)

`godot_proof/game`, scaffolded from `templates/presets/cozy_forest_action.json` by `game_godot_project.py scaffold`
(`project.godot` with input map, `LumenwoodGrove.csproj` Godot.NET.Sdk/4.8.0 net10.0 Nullable, `.sln`, NuGet.Config,
`scenes/level.tscn`, `scripts/Game.cs` + `layout_manifest.json` + `README.md`).

- **MCP tool calls** (`logs/mcp_csharp_tools.json`, through the stdio MCP helper — actual `tools/call`, not CLI):
  208 tools listed; `get_project_info` → Godot 4.8-stable; `build_csharp` → success, **0 errors / 0 warnings**;
  `play_scene` main → playing; player position before z=-14.0 → `simulate_action move_forward` press/release 1 s →
  z=-9.53 (`get_game_node_properties`); `get_game_screenshot` → `user://mcp_play.png` 1091×614; `stop_scene` → stopped.
  The tools are now installed user-scoped and appear in the client tool list; the MCP helper/headless paths were used
  for the later automation instead of the live-input tools at the user's request (they were moving the desktop mouse).
- **Automated self-playing test** (`-- --autoplaytest`, log `logs/autoplaytest_csharp.log`, result
  `stats/playtest_results_csharp.json`): 5 enemies (2 Dewblob, 2 Puffcap, 1 Thornwarden), 13 Lumenbuds collected,
  5 kills, `GAME_VICTORY time=12.7`, `GAME_DEFEAT time=7.3`, **13/13 PLAYTEST PASS** → `PLAYTEST_ALL_PASS`:
  `start_screenshot`, `encounter_screenshot`, `pickup_collected`, `hero_walk`, `combat_kill`, `walk_path_ok`,
  `boss_awake`, `boss_phase2`, `boss_defeated`, `win_results_screen`, `win_reached_grove_restored`,
  `restart_after_victory_resets`, `loss_restart_resets_encounters`. Bot drives real InputMap actions; test-only
  invulnerability is enabled for the win path and disabled for the loss case (documented in `game/README.md` and the
  results JSON). After the final asset import, both runs passed with **all GLB assets visible** in the screenshots
  (`01_start` through `10_defeat` inspected: Glowbark trees, Garden Fence, Mossrock, Lumenbud, Puffcap, Thornwarden
  boss, Tavi + fitted sword; results panel “Grove restored” 12.7 s / 5 creatures / 13 Lumenbuds; defeat panel). Extra
  proof shots `11_hero_attack.png` and `12_boss_slam.png` capture the first hero attack and the boss slam/shockwave.
- **Playtest fixes (after the first interactive run):**
  - *WASD / facing:* movement is now camera-relative (`CameraAxes`: screen-right = camera basis X, forward =
    camera forward projected on XZ), which corrects the inverted A/D from the fixed +X mapping; the hero faces the
    movement direction with the imported GLB front (+Z) using `rotation.y = atan2(facing.x, facing.z)` (previously
    the T-pose model was rotated 180° backwards). The bot converts its world target direction into the same camera
    axes, so the autoplaytest still passes.
  - *T-pose / walking / sword:* the game now loads the rigged animated `Tavi.glb` (combined `hero_with_weapon_rigged.glb`
    with the weapon under `RightHand`); an `AnimationPlayer` is found in `BuildPlayer` (log line `HERO_ANIM clips=Block,
    Combo,Death,HeavyAttack,HitReact,Idle,Jump,LightAttack,Roar,Run,Walk`) and `AnimatePlayer` drives `Idle`/`Run`
    (2.4×)/`Jump`/`Block`/`LightAttack`/`HeavyAttack`/`Death` (attack clips speed-fit to hit timings). The previous
    artificial visual bob and static T-pose GLB are gone; the lowered-arm animation fix puts the sword in the hand at
    the side rather than beside the head. Screenshots `01_start`, `04_hero_walk`, `05_encounter`, `07_boss_phase1`,
    `08_boss_phase2`, `10_defeat` inspected: boots on the ground, arms down, sword in right hand.
  - *Grounding:* the terrain GLB top is at `y = 0.6` but the old floor collider/props/enemies were at `y = 0`.
    `GroundY = 0.6f` now positions the floor collider top, player start, GLB props, pickups, enemies and boss on the
    terrain surface; the boss's feet sit on the grass (previously sunk ~0.5 m) and the hero is no longer buried.
  - *Boss attacks:* no longer only squash/stretch. The Thornwarden now rears back and trembles during wind-up
    (state 2), whips forward/down into a slam on the strike, and spawns an expanding orange shockwave ring on the
    ground (`SpawnShockwave`/`UpdateShockwaves`); while pursuing it rocks side-to-side with a lumbering gait.
    The Thornwarden (and the other enemies) now yaw to face the player (`atan2(dir.x, dir.z)`, generated GLBs have
    front +Z); dormant, the boss faces down the path toward the approaching hero. The slam lean/lunge signs were
    also corrected for front +Z (rear back tips up, strike lunges along local +Z). `07_boss_phase1.png` and
    `12_boss_slam.png` inspected after the fix: the Thornwarden's glowing eyes and chest core face the player/camera
    (previously its mossy back was shown).
  - *Fence gate (invisible blocker):* the static-prop collision boxes were unrotated and the inner GardenFence pieces
    left only ~1.35 m between boxes, with the player's starting x = 0 line 1 cm from the left box edge; walking
    straight W hit the collision box while the visual gap looked open. Prop colliders now take the prop yaw, and the
    fence layout was widened to x = -3.95 / -1.85 / +2.15 / +4.25 (~1.9 m visual gate, ~1.5 m collision corridor).
    `01_start.png` inspected: the gate is visibly wider with the hero centred in it.
  - *Duplicate colliders / enemy count / idles (second human test):* Godot's glTF importer turns `<Name>-colonly`
    helpers into hidden `StaticBody3D` nodes with renamed nodes, so the old removal-by-name left full-bounds invisible
    collision duplicates on every prop/terrain (sticking out beyond visible meshes). `RemoveCollisionHelpers` now
    strips imported `StaticBody3D` children too; a headless scene dump confirms only the terrain collision box, 4 map
    edge walls and the tight PropCollision boxes remain (all inside visible geometry). All four regular enemies plus
    the boss are spawned (`2 Dewblob, 2 Puffcap, 1 Thornwarden`); each now has a billboarded `Label3D` name tag and a
    Label3D label check passes `01_start.png`. Idle motion no longer uses a plain sine back-and-forth: `BossIdlePose`
    is a 7.5 s keyed weight-shift/breath with holds, Dewblob uses keyed squash/breathe with holds, and Puffcap hops
    intermittently with grounded rests (`EaseKeys`). Both engines still pass 13/13 autoplay checks.
- Level built from `layout_manifest.json`; gameplay numbers match the template (100 HP, 0.6 s protection, 0.25 block,
  0.35/0.35/0.55 s combo, Dewblob 40 HP, Puffcap 55 HP, boss 220 HP + phase 2 ×1.35 below 50%). Static props get
  collision volumes sized from the manifest (Mossrock convex hull, Glowbark cylinder trunk, MossyHut/GardenFence boxes).
  Assets must be re-imported (`Godot_... --headless --path game --import`) after regenerating GLBs; direct game runs do
  not re-import changed `.glb` files.

## Godot 4.8 standard / GDScript proof

`godot_proof_standard/game`, scaffolded with `godot.edition: standard`, `godot.language: gdscript` and validated by
`game_template.py` (standard cannot select C#; C#/mono selected in the C# template). `Game.gd` is now a **full parity
port of `Game.cs`** (same layout, all 10 GLB assets + terrain, static prop collisions, player movement/jump/mouse/combat/
block, enemy states, boss phases + telegraph, pickups magnet/drops, HUD, results/defeat panels, restart, and the same
13-check `--autoplaytest` bot). Godot 4.8 standard (`4.8.stable.official.6b1d9928d`) final run
(`logs/autoplaytest_gdscript.log`, exit 0): `GAME_READY state=Playing enemies=5 autoplay=true language=GDScript
edition=standard` → **13/13 PLAYTEST PASS** → `PLAYTEST_ALL_PASS`, `GAME_VICTORY time=12.7`, `GAME_DEFEAT time=7.7`
(`stats/playtest_results_gdscript.json`); screenshots in `previews/game_standard/` inspected and matching the C# proof
(all GLB props + hero visible, muted path, animated rigged hero with arms down / sword in hand). Editor/MCP proof (`logs/mcp_standard_tools.json`): 208 tools;
`get_project_info` → “Lumenwood Grove GD”, 4.8-stable; `play_scene`; `get_game_node_properties` before z=-8.0 →
`simulate_action move_forward` → z=-4.03; screenshot `user://mcp_play.png`; `stop_scene`.

## MCP, Blender-MCP and Mr. Mak Workspace (gap fixes)

- **Godot MCP Pro**: user-scoped server added via `claude mcp add --scope user godot-mcp-pro -- …`; `claude mcp list`
  → Connected; the `godot-mcp-pro` tools appeared in the client after reload (208 tools). Standalone stdio proof is in
  `logs/mcp_csharp_tools.json` / `logs/mcp_standard_tools.json` (`game_godot_mcp.py`, plus the project plugin installed
  by `install-mcp`). The older `mcp_play.png` screenshots were captured during that earlier proof before all assets were
  imported; they prove the tool calls, not the final art.
- **Blender MCP**: `mcp__blender__execute_blender_code` was run in the user's live Blender 5.2.1 LTS inside a temporary
  collection (user scene untouched): cleaned the Dewblob GLB to 2,000 tris / 0.8 m / 1 material / 0 vertices inside
  bounds mismatch, matching the script path (`logs/blender_mcp_cleanup.json`). The deterministic scripts remain the
  default; the MCP path is proven on one asset.
- **Mr. Mak Workspace (optional)**: cloned/copied into `tools/mr-mak-workspace`; `Setup.ps1 -Mode Check` passed,
  skill synced (376 files identical for Claude + Codex). `Setup.ps1 -Mode Desktop` was then executed and the Tauri
  desktop source build completed: `mrmak-workspace.exe` (3.5 MB) + NSIS installer `Mr. Mak Workspace_0.6.6_x64-setup.exe`
  (36.4 MB) (`logs/mr_mak_desktop_build.log`). The desktop GUI was not launched interactively.

## Still-open / honest limits (GodotGamePipeline)

- The proof game now plays the rigged/animated hero GLB (`hero_with_weapon_rigged.glb`) with live `AnimationPlayer`
  clips; the `Block` clip is a duplicate of `Idle` (stand-in) and the guard pose used for the fit check is synthetic.
  Only `HeavyAttack` still brings the long blade into body contact (max 9 contacts); all other clips report 0.
- `game_blender_lineup.py` was added and static-checked but not exercised in the proof run; the optional Blender-MCP
  hand-built terrain variant was not used (scripted slab with tuned vertex colours is the proof terrain).
- Only the cozy_forest_action preset was exercised end-to-end; the other two presets (`arena_wave`, `moonlit_exploration`)
  and the blank template pass schema/prompt validation only.
- Audio/music and export builds were out of scope like the reference pipeline.
- `Trellis2UpsampleStage` stays at 1024 (reference note: 1536 can hang large props).
