"""Render proof previews of a mesh file and print/dump stats (fixed exposure + material override + wire pass).

Usage: blender --background --factory-startup --python blender_preview.py -- <mesh> <out_prefix>
        [--res 1024] [--samples 24] [--views front,right,back,left,three_quarter] [--device gpu|cpu]
        [--keep-materials] [--wire] [--light-scale 1.0] [--exposure 0.0] [--json out.json]

Modes
  default           geometry proof: ALL imported materials are replaced by a mid-grey clay (Base Color 0.5, Roughness 0.6,
                    Metallic 0) so silhouettes/forms/holes read independently of whatever material the file shipped.
  --keep-materials  textured proof (for texture/bake/UV checks): imported materials/textures are kept.
  --wire            additionally render a wireframe-overlay pass per view as <out_prefix>_<view>_wire.png
                    (Wireframe shader mixed over clay/texture; topology and holes visible independent of lighting).

Lighting/exposure: three area lights scaled by 0.25x of the old rig, world background 0.22 grey, AgX view transform
(highlights roll off instead of clipping), exposure parameter. For every rendered PNG the script prints IMGSTATS
(mean, p99, fraction of pixels > 250) so clipping can be checked numerically.
Supports GLB/GLTF/OBJ/PLY/STL/FBX.
"""
import bpy, sys, os, math, json
from mathutils import Vector

def parse():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    mesh, prefix = argv[0], argv[1]
    o = {"mesh": mesh, "prefix": prefix, "res": 1024, "samples": 24, "views": "front,right,back,left,three_quarter",
         "device": "gpu", "json": None, "wire": False, "keep_materials": False, "light_scale": 1.0, "exposure": 0.0}
    i = 2
    while i < len(argv):
        a = argv[i]
        if a == "--res": o["res"] = int(argv[i+1]); i += 2
        elif a == "--samples": o["samples"] = int(argv[i+1]); i += 2
        elif a == "--views": o["views"] = argv[i+1]; i += 2
        elif a == "--device": o["device"] = argv[i+1]; i += 2
        elif a == "--wire": o["wire"] = True; i += 1
        elif a == "--keep-materials": o["keep_materials"] = True; i += 1
        elif a == "--light-scale": o["light_scale"] = float(argv[i+1]); i += 2
        elif a == "--exposure": o["exposure"] = float(argv[i+1]); i += 2
        elif a == "--json": o["json"] = argv[i+1]; i += 2
        elif a == "--flat": i += 1   # kept for backwards compatibility (ignored)
        else: i += 1
    return o

def import_mesh(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == ".obj":
        try: bpy.ops.wm.obj_import(filepath=path)
        except Exception: bpy.ops.import_scene.obj(filepath=path)
    elif ext == ".ply":
        bpy.ops.wm.ply_import(filepath=path)
    elif ext == ".stl":
        bpy.ops.wm.stl_import(filepath=path)
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=path)
    else:
        raise SystemExit(f"unsupported {ext}")

def mesh_stats(obj):
    me = obj.data
    return {"name": obj.name, "verts": len(me.vertices), "polys": len(me.polygons), "tris": sum(max(1, len(p.vertices) - 2) for p in me.polygons),
            "materials": [m.name if m else None for m in me.materials], "uv_layers": len(me.uv_layers),
            "vertex_groups": len(obj.vertex_groups), "modifiers": [m.type for m in obj.modifiers]}

