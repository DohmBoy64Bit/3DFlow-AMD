# 04 · Optimize the 3D workflow

Turn the selected concept images into game-ready low-poly 3D assets for Godot 4.8, testing every change yourself against
the template's budgets (`assets[].target_tris`, `hero.target_tris`, `hero.weapon.target_tris`, texture sizes and
`pipeline.texture_backend`).

The module already ships two adapted low-poly workflows (forked and tuned for this AMD/ROCm PC from PixelArtistry's
Kimi game-asset workflow):

- `03_lowpoly_asset_trellis2_core.json` — TRELLIS.2 fast profile (12 structure / 12 shape / 8 upsample, 1024) →
  MeshQuad 1024 → WTiVo 1024 → LODTailor high cap 50k → low-poly trimmer → UnwrapMesh → normal-only BakeForger →
  **core UltraTex** pass (no extra downloads) → final textured GLB.
- `03b_lowpoly_asset_trellis2_modular.json` — same geometry/low-poly/normal bake → **UltraTex Modular** (optional pack:
  12 albedo + 6 MR views at 1024, 2048 surface bake) → final GLB.

Rules:
- Don't change the module workflows in the repository. If you need a different setting, save your own copy under
  `workflows/<agent>/` in the project and explain every change in a short table (setting, before, after, reason).
- Keep visual quality: UltraTex must stay the texturer (no TRELLIS texture slat painting in this path).
- Use the template's budgets: thin parts collapse below about 1,500 triangles, 2k for small pickups, 4k–6k for creatures
  and medium props, 10k for the boss/building, ~20k for the hero. As few separate pieces as possible, UVs, baked normal
  map and 1024 or 2048 colour/metal/rough maps, GLB output.

Method:
1. Baseline: run the unmodified core workflow once on a round organic asset (e.g. `concepts/01_*.png`) and once on a
   thin/structural asset (tree or fence) through `scripts/run_game_pipeline.py --project . --only assets --asset <id>`
   or `scripts/comfy_run.py`. Log time, peak VRAM if available, triangles, piece count and inspect a render.
2. Then at most six optimization runs, one changed variable at a time (trimmer target, relative voxel size, remesh/WTiVo
   resolution, texture resolution, view counts, steps). Compare uncached runs fairly (ComfyUI caches nodes).
3. For every run log: settings, time, peak VRAM, triangle count, piece count, texture backend, verdict and render path.
   Judge silhouette, holes, UVs, texture and normal details yourself.
4. Pick the best settings per asset type, explain every change, and write `asset_runs.md` in the project root (or
   `props/raw/README.md` if stage 5 is already done). Do not process all remaining assets yet unless the changes are
   purely settings recorded in the template/project notes.

Deliver a run table, the recommended settings and the updated project workflow copy (if any).
