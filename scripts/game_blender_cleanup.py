"""Game-asset Blender cleanup (stage 06, deterministic script path of GodotGamePipeline).

Usage:
  blender --background --factory-startup --python scripts/game_blender_cleanup.py -- `
      --glb <raw.glb> --template <game_template.json> --asset <asset_id|hero|hero_weapon> `
      --out-glb <game/assets/props/Name.glb> --out-blend <props/blend/asset.blend> --metrics <asset_metrics.json> `
      [--rotation-z-deg 0]

For each asset from the template it:
  * joins the mesh objects, scales uniformly to the template's real-world height (Godot Y -> Blender Z),
    puts the pivot at the bottom centre (Z = 0) and centres X/Y, applies all transforms, recalculates normals;
  * removes tiny floating fragments (< 1% of the largest component and > 4 faces) and reports them;
  * keeps one material named <asset>_mat (preserves textures; a neutral high-roughness material is added if none);
  * only decimates with a ratio modifier when the mesh is still over its template triangle budget;
  * creates a separate collision object named <asset>-colonly for props (box / convex_hull / cylinder_trunk; none for
    monsters, pickups and bosses) - Godot's GLB importer turns the suffix into a StaticBody3D collision;
  * saves the .blend, exports the GLB and writes a metrics JSON (sizes, triangles, pieces, collision, material).
"""
from __future__ import annotations

import bpy
import bmesh
import json
import math
import os
import sys
import time
from mathutils import Matrix, Vector


def parse():
    argv = sys.argv[sys.argv.index("--") + 1:]
    o = {"rotation_z_deg": 0.0}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a.startswith("--") and i + 1 < len(argv):
            key = a[2:].replace("-", "_")
            val = argv[i + 1]
            o[key] = float(val) if key == "rotation_z_deg" else val
            i += 2
        else:
            i += 1
    for req in ("glb", "template", "asset", "out_glb"):
        if req not in o:
            raise SystemExit(f"missing --{req.replace('_', '-')}")
    return o


def asset_spec(template: dict, asset_id: str) -> dict:
    if asset_id == "hero":
        h = template["hero"]
        return {"id": "hero", "name": h["name"], "kind": "hero", "size_m": h.get("size_m", [1.0, 1.2, 1.0]),
                "target_tris": h.get("target_tris", 20000), "collision": "none"}
    if asset_id in ("hero_weapon", "weapon"):
        w = template["hero"].get("weapon") or {}
        return {"id": "hero_weapon", "name": w.get("name", "hero_weapon"), "kind": "weapon", "size_m": w.get("size_m", [0.2, 1.0, 0.2]),
                "target_tris": w.get("target_tris", 1500), "collision": w.get("collision", "none")}
    for a in template.get("assets", []):
        if a["id"] == asset_id or a.get("name") == asset_id:
            return a
    raise SystemExit(f"asset '{asset_id}' not found in template assets or hero/hero_weapon")


def hex_rgb(h: str):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)) + (1.0,)


def tri_count(mesh):
    return sum(max(1, len(p.vertices) - 2) for p in mesh.polygons)


def connected_component_sizes(bm):
    seen = set()
    sizes = []
    for f in bm.faces:
        if f.index in seen:
            continue
        stack = [f]; seen.add(f.index); comp = []
        while stack:
            cur = stack.pop(); comp.append(cur)
            for e in cur.edges:
                for nf in e.link_faces:
                    if nf.index not in seen:
                        seen.add(nf.index); stack.append(nf)
        sizes.append(comp)
    return sizes


def import_glb(path):
    bpy.ops.import_scene.gltf(filepath=path)
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if not meshes:
        raise SystemExit(f"no mesh objects in {path}")
    bpy.ops.object.select_all(action='DESELECT')
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return obj


def mesh_bounds_world(obj):
    mn = Vector((1e18, 1e18, 1e18)); mx = Vector((-1e18, -1e18, -1e18))
    for c in obj.bound_box:
        w = obj.matrix_world @ Vector(c)
        for k in range(3):
            mn[k] = min(mn[k], w[k]); mx[k] = max(mx[k], w[k])
    return mn, mx