def make_clay(name="ProofClay", wire=False, wire_mix=0.92):
    mat = bpy.data.materials.new(name); mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    bsdf.inputs["Base Color"].default_value = (0.5, 0.5, 0.52, 1.0)   # mid-grey clay (linear ~0.5 -> ~0.73 sRGB)
    bsdf.inputs["Roughness"].default_value = 0.6
    bsdf.inputs["Metallic"].default_value = 0.0
    if "Specular IOR Level" in bsdf.inputs: bsdf.inputs["Specular IOR Level"].default_value = 0.3
    if wire:
        out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
        dark = nt.nodes.new("ShaderNodeBsdfDiffuse"); dark.inputs["Color"].default_value = (0.015, 0.015, 0.018, 1.0)
        mix = nt.nodes.new("ShaderNodeMixShader")
        wf = nt.nodes.new("ShaderNodeWireframe"); wf.use_pixel_size = True; wf.inputs["Size"].default_value = 1.15
        wf2 = nt.nodes.new("ShaderNodeMath"); wf2.operation = 'MULTIPLY'; wf2.inputs[1].default_value = wire_mix
        nt.links.new(wf.outputs[0], wf2.inputs[0])
        nt.links.new(wf2.outputs[0], mix.inputs[0])
        nt.links.new(bsdf.outputs[0], mix.inputs[1])
        nt.links.new(dark.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], out.inputs["Surface"])
    return mat

def override_materials(objs, mat):
    for ob in objs:
        ob.data.materials.clear()
        ob.data.materials.append(mat)

def image_stats(path):
    """Pixel stats of the saved PNG using Blender's own image loader (PIL is not available inside Blender)."""
    try:
        import numpy as np
        img = bpy.data.images.load(path, check_existing=False)
        try:
            img.colorspace_settings.name = 'Non-Color'   # raw stored (sRGB-encoded) 8-bit values as 0..1
        except Exception:
            pass
        w, h = img.size
        ch = img.channels
        px = np.empty(w * h * ch, dtype=np.float32)
        img.pixels.foreach_get(px)
        a = px.reshape(-1, ch)[:, :3] * 255.0
        bpy.data.images.remove(img)
        return {"mean": round(float(a.mean()), 1), "p99": round(float(np.percentile(a, 99)), 1),
                "frac_gt_250": round(float((a.min(axis=1) > 250).mean()), 4), "max": int(a.max())}
    except Exception as e:
        return {"error": str(e)}

