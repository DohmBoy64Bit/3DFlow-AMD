"""Blender QuadriFlow retopology fallback (article benchmarked QuadriFlow: 12.2% bend-test volume loss vs LATO.2 10.2%).

Usage: blender --background --factory-startup --python blender_quadriflow.py -- <in.glb|obj> <out_prefix> [--quads 4400] [--seed 0]
Outputs <out_prefix>_quadriflow.glb + .blend, prints stats JSON. ~quads*2 triangles.
"""
import bpy, bmesh, sys, os, json, time

def parse():
    argv = sys.argv[sys.argv.index("--") + 1:]
    o = {"inp": argv[0], "prefix": argv[1], "faces": 4400, "seed": 0}
    i = 2
    while i < len(argv):
        if argv[i] == "--faces": o["faces"] = int(argv[i+1]); i += 2
        elif argv[i] == "--seed": o["seed"] = int(argv[i+1]); i += 2
        else: i += 1
    return o

def stats(me):
    e = {}
    bm = bmesh.new(); bm.from_mesh(me)
    boundary = sum(1 for x in bm.edges if len(x.link_faces) == 1)
    nonman = sum(1 for x in bm.edges if len(x.link_faces) > 2)
    quads = sum(1 for f in bm.faces if len(f.verts) == 4)
    tris = sum(1 for f in bm.faces if len(f.verts) == 3)
    ngons = len(bm.faces) - quads - tris
    tris_total = sum(max(1, len(f.verts) - 2) for f in bm.faces)
    r = {"verts": len(bm.verts), "faces": len(bm.faces), "tris_total": tris_total, "quads": quads, "tris": tris, "ngons": ngons,
         "boundary_edges": boundary, "nonmanifold_edges": nonman}
    bm.free()
    return r

def main():
    o = parse(); t0 = time.time()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if o["inp"].lower().endswith((".glb", ".gltf")): bpy.ops.import_scene.gltf(filepath=o["inp"])
    else: bpy.ops.wm.obj_import(filepath=o["inp"])
    objs = [x for x in bpy.context.scene.objects if x.type == "MESH"]
    bpy.context.view_layer.objects.active = objs[0]
    for x in objs: x.select_set(True)
    if len(objs) > 1: bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    before = stats(obj.data)
    # QuadriFlow's manifold pre-check rejects very small/skinny meshes (e.g. ~1 m tall with thin ears);
    # temporarily scale the mesh to ~10 Blender units, remesh, then scale the quad mesh back exactly.
    max_dim = max(obj.dimensions) if max(obj.dimensions) > 1e-6 else 1.0
    qf_scale = 10.0 / max_dim
    if abs(qf_scale - 1.0) > 0.05:
        obj.scale = (qf_scale, qf_scale, qf_scale)
        bpy.context.view_layer.update()
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        bpy.context.view_layer.update()
    # QuadriFlow
    kwargs = dict(mode='FACES', target_faces=o["faces"], use_preserve_sharp=False, use_preserve_boundary=False, smooth_normals=True)
    try:
        res = bpy.ops.object.quadriflow_remesh(seed=o["seed"], **kwargs)
    except TypeError:
        res = bpy.ops.object.quadriflow_remesh(**kwargs)
    obj = bpy.context.view_layer.objects.active
    obj.name = "CharacterLowPolyQF"
    after = stats(obj.data)
    if abs(qf_scale - 1.0) > 0.05:
        obj.scale = (1.0 / qf_scale, 1.0 / qf_scale, 1.0 / qf_scale)
        bpy.context.view_layer.update()
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        bpy.context.view_layer.update()
    # cleanup: delete any loose, shade smooth
    for p in obj.data.polygons: p.use_smooth = True
    res_d = {"input": o["inp"], "target_faces": o["faces"], "seed": o["seed"], "before": before, "after": after, "seconds": round(time.time() - t0, 1), "op": str(res), "scale_workaround": round(qf_scale, 3)}
    print("QFSTATS", json.dumps(res_d))
    os.makedirs(os.path.dirname(o["prefix"]) or ".", exist_ok=True)
    json.dump(res_d, open(o["prefix"] + "_quadriflow.json", "w"), indent=1)
    bpy.ops.wm.save_as_mainfile(filepath=o["prefix"] + "_quadriflow.blend")
    obj.select_set(True); bpy.context.view_layer.objects.active = obj
    bpy.ops.export_scene.gltf(filepath=o["prefix"] + "_quadriflow.glb", export_format="GLB", use_selection=True, export_apply=True)

if __name__ == "__main__":
    main()