def ensure_single_material(obj, mat_name):
    me = obj.data
    mats = list(me.materials)
    tex_mats = [m for m in mats if m is not None]
    if tex_mats:
        # keep the first (textured) material, rename it, assign to every face
        m = tex_mats[0]
        m.name = mat_name
        me.materials.clear(); me.materials.append(m)
        for p in me.polygons:
            p.material_index = 0
        # stylised props stay mostly dielectric: only set factor defaults when no texture is attached
        if m.use_nodes:
            nt = m.node_tree
            bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bsdf is not None:
                has_metal = any(l.to_socket == bsdf.inputs.get("Metallic") for l in nt.links) if bsdf.inputs.get("Metallic") else False
                has_rough = any(l.to_socket == bsdf.inputs.get("Roughness") for l in nt.links) if bsdf.inputs.get("Roughness") else False
                if not has_metal and bsdf.inputs.get("Metallic"):
                    bsdf.inputs["Metallic"].default_value = 0.0
                if not has_rough and bsdf.inputs.get("Roughness"):
                    bsdf.inputs["Roughness"].default_value = 0.9
        return m.name, True
    m = bpy.data.materials.new(mat_name); m.use_nodes = True
    bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.55, 0.62, 0.35, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.9
        bsdf.inputs["Metallic"].default_value = 0.0
    me.materials.clear(); me.materials.append(m)
    for p in me.polygons:
        p.material_index = 0
    return m.name, False


def clean_fragments(obj, ratio=0.01, min_faces=4):
    me = obj.data
    bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table()
    comps = connected_component_sizes(bm)
    if len(comps) <= 1:
        bm.free(); return 0, len(comps)
    largest = max(len(c) for c in comps)
    cutoff = max(min_faces, int(round(largest * ratio)))
    kill = [f for c in comps if len(c) < cutoff for f in c]
    removed = len(comps) - sum(1 for c in comps if len(c) >= cutoff)
    if kill:
        bmesh.ops.delete(bm, geom=kill, context='FACES')
    bm.to_mesh(me); bm.free(); me.update()
    return removed, len(comps)


def decimate_to(obj, target_tris):
    n = tri_count(obj.data)
    if n <= target_tris:
        return False, n
    mod = obj.modifiers.new("GameBudgetDecimate", 'DECIMATE')
    mod.decimate_type = 'COLLAPSE'
    mod.ratio = max(0.05, min(1.0, target_tris / float(n)))
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=mod.name)
    return True, tri_count(obj.data)


def make_collision(obj, collision_type, name, dims, center):
    if collision_type == "none":
        return None
    col_name = f"{name}-colonly"
    if collision_type == "box":
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(center[0], center[1], dims[2] * 0.5))
        col = bpy.context.view_layer.objects.active
        col.name = col_name; col.data.name = col_name
        col.scale = Vector((dims[0], dims[1], dims[2]))
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        return col
    if collision_type == "convex_hull":
        copy = obj.copy(); copy.data = obj.data.copy(); copy.name = col_name; copy.data.name = col_name
        bpy.context.scene.collection.objects.link(copy)
        bpy.ops.object.select_all(action='DESELECT'); copy.select_set(True); bpy.context.view_layer.objects.active = copy
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        bm = bmesh.new(); bm.from_mesh(copy.data)
        bmesh.ops.convex_hull(bm, input=bm.verts, use_existing_faces=False)
        # delete interior geometry not part of the hull
        geom = [v for v in bm.verts if not v.link_faces]
        if geom:
            bmesh.ops.delete(bm, geom=geom, context='VERTS')
        bm.to_mesh(copy.data); bm.free(); copy.data.update()
        return copy
    if collision_type == "cylinder_trunk":
        r = max(0.05, min(dims[0], dims[1]) * 0.16)
        bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=r, depth=dims[2], location=(center[0], center[1], dims[2] * 0.5))
        col = bpy.context.view_layer.objects.active
        col.name = col_name; col.data.name = col_name
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        return col
    raise SystemExit(f"unknown collision type {collision_type}")