def main():
    o = parse()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    import_mesh(o["mesh"])
    objs = [ob for ob in sc.objects if ob.type == "MESH"]
    arms = [ob for ob in sc.objects if ob.type == "ARMATURE"]
    if not objs:
        raise SystemExit("no mesh objects imported")
    # world bbox (mesh only)
    mn = Vector((1e18,)*3); mx = Vector((-1e18,)*3)
    for ob in objs:
        for c in ob.bound_box:
            w = ob.matrix_world @ Vector(c)
            for k in range(3): mn[k] = min(mn[k], w[k]); mx[k] = max(mx[k], w[k])
    center = (mn + mx) / 2.0
    size = mx - mn
    maxdim = max(size.x, size.y, size.z)
    # stats
    stats = {"file": o["mesh"], "objects": [mesh_stats(ob) for ob in objs], "armatures": [], "actions": [a.name for a in bpy.data.actions],
             "bbox_min": list(mn), "bbox_max": list(mx), "extents": list(size), "materials": len(bpy.data.materials),
             "images": len([i for i in bpy.data.images if i.name != 'Render Result']),
             "render_mode": "materials-kept" if o["keep_materials"] else "clay-override", "view_transform": None}
    for arm in arms:
        stats["armatures"].append({"name": arm.name, "bones": [b.name for b in arm.data.bones]})
    # material handling: default is geometry proof -> override ALL materials with clay (fixes imported default-white materials)
    clay = make_clay("ProofClay", wire=False)
    clay_wire = make_clay("ProofClayWire", wire=True) if o["wire"] else None
    if not o["keep_materials"]:
        override_materials(objs, clay)
    # lights: 0.25x of the old rig (which blew out mid-grey clay under Standard view transform)
    def area(name, loc, energy, sz):
        ld = bpy.data.lights.new(name, 'AREA'); ld.energy = energy; ld.size = sz
        ob = bpy.data.objects.new(name, ld); sc.collection.objects.link(ob); ob.location = loc
        d = center - Vector(loc); ob.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    r = max(maxdim, 0.2)
    ls = o["light_scale"] * 0.25
    area("Key", center + Vector((1.6*r, -2.2*r, 1.8*r)), 900 * (r/2)**2 * ls, 1.5*r)
    area("Fill", center + Vector((-2.2*r, -1.6*r, 0.6*r)), 350 * (r/2)**2 * ls, 2.0*r)
    area("Rim", center + Vector((0.4*r, 2.4*r, 1.6*r)), 600 * (r/2)**2 * ls, 1.2*r)
    # world
    w = bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    if bg: bg.inputs[0].default_value = (0.22, 0.22, 0.24, 1.0); bg.inputs[1].default_value = 0.35
    # render engine
    sc.render.engine = 'CYCLES'
    sc.cycles.samples = o["samples"]
    sc.cycles.use_denoising = True
    if o["device"] == "gpu":
        prefs = bpy.context.preferences.addons['cycles'].preferences
        try:
            prefs.compute_device_type = 'HIP'; prefs.get_devices()
            for d in prefs.devices: d.use = (d.type == 'HIP')
            sc.cycles.device = 'GPU'
        except Exception as e:
            print("GPU setup failed, CPU:", e); sc.cycles.device = 'CPU'
    else:
        sc.cycles.device = 'CPU'
    sc.render.resolution_x = o["res"]; sc.render.resolution_y = o["res"]; sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = 'PNG'; sc.render.film_transparent = False
    # AgX rolls highlights off instead of clipping; 'Standard' clipped anything bright to pure white
    try:
        sc.view_settings.view_transform = 'AgX'
    except Exception as e:
        print("AgX unavailable, using Filmic:", e)
        sc.view_settings.view_transform = 'Filmic'
    sc.view_settings.look = 'None'
    sc.view_settings.exposure = o["exposure"]
    stats["view_transform"] = sc.view_settings.view_transform
    stats["exposure"] = o["exposure"]
    stats["light_scale_total"] = round(ls, 4)
    # camera
    cam_d = bpy.data.cameras.new("Cam"); cam_d.type = 'ORTHO'; cam_d.ortho_scale = maxdim * 1.18
    cam = bpy.data.objects.new("Cam", cam_d); sc.collection.objects.link(cam); sc.camera = cam
    dist = maxdim * 4.0
    views = {
        "front": (0, -dist, 0), "back": (0, dist, 0), "right": (dist, 0, 0), "left": (-dist, 0, 0),
        "three_quarter": (dist*0.62, -dist*0.78, dist*0.22), "three_quarter_back": (-dist*0.62, dist*0.78, dist*0.22),
        "top": (0, -0.001, dist), "bottom": (0, -0.001, -dist),
    }
    os.makedirs(os.path.dirname(o["prefix"]) or ".", exist_ok=True)
    img_stats = {}
    for vname in o["views"].split(","):
        vname = vname.strip()
        if vname not in views: continue
        off = Vector(views[vname]); cam.location = center + off
        cam.rotation_euler = (center - cam.location).to_track_quat('-Z', 'Y').to_euler()
        sc.render.filepath = f"{o['prefix']}_{vname}.png"
        bpy.ops.render.render(write_still=True)
        img_stats[os.path.basename(sc.render.filepath)] = image_stats(sc.render.filepath)
        print("RENDERED", sc.render.filepath)
        if o["wire"] and not o["keep_materials"]:
            # wire overlay pass: clay + dark wireframe lines (topology/holes visible independent of lighting)
            override_materials(objs, clay_wire)
            sc.render.filepath = f"{o['prefix']}_{vname}_wire.png"
            bpy.ops.render.render(write_still=True)
            img_stats[os.path.basename(sc.render.filepath)] = image_stats(sc.render.filepath)
            print("RENDERED", sc.render.filepath)
            override_materials(objs, clay)
        elif o["wire"]:
            print("NOTE: wire pass skipped with --keep-materials (material override cannot be restored after import)")
    stats["image_stats"] = img_stats
    print("IMGSTATS", json.dumps(img_stats))
    if o["json"]:
        with open(o["json"], "w", encoding="utf-8") as f: json.dump(stats, f, indent=1)
    print("STATS", json.dumps({k: v for k, v in stats.items() if k != "objects"})[:1500])
    print("OBJSTATS", json.dumps(stats["objects"])[:1500])

if __name__ == "__main__":
    main()
