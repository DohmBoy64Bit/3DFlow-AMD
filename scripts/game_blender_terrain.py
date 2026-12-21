"""Build the game terrain slab from a GodotGamePipeline template (stage 06 terrain script).

Usage:
  blender --background --factory-startup --python scripts/game_blender_terrain.py -- `
      --template <game_template.json> --out-glb <game/assets/level/terrain.glb> `
      [--out-blend <terrain.blend>] [--metrics <terrain_metrics.json>]

Creates a gently bevelled slab (width X, height Y, depth Z from template.terrain.size_m in Godot coordinates),
paints broad vertex-colour regions (ground, dirt path, darker edge) and adds a separate `Terrain-colonly` static
collision mesh for the walkable top. Colour space: vertex colours are authored directly as the linear values Blender
expects from sRGB hex colours (convert with srgb_to_linear) so Godot's GLB importer shows the intended tones.
"""
from __future__ import annotations

import bpy
import bmesh
import json
import math
import os
import sys
import time


def parse():
    argv = sys.argv[sys.argv.index("--") + 1:]
    o = {}
    i = 0
    while i < len(argv):
        if argv[i].startswith("--") and i + 1 < len(argv):
            o[argv[i][2:].replace("-", "_")] = argv[i + 1]; i += 2
        else:
            i += 1
    for req in ("template", "out_glb"):
        if req not in o:
            raise SystemExit(f"missing --{req}")
    return o


def srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_rgba_linear(h: str):
    h = h.lstrip("#")
    return tuple(srgb_to_linear(int(h[i:i + 2], 16) / 255.0) for i in (0, 2, 4)) + (1.0,)


def mix(a, b, t):
    t = max(0.0, min(1.0, t))
    return tuple(a[i] * (1 - t) + b[i] * t for i in range(4))


def dist_point_segment(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    if L2 <= 1e-12:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def main():
    o = parse(); t0 = time.time()
    template = json.loads(open(o["template"], encoding="utf-8").read())
    ter = template["terrain"]
    W, H, D = (float(x) for x in ter["size_m"])  # Godot [width X, height Y, depth Z]
    # Blender: X = Godot X, Y = -Godot Z, Z = Godot Y; path coordinates are Godot [x, y, z]
    path = ter.get("path", {})
    s = path.get("start_m", [0, 0, -D * 0.4]); e = path.get("end_m", [0, 0, D * 0.3])
    ax, ay = float(s[0]), -float(s[2]); bx, by = float(e[0]), -float(e[2])
    pwidth = float(path.get("width_m", 3.0))
    ground = hex_rgba_linear(ter.get("ground_color", "#6f9a4a"))
    edge = hex_rgba_linear(ter.get("edge_color", "#4c6f35"))
    pcol = hex_rgba_linear(path.get("color", "#b58a5a"))
    bevel = float(ter.get("bevel_m", 0.15))
    seg = 64
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bm = bmesh.new()
    half_x, half_y = W * 0.5, D * 0.5
    grid = []
    for j in range(seg + 1):
        row = []
        for i in range(seg + 1):
            x = -half_x + W * i / seg; y = -half_y + D * j / seg
            row.append(bm.verts.new((x, y, H)))
        grid.append(row)
    for j in range(seg):
        for i in range(seg):
            bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
    bm.normal_update()
    for f in bm.faces:
        if f.normal.z < 0:
            f.normal_flip()
    me = bpy.data.meshes.new("TerrainMesh"); bm.to_mesh(me); bm.free()
    obj = bpy.data.objects.new("Terrain", me); bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj; obj.select_set(True)
    # solidify downward + bevel edges (gentle slab)
    sol = obj.modifiers.new("Solidify", 'SOLIDIFY'); sol.thickness = H; sol.offset = -1.0
    bpy.ops.object.modifier_apply(modifier=sol.name)
    if bevel > 0:
        bev = obj.modifiers.new("Bevel", 'BEVEL'); bev.width = bevel; bev.segments = 2; bev.limit_method = 'ANGLE'; bev.angle_limit = math.radians(40)
        bpy.ops.object.modifier_apply(modifier=bev.name)
    me = obj.data
    # vertex colours (domain CORNER, attribute "Col") : ground / path / edge regions
    # FLOAT_COLOR stores linear values; glTF COLOR_0 is linear and Godot multiplies vertex colour in linear space,
    # so no sRGB round-trip brightens the terrain (BYTE_COLOR caused the washed-out orange path).
    col_attr = me.color_attributes.new(name="Col", type='FLOAT_COLOR', domain='CORNER')
    loops_v = {li: me.loops[li].vertex_index for li in range(len(me.loops))}
    for poly in me.polygons:
        for li in poly.loop_indices:
            co = me.vertices[loops_v[li]].co
            # normalised distance to path and to slab edge
            dpath = dist_point_segment(co.x, co.y, ax, ay, bx, by)
            tpath = 1.0 - max(0.0, min(1.0, (dpath - pwidth * 0.35) / max(pwidth * 0.35, 1e-6)))
            # edge darkening within 2.2 m of the boundary
            dedge = min(half_x - abs(co.x), half_y - abs(co.y))
            tedge = 1.0 - max(0.0, min(1.0, dedge / 2.2))
            c = mix(ground, edge, tedge * 0.85)
            c = mix(c, pcol, tpath)
            # side/bottom faces darker for clean silhouette
            if co.z < H - 1e-4:
                c = mix(c, edge, 0.35)
            col_attr.data[li].color = c
    mat = bpy.data.materials.new("terrain_mat"); mat.use_nodes = True
    nt = mat.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial"); bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    attr = nt.nodes.new("ShaderNodeVertexColor"); attr.layer_name = "Col"
    nt.links.new(attr.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.92; bsdf.inputs["Metallic"].default_value = 0.0
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    me.materials.append(mat)
    # collision box (walkable slab), named -colonly
    col = None
    if ter.get("collision", True):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, H * 0.5))
        col = bpy.context.view_layer.objects.active; col.name = "Terrain-colonly"; col.data.name = "Terrain-colonly"
        col.scale = (W, D, H); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    out_glb = os.path.abspath(o["out_glb"]); os.makedirs(os.path.dirname(out_glb), exist_ok=True)
    if o.get("out_blend"):
        os.makedirs(os.path.dirname(os.path.abspath(o["out_blend"])), exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(o["out_blend"]))
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=out_glb, export_format='GLB', use_selection=True, export_apply=True,
                              export_yup=True, export_vertex_color='MATERIAL', export_all_vertex_colors=True)
    tris = sum(max(1, len(p.vertices) - 2) for p in obj.data.polygons)
    metrics = {"terrain_type": ter.get("type"), "size_m": ter["size_m"], "bevel_m": bevel, "ground_color": ter.get("ground_color"),
               "edge_color": ter.get("edge_color"), "path": ter.get("path"), "vertices": len(obj.data.vertices), "triangles": tris,
               "material": mat.name, "color_attribute": "Col", "collision_object": col.name if col else None,
               "out_glb": out_glb, "seconds": round(time.time() - t0, 2)}
    mp = os.path.abspath(o["metrics"]) if o.get("metrics") else os.path.splitext(out_glb)[0] + "_metrics.json"
    with open(mp, "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=1)
    print("TERRAINSTATS", json.dumps(metrics))


if __name__ == "__main__":
    main()
