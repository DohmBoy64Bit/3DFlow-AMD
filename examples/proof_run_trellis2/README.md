# Proof-run artefacts — CharacterPipeline-Trellis2 module (small, tracked)

These are the small, reviewable artefacts of the CharacterPipeline-Trellis2 module proof described in
[`docs/PROOF.md`](../../docs/PROOF.md) § *CharacterPipeline-Trellis2 module*. They were produced in a separate evaluation
clone of this repository (fresh `venv/`, fresh ComfyUI v0.49.0, fresh custom-node clones, config) on an **AMD Radeon
RX 7800 XT 16 GB (ROCm 10.2)**, Windows 11, Ryzen 5 7600, 32 GB RAM, Blender 5.2.1. The four `Comfy-Org/TRELLIS.2`
int8_convrot models were downloaded sequentially from Hugging Face and hardlinked into the eval runtime's
`comfyui/models/`; no custom TRELLIS.2 node pack or wheels were used — the graphs use ComfyUI 0.49 core nodes.

Large outputs (GLBs, baked PNG textures, `.blend`, venv, models) are not tracked. The eval clone's logs are copied here
for evidence; anything not listed below (e.g. `anim_frames/`, `*.blend`) stayed in the runtime.

## Provenance of these files

1. **Input**: the earlier proven CharacterPipeline Cinder Warden front A-pose image, staged as
   `comfyui/input/cp_trellis2_input.png` (BiRefNet mask → 1024² black-padded crop inside every 03* graph).
2. **Standalone stage-3 runs** (`scripts/comfy_run.py`): `03a_trellis2_coarse_mesh` 66.6 s, `03b_trellis2_full_mesh`
   119.0 s, `03c_trellis2_coarse_builtin_paint` 86.8 s, `03d_trellis2_full_builtin_paint` 189.7 s.
3. **Option-matrix runs** (`scripts/run_pipeline_trellis2.py --trellis-mode <coarse|full> --texture <ultratex|builtin>
   --output-dir trellis2_runs/<run> --only trellis2,cleanup,retopo,uv,texture,bake,rig,animation,finalize --retopo quadriflow
   --lowpoly quadriflow`), each from stage 03 to finalize:

| Folder | trellis-mode | texture | Workflow | Total | Final animated GLB |
|---|---|---|---|---|---|
| `full_ultratex/` | full (512→1024) | UltraTex (`07_texture`) | `03b_trellis2_full_mesh` | 700.0 s | 28.09 MB, 7,810 tris |
| `full_builtin/` | full (512→1024) | built-in painter (stage 03) | `03d_trellis2_full_builtin_paint` | 511.4 s | 25.15 MB, 8,242 tris |
| `coarse_ultratex/` | coarse (512) | UltraTex (`07_texture`) | `03a_trellis2_coarse_mesh` | 633.2 s | 27.52 MB, 8,632 tris |
| `coarse_builtin/` | coarse (512) | built-in painter (stage 03) | `03c_trellis2_coarse_builtin_paint` | 434.4 s | 24.25 MB, 8,538 tris |

The matrix runs skipped the module's `concept`/`turnaround` steps (mirrored byte-identical CharacterPipeline graphs) and
seeded the proven A-pose/views into `<output>/02_turnaround/`. Every run completed with exit 0 and the Stage 8
`pbr_postpass.py --glb` guard reported `ok=true`.

## Layout

