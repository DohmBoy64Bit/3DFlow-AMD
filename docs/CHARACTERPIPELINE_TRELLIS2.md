# CharacterPipeline-Trellis2 — TRELLIS.2 image-to-3D module

`workflows/CharacterPipeline-Trellis2/` + `scripts/run_pipeline_trellis2.py` is a second character pipeline next to
`CharacterPipeline`. Stages 1–2 and 4–10 are the **same proven graphs** (mirrored into the module so it is self-contained);
stage 3 is replaced by **TRELLIS.2**, run through the **native ComfyUI v0.49.0 core nodes** with the public
`Comfy-Org/TRELLIS.2` INT8-convrot weights. No custom TRELLIS.2 node pack, no custom ROCm wheels and no pip installs are
needed — the same `comfy_kitchen` int8 path that runs Qwen / FLUX.2 klein also runs `trellis_2_int8_convrot.safetensors`.

Two independent options:

| Option | CLI flag | Config (`trellis2.*`) | What it does |
|---|---|---|---|
| Shape detail | `--trellis-mode coarse` | `"mode": "coarse"` | Structure stage → **512** shape stage only; no upsample cascade. Fastest, coarser silhouette/detail. |
| Shape detail | `--trellis-mode full` *(default)* | `"mode": "full"` | Structure stage → 512 shape stage → **`Trellis2UpsampleStage` cascade to 1024** → shape decode. |
| Texture backend | `--texture builtin` | `"texture": "builtin"` | **TRELLIS.2 built-in painter** at stage 03: texture slat → voxel colours → `UnwrapMesh` (pec, 2048) → `BakeTextureFromVoxel` 2048 → textured GLB. The UltraTex pass is skipped. |
| Texture backend | `--texture ultratex` *(default)* | `"texture": "ultratex"` | Stage 03 saves the **mesh only**; the established `07_texture` **UltraTex** pass textures the UV-unwrapped high-poly mesh. `"ultratex_variant": "modular"` optionally switches to the 07b UltraTex Modular graph (needs `setup.py --only ultratex_modular`). |

That gives four stage-03 graphs (all API + laid-out UI + layout spec in the module):

| Workflow | Mode | Texture | Stage-03 graph outputs |
|---|---|---|---|
| `03a_trellis2_coarse_mesh` | coarse | ultratex | mesh only (`700k` tris) |
| `03b_trellis2_full_mesh` | full | ultratex | mesh only (`700k` tris) |
| `03c_trellis2_coarse_builtin_paint` | coarse | builtin | mesh only + textured GLB (base colour / metallic / roughness 2048) |
| `03d_trellis2_full_builtin_paint` | full | builtin | mesh only + textured GLB (base colour / metallic / roughness 2048) |

## How it differs from Local3D's TRELLIS2 instance and from the reference repos

Local3D was used **as a reference only**, not as a source of truth, and nothing here is a 1:1 copy of it:

- Local3D's `01-TRELLIS2-ROCM10` instance used ComfyUI v0.48, a third-party wrapper node
  (`rx290/ComfyUI-Trellis2-AMD`), bundled custom ROCm wheels, FP8 weights, and workarounds for a missing profiler stub.
  This module uses **ComfyUI v0.49.0 core** `Trellis2*`/`VaeDecode*Trellis*` nodes + **`Comfy-Org/TRELLIS.2` int8_convrot**
  weights, installed into the existing repo venv by `setup.py --only trellis2` — no extra nodes, wheels or stubs.
- The stage-3 graph structure follows the official ComfyUI TRELLIS.2 template's canonical chain (structure 12 steps
  cfg 7.5 `CFGOverride 1.0 @0.667–1.0` + `RescaleCFG 0.7` + `ModelSamplingSD3 shift 5`; shape 20 steps cfg 7.5
  `CFGOverride 1.0 @0.769–1.0` + `RescaleCFG 0.5`; upsample 12 steps euler/simple at **1024** — a more VRAM-friendly
  cascade than 1536; texture 12 steps cfg 1.0 on the raw UNet). Remesh 768 / solid, Decimate 700k midpoint, smooth
  normals 180°, UnwrapMesh pec/2048, voxel bake 2048 are the template's defaults.
- The module wiring (which stages are mirrored, the four option graphs, `cp_trellis2_input.png` naming, module output
  folder `trellis2/`, the runner, manifest, layout specs, docs and proof artefacts) is this repository's own.