def main():
    o = parse(); t0 = time.time()
    template = json.loads(open(o["template"], encoding="utf-8").read())
    spec = asset_spec(template, o["asset"])
    name = str(spec.get("name", spec["id"])).replace(" ", "")
    out_glb = os.path.abspath(o["out_glb"]); out_blend = os.path.abspath(o["out_blend"]) if o.get("out_blend") else os.path.splitext(out_glb)[0] + ".blend"
    metrics_path = os.path.abspath(o["metrics"]) if o.get("metrics") else os.path.splitext(out_glb)[0] + "_metrics.json"
    os.makedirs(os.path.dirname(out_glb), exist_ok=True)
    if o.get("out_blend"):
        os.makedirs(os.path.dirname(out_blend), exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    obj = import_glb(o["glb"])
    input_tris = tri_count(obj.data)
    if abs(o["rotation_z_deg"]) > 1e-6:
        obj.rotation_euler[2] += math.radians(o["rotation_z_deg"])
        bpy.ops.object.select_all(action='DESELECT'); obj.select_set(True); bpy.context.view_layer.objects.active = obj
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    # scale to real-world size from template (size_m is Godot [width X, height Y, depth Z] -> Blender [X, Z(depth->Y), Y(height->Z)])
    mn, mx = mesh_bounds_world(obj)
    dims = mx - mn
    target = spec.get("size_m", [1.0, 1.0, 1.0])
    t_blender = (float(target[0]), float(target[2]), float(target[1]))
    if spec.get("kind") == "weapon":
        # weapons are modelled lying along their longest axis: scale by their longest dimension to the largest target
        scale = max(target) / max(max(dims), 1e-9)
    else:
        ref_axis = 2 if t_blender[2] > 0 else 0
        scale = t_blender[ref_axis] / max(dims[ref_axis], 1e-9)
    obj.scale = (scale, scale, scale)
    bpy.ops.object.select_all(action='DESELECT'); obj.select_set(True); bpy.context.view_layer.objects.active = obj
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    # pivot bottom centre
    mn, mx = mesh_bounds_world(obj)
    obj.location.x -= (mn.x + mx.x) * 0.5
    obj.location.y -= (mn.y + mx.y) * 0.5
    obj.location.z -= mn.z
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    mn, mx = mesh_bounds_world(obj)
    out_dims = (mx.x - mn.x, mx.y - mn.y, mx.z - mn.z)
    # normals + floating fragments
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode='OBJECT')
    removed_fragments, components_before = clean_fragments(obj)
    mat_name, had_textures = ensure_single_material(obj, f"{spec['id']}_mat")
    decimated, final_tris = decimate_to(obj, int(spec.get("target_tris", 4000)))
    # collision helper (separate -colonly object)
    col_obj = make_collision(obj, spec.get("collision", "none"), name, out_dims, (0.0, 0.0, 0.0))
    bpy.ops.wm.save_as_mainfile(filepath=out_blend)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=out_glb, export_format='GLB', use_selection=True, export_apply=True, export_yup=True)
    metrics = {
        "asset": spec["id"], "name": name, "kind": spec.get("kind"), "input_glb": os.path.abspath(o["glb"]),
        "out_glb": out_glb, "out_blend": out_blend, "input_tris": input_tris, "output_tris": final_tris,
        "target_tris": spec.get("target_tris"), "decimated": decimated, "scale_factor": round(scale, 5),
        "target_size_m_godot_xyz": target, "output_size_m_godot_xyz": [round(out_dims[0], 4), round(out_dims[2], 4), round(out_dims[1], 4)],
        "components_before": components_before, "floating_fragments_removed": removed_fragments,
        "material": mat_name, "had_textures": had_textures, "collision": spec.get("collision", "none"),
        "collision_object": col_obj.name if col_obj else None,
        "collision_tris": tri_count(col_obj.data) if col_obj else 0,
        "origin": "bottom centre (Z=0, Blender Z-up), front -Y -> +Z in Godot", "seconds": round(time.time() - t0, 2),
    }
    os.makedirs(os.path.dirname(metrics_path), exist_ok=True)
    with open(metrics_path, "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=1)
    print("CLEANUPSTATS", json.dumps(metrics))


if __name__ == "__main__":
    main()