```
previews/ui_previews/03{a,b,c,d}_*.png    laid-out UI screenshots of the four new TRELLIS.2 graphs
                                          (overlaps=0, outside=0, titleOverflow=0)
<run>/
  previews/
    stage3_trellis2_{front,three_quarter,back}.png                  clay render of the TRELLIS.2 mesh (full runs also back)
    stage3_trellis2_textured_{front,three_quarter}.png             built-in painter output (builtin runs)
    stage7_highpoly_textured_{front,three_quarter,back}.png       textured high-poly render, materials kept (full runs)
    stage7_views_sheet.png                                         UltraTex 6 albedo views (ultratex runs; 07_texture/views_sheet.png)
    stage8_maps_sheet.png                                          final Stage 8 maps + Cycles AO (base colour, normal,
                                                                   roughness, metallic, AO; 3×2 labelled sheet)
    final_textured_{front,three_quarter,back}.png                  textured low-poly before rig (AgX +0.9 EV)
    final_rigged_{front,three_quarter,back}.png                    rigged textured character (full runs)
    anim_sheet1..3.png                                             36 animation proof frames of the 10 clips (full runs)
    uv_low_checker_{front,three_quarter,back}.png                  UV checker renders of the low-poly
  stats/
    pipeline_run.json                                              runner record: module options, per-stage seconds + metrics
    04_cleanup_metrics.json                                        faces / components / watertight / Euler of the 300k clean mesh
    05_retopo_quadriflow.json                                      QuadriFlow result (quads, tris, boundary edges)
    06_uv_low_metrics.json / 06_uv_high_metrics.json               UV islands, coverage, inverted faces, outside faces
    08_bake_pbr_postpass_report.json / 08_bake_pbr_glb_report.json PBR clean-up + GLB material guard (factors 1.0, ORM stats)
    08_bakeforger_result.json                                      BakeForger result
    10_animation_clips.json                                        10 clips, ground speed, Walk/Run foot slide (0.0 / 0.0 cm/s)
    preview_stage3_stats.json / preview_final_textured_stats.json / preview_final_rigged_stats.json
  logs/
    console.log                                                    raw runner console output for this run
    cleanup_islands.log, retopo_quadriflow.log, uv_low.log, uv_high.log, bake_ao.log, pbr_postpass.log,
    pbr_glb_check.log, maps_sheet.log, views_sheet.log, preview_*.log, animation.log,
    animation_proof.log, contact_sheets.log                        stage logs from the runner
logs/check_live.txt                                               eval-clone `check.py --live` output: static checks OK,
                                                                  live check done (only unrelated expected messages: LATO.2
                                                                  weights absent in the reuse setup, optional UTX* nodes)
uv_repair/
  uv_repair_metrics.json                                          before/after UV metrics for all four runs (low + high)
  previews/uv_low_checker_{front,three_quarter,back}.png          low-poly UV checker renders after the repair pass
  previews/regression_stage7_highpoly_textured_front.png          UltraTex re-run on the repaired UVs
  previews/regression_stage8_maps_sheet.png                       Stage 8 bake re-run on the repaired UVs
  regression_pipeline_run.json, regression_pbr_glb_report.json    uv -> texture -> bake -> rig regression run (ok=true)
```

## Key facts (details and caveats in `docs/PROOF.md`)

- Stage-3 graphs: coarse ~67–105 s, full ~119–247 s; meshes decimate to ~699.6k tris (`DecimateMesh 700000`); built-in
  painter adds a textured GLB (24–25 MB) with 2048² base colour/metallic/roughness baked from voxel colours.
- Cleanup turns every TRELLIS.2 mesh into one watertight component of ~300k faces; QuadriFlow gives 7.8–8.6k tris
  (12/14 boundary edges on the two full runs, 0 on coarse). UV charting: 85–102 low islands, 54.5–56.6% coverage,
  0–14 inverted low faces (the low-poly target is 0 inverted; see gaps in `docs/PROOF.md`).
- UltraTex runs take ~297–322 s in `07_texture` (50 MB high-poly GLB); built-in runs skip UltraTex and only copy/preview
  the stage-03 textured GLB (~21–23 s). Built-in painter PBR maps are over-metallic; UltraTex gives cleaner material
  separation. Full mode keeps crisper geometry and the glowing chest core; coarse mode is faster and slightly blockier.
- Shared stages/UI are byte-identical to CharacterPipeline (SHA-256 equal for API and UI). The module proof did not re-run
  `01_concept` / `02a` / `02b` from scratch and did not execute the optional `lato2` retopo or `07b` modular graph inside
  this module (see honest gaps in `docs/PROOF.md`).