- Reference repositories noted during research (not copied, not required at runtime):
  [TwelveNights/ComfyUI-3D-rocm](https://github.com/TwelveNights/ComfyUI-3D-rocm) (native `trellis2-int8` example graph),
  [Xipong/ComfyUI-Trellis2-AMD-3DMultiView](https://github.com/Xipong/ComfyUI-Trellis2-AMD-3DMultiView) (AMD TRELLIS.2 wrapper),
  [TwelveNights/ComfyUI-nunchaku-rocm](https://github.com/TwelveNights/ComfyUI-nunchaku-rocm) (quantised ROCm nodes).

## Install / setup

TRELLIS.2 models are an optional pack (~8.5 GB, downloaded one file at a time):

```powershell
python setup.py --only trellis2
```

| Destination (`comfyui/models/`) | Source (`Comfy-Org/TRELLIS.2`) | Size |
|---|---|---|
| `diffusion_models/trellis_2_int8_convrot.safetensors` | `diffusion_models/trellis_2_int8_convrot.safetensors` | 5.25 GB |
| `clip_vision/dino_v3_vit_l.safetensors` | `clip_vision/dino_v3_vit_l.safetensors` | 1.21 GB |
| `vae/trellis_2_shape_vae_bf16.safetensors` | `vae/trellis_2_shape_vae_bf16.safetensors` | 1.10 GB |
| `vae/trellis_2_texture_vae_bf16.safetensors` | `vae/trellis_2_texture_vae_bf16.safetensors` | 0.95 GB |

The shared stages use the normal CharacterPipeline models (Qwen 2.1, Qwen-Edit-2511, UltraTex/FLUX.2 klein, BiRefNet
`background_removal/birefnet.safetensors`, LODTailor, SkinTokens, …). The runner pre-flights these four files and stops
with a pointer to `setup.py --only trellis2` if any are missing.

## Quick start

```powershell
python scripts/check.py --no-models         # static: compiles, JSON, generators, API/UI/layout consistency
python scripts/serve.py start               # ComfyUI v0.49.0 on port 8188

# default: full (512->1024) shape + UltraTex texturing, all stages concept -> finalize
venv\Scripts\python.exe -I scripts\run_pipeline_trellis2.py

# option matrix examples
venv\Scripts\python.exe -I scripts\run_pipeline_trellis2.py --trellis-mode coarse --texture builtin
venv\Scripts\python.exe -I scripts\run_pipeline_trellis2.py --trellis-mode full   --texture ultratex
venv\Scripts\python.exe -I scripts\run_pipeline_trellis2.py --trellis-mode coarse --texture ultratex
venv\Scripts\python.exe -I scripts\run_pipeline_trellis2.py --trellis-mode full   --texture builtin

# partial / separate experiment folder (nothing overwritten; logs under logs/trellis2/<slug>/)
venv\Scripts\python.exe -I scripts\run_pipeline_trellis2.py --trellis-mode full --texture builtin `
    --output-dir trellis2_myrun --only trellis2,cleanup,retopo,uv,texture,bake,rig,animation,finalize
```

The runner accepts the same common flags as `run_pipeline.py`: `--only`, `--from`, `--to`, `--retopo quadriflow|lato2`,
`--lowpoly`, `--no-previews`, `--no-server`, `--keep-server`, `--restart-between-steps`, `--negative/--cfg`,
`--views-negative/--views-cfg`, `--port`, `--config`; plus `--output-dir`, `--character`, `--trellis-mode`, `--texture`.
Defaults can be stored in `config.local.json` under the `trellis2` block (see `config.example.json`).

## Running the graphs by hand (ComfyUI editor)

1. Copy the input image into `comfyui/input/cp_trellis2_input.png` (the front A-pose image; the graph crops it to a
   1024² black square around the BiRefNet foreground mask, pad factor 1.1).
2. Open `workflows/CharacterPipeline-Trellis2/ui/03*.json` in ComfyUI (also copied to
   `comfyui/user/default/workflows/CharacterPipeline-Trellis2/` once laid out) and queue it, or submit the API JSON:
   `venv\Scripts\python.exe -I scripts\comfy_run.py workflows\CharacterPipeline-Trellis2\api\03d_trellis2_full_builtin_paint.json --validate`
3. Outputs land in `comfyui/output/trellis2/03_trellis2/` (`mesh_*.glb`, plus `textured_*.glb` for 03c/03d).
   Rename/copy the mesh to `cp_refined.glb` for `04_cleanup`, the textured GLB to `cp_textured.glb` for `08a_bake`
   when using the built-in painter, and continue with the shared stages as in `HUMAN_GUIDE.md`.

## What each stage does

| Stage | Graph / script | Notes |
|---|---|---|
| 1 Concept | `01_concept` | Identical to CharacterPipeline (Qwen Image 2.1). |
| 2 Turnaround | `02a_front_apose`, `02b_turnaround_views` | Identical (A-pose edit + 4 × 2511 views). The UltraTex path uses the views as colour references; the built-in painter needs only the A-pose front. |
| 3 TRELLIS.2 | `03a`–`03d` | BiRefNet mask (`RemoveBackground` @1024) → `ImageCropToMask` 1024² black → `Trellis2Conditioning` (DINOv3 ViT-L). Structure (12 steps) → Shape 512 (20 steps) → optional Upsample cascade (12 steps, euler/simple, target 1024) → `VaeDecodeShapeTrellis` → `RemeshMesh` (res 768, solid sign mode fill 20, band 1.0, smooth 20, drop small comps 0.01) → `DecimateMesh` (700,000, midpoint) → `MeshSmoothNormals` (180°) → `SaveGLB`. Built-in painter variants add `Trellis2TextureStage` + KSampler 12 steps cfg 1.0 (seed 43, euler/normal) on the raw UNet → `VaeDecodeTextureTrellis` (texture VAE, shape_subdivides) → `UnwrapMesh` (pec, 2048, weld 0.0002) → `BakeTextureFromVoxel` (2048) → `ApplyTextureToMesh` (base colour/metallic/roughness) → `SaveGLB`. |
| 4 Cleanup | `04_cleanup` + `cleanup_islands.py` | Unchanged chain (MeshQuad Reconstruct res 512 → WTiVo 512/512 → LODTailor Trimmer 300k → 0.5% floater/manifold clean). Input is the TRELLIS.2 mesh (700k) via `cp_refined.glb`. Removes TRELLIS.2's non-watertight islands and yields a closed 300k mesh. |
| 5 Retopo | `blender_quadriflow.py` (default), `05a_retopo_lato2` (optional) | Unchanged. QuadriFlow 4,400 target quads; LATO.2 variant available (quality issue documented in `PROOF.md`). |
| 6 UVs | `blender_uv_chart.py` | Directional charting for low-poly and high-poly; exports material-less GLBs. After unpack it repairs inverted/zero-area UV faces (planar-projected islands, then repacks) so `uv_inverted_faces=0`, `uv_degenerate_faces=0`, `uv_faces_outside_0_1=0` on the TRELLIS.2 proof assets (`examples/proof_run_trellis2/uv_repair/`). |
| 7 Texture | `07_texture` (ultratex) **or** stage 03 textured GLB (builtin) | UltraTex: identical graph (extra views ON albedo, clean MR conditioning, 4096 bake) using `06_uv/character_highpoly_uv.glb` + front/right/back/left views. Built-in: the UltraTex graph is **not run**; the runner copies `03_trellis2/character_trellis2_textured.glb` to `07_texture/character_highpoly_textured.glb` and stages it for Stage 8. |
| 8 Bake | `08a_bake`, `blender_bake_ao.py`, `pbr_postpass.py`, `08b_assemble` | Unchanged: BakeForger high→low, Cycles AO, dielectric PBR post-pass + GLB material guard, map sheet, assemble. High-poly is either the UltraTex-textured 300k mesh or the built-in-painted 700k TRELLIS.2 UV mesh. |
| 9 Rig | `09_rig` | Unchanged SkinTokens rig. |
| 10 Animation / finalize | `blender_animate.py`, `blender_anim_proof.py`, `contact_sheets.py` | Unchanged 10 clips + proof frames; finalize copies deliverables to `<output_dir>/final/`. |

## Outputs

Everything is written under `<output_dir>/` (default `trellis2/`, git-ignored; `--output-dir` or `trellis2.output_dir`):

```
trellis2/
  01_concept/concept.png                     02_turnaround/{front_apose,back,right_side,three_quarter,left_side,context_sheet}.png
  03_trellis2/character_trellis2_mesh.glb    (always; the cleanup input)
  03_trellis2/character_trellis2_textured.glb (builtin texture option only)
  04_cleanup/character_clean_300k.glb        05_retopo/character_lowpoly_{quadriflow,lato2}.glb
  06_uv/character_{lowpoly,highpoly}_uv.glb  07_texture/character_highpoly_textured.glb (+ UltraTex PNGs/views sheet on the ultratex path)
  08_bake/{bake_*.png,cycles_ao_ao.png,maps_sheet.png,character_final_textured_lowpoly.glb,pbr_postpass_report.json,pbr_glb_report.json}
  09_rig/character_rigged.glb                10_animation/<character>{,_clips.json,_animation.blend}
  previews/…                                 final/<character>_{animated.glb,clips.json,rigged_textured.glb,trellis2_mesh.glb[,trellis2_textured_highpoly.glb]}
```

Logs and the machine-readable run record go to `logs/trellis2/pipeline_run.json` (for a custom `--output-dir x/y`,
`logs/trellis2/x__y/pipeline_run.json`).

## AMD notes

- int8_convrot TRELLIS.2 weights load through the normal `UNETLoader` / `comfy_kitchen` path; no CUDA-only sparse
  attention, nunchaku or custom kernels are involved.
- One heavy GPU job at a time. All four TRELLIS.2 stage-3 graphs ran on the 16 GB RX 7800 XT (~1–4 minutes each); the
  UltraTex / BakeForger stages keep their existing memory profile. ComfyUI's allocator reserves most of the card while
  a graph is sampling, so restart the server between heavy graphs when the desktop also uses VRAM
  (`--restart-between-steps`).
- `Trellis2UpsampleStage` is set to **1024** (not 1536) to stay comfortably inside 16 GB VRAM on the cascade.

## Proof

Per-variant timings, tri counts, cleanup/bake/rig/animation metrics and preview renders are in
[`PROOF.md`](PROOF.md) § *CharacterPipeline-Trellis2 module* and the small artefacts in
[`examples/proof_run_trellis2/`](../examples/proof_run_trellis2/).
