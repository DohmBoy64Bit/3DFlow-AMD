# 06 · Clean up in Blender

Turn the raw meshes in `props/raw/` (and `hero/raw/`) into clean, game-ready GLBs for Godot 4.8. Read `game-design.md`
and `game_template.json` for each asset's real-world size (`size_m`), collision type and target triangles, and
`props/raw/README.md` for the repairs.

## Default path: deterministic repo scripts (proven)

Run the module's Blender cleanup script for every asset (it opens Blender in the background through the configured
Blender executable and writes the game-ready GLB plus a `.blend` and a metrics JSON):

```powershell
python scripts/run_game_pipeline.py --project . --only cleanup
# or one asset:
blender --background --factory-startup --python scripts/game_blender_cleanup.py -- `
  --glb props/raw/01_dewblob.glb --template game_template.json --asset 01_dewblob `
  --out-glb game/assets/props/Dewblob.glb --out-blend props/blend/01_dewblob.blend --metrics props/blend/01_dewblob_metrics.json
```

What the script does for every prop (same checks you would do by hand):
- Units in metres; scale to the template's `size_m`; origin at the bottom centre on the ground (Z = 0); front facing
  Blender −Y so it faces +Z in Godot; all transforms applied; normals facing out.
- Remove floating fragments and hidden inner faces; keep UVs and textures; only decimate if the asset is over its
  `target_tris` budget.
- One material per asset, named `<asset>_mat`, high roughness, non-metallic; export base colour/normal/metal-rough
  textures to GLB.
- Static props get a simple separate collision object with the suffix `-colonly` (Godot's GLB importer turns it into a
  StaticBody3D collision): `box` for buildings/huts/fence panels, `convex_hull` for rocks, `cylinder_trunk` for tree
  trunks only. Monsters, pickups and bosses get **no** collision (`none`).
- Write metrics: input/output triangle counts, pieces, bounding box, scale factor, collision type and node names.

Terrain: run `python scripts/game_blender_terrain.py --template game_template.json --out-glb game/assets/level/terrain.glb`
(or `python scripts/run_game_pipeline.py --project . --only terrain`). It builds the gently bevelled slab from the
template's `terrain` block (broad grass/dirt-path colour regions via vertex colours, no grass cards) plus a `-colonly`
collision for the walkable top.

Line-up check: `python scripts/run_game_pipeline.py --project . --only lineup` renders all cleaned props next to a
1.8 m reference box. Look at it and fix any scale, facing or floating problem. Write `props/README.md` with size,
triangles, pieces and collision per asset.

## Optional path: interactive Blender MCP window

If your AI client has a Blender MCP server connected to an open Blender window and the user prefers to watch the work,
do the same steps interactively through Blender MCP — one asset at a time: import, frame in Material Preview, apply the
same scale/pivot/facing/collision/material rules above, show the before/after, export the same paths and write the same
metrics and `props/README.md`. The acceptance checks and outputs are identical to the script path; do not mix both on the
same asset without keeping the metrics consistent.

Deliver `game/assets/props/<name>.glb` (+ `-colonly` collision meshes inside), `game/assets/level/terrain.glb`,
`props/blend/`, `props/README.md` and the line-up render.
