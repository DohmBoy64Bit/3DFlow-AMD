# 05 · Generate the game assets with TRELLIS.2 + UltraTex

Generate the remaining game assets with the module's low-poly game workflow, using TRELLIS.2 for geometry and UltraTex
for colour/metal/roughness. Read `game-design.md` and `game_template.json` (`assets` list: image prompt, size in
metres, target triangle budget, collision type, animation, texture backend).

1. One asset at a time, in asset-id order. Use the accepted concept image as the workflow input
   (`comfyui/input/cp_asset_input.png`, square 1024 × 1024; reject or re-crop non-square images). The runner does this
   for you:
   ```powershell
   python scripts/run_game_pipeline.py --project . --only assets --asset 01_dewblob
   # or all remaining assets serially (one ComfyUI job at a time):
   python scripts/run_game_pipeline.py --project . --only assets --texture default
   ```
   Select the workflow by the asset's `texture_backend`: `core` → `03_lowpoly_asset_trellis2_core.json`,
   `modular` → `03b_lowpoly_asset_trellis2_modular.json`, `default` → `pipeline.texture_backend`.
2. Before queueing, verify the input is square and the workflow's `Trellis2UpsampleStage` target is 1024 (higher values
   can hang on large props). Patch the low-poly trimmer's `target_tris` to the asset's `target_tris`.
3. Save each raw mesh to `props/raw/NN_name.glb` (this is the workflow's final textured GLB), plus its preview renders
   from three views in `props/raw/`. The runner copies the final GLB, base colour/roughness/metallic/normal maps and
   view sheets for you.
4. Review every result: triangle count, number of pieces, holes/non-manifold edges, UVs, textures and renders from three
   views. The depth of the mesh must be at least 80% of its width; if it is a flat slab, say so. If a result is broken
   (holes, collapsed thin parts, missing texture), retry once changing a single setting and record what changed.
5. Write `props/raw/README.md` with a table: asset, workflow/backend, time, peak VRAM, triangles, pieces, depth/width
   ratio, verdict, and repairs needed in Blender. For the hero use the hero target triangles and `hero/raw/`.

Deliver `props/raw/NN_name.glb`, previews and `props/raw/README.md`. Do not skip a failed asset silently; list it.
