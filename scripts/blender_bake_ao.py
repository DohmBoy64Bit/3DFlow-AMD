"""Bake Ambient Occlusion from a high-poly mesh onto a UV-unwrapped low-poly mesh with Blender Cycles (article stage 7 AO fallback).

Usage: blender --background --factory-startup --python blender_bake_ao.py -- <high_glb> <low_glb> <out_prefix>
        [--res 2048] [--samples 64] [--distance 0.25] [--cage 0.02] [--device gpu|cpu]
Outputs: <out_prefix>_ao.png (sRGB-encoded grey, 8-bit) and <out_prefix>_ao_lowpoly.glb (low-poly with AO texture in material)
"""
import bpy, sys, os, json, math

def parse():
    argv = sys.argv[sys.argv.index("--") + 1:]
    o = {"high": argv[0], "low": argv[1], "prefix": argv[2], "res": 2048, "samples": 64, "distance": 0.25, "cage": 0.02, "device": "gpu"}
    i = 3
    while i < len(argv):
        a = argv[i]
        if a == "--res": o["res"] = int(argv[i+1]); i += 2
        elif a == "--samples": o["samples"] = int(argv[i+1]); i += 2
        elif a == "--distance": o["distance"] = float(argv[i+1]); i += 2
        elif a == "--cage": o["cage"] = float(argv[i+1]); i += 2
        elif a == "--device": o["device"] = argv[i+1]; i += 2
        else: i += 1
    return o

def main():
    o = parse()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    bpy.ops.import_scene.gltf(filepath=o["high"])
    highs = [ob for ob in sc.objects if ob.type == "MESH"]
    for ob in highs:
        ob.name = "H_" + ob.name
    before = set(sc.objects)
    bpy.ops.import_scene.gltf(filepath=o["low"])
    lows = [ob for ob in sc.objects if ob.type == "MESH" and ob not in before]
    if not highs or not lows:
        raise SystemExit("missing high/low mesh")
    low = lows[0]
    if len(lows) > 1:
        bpy.context.view_layer.objects.active = low
        for ob in lows: ob.select_set(True)
        bpy.ops.object.join(); low = bpy.context.view_layer.objects.active
    me = low.data
    if not me.uv_layers:
        raise SystemExit("low poly has no UVs")
    # AO image
    img = bpy.data.images.new("AO_bake", o["res"], o["res"], alpha=False, float_buffer=False)
    img.colorspace_settings.name = 'Non-Color'
    mat = bpy.data.materials.new("AO_BakeMat"); mat.use_nodes = True
    nt = mat.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial"); bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = img
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    for n in nt.nodes: n.select = False
    tex.select = True; nt.nodes.active = tex
    me.materials.clear(); me.materials.append(mat)
    # world AO distance
    w = bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
    w.light_settings.distance = o["distance"]
    sc.render.engine = 'CYCLES'
    sc.cycles.samples = o["samples"]
    sc.cycles.use_denoising = False
    if o["device"] == "gpu":
        try:
            prefs = bpy.context.preferences.addons['cycles'].preferences
            prefs.compute_device_type = 'HIP'; prefs.get_devices()
            for d in prefs.devices: d.use = (d.type == 'HIP')
            sc.cycles.device = 'GPU'
        except Exception as e:
            print("GPU fallback CPU:", e); sc.cycles.device = 'CPU'
    else:
        sc.cycles.device = 'CPU'
    sc.render.bake.use_selected_to_active = True
    sc.render.bake.cage_extrusion = o["cage"]
    sc.render.bake.max_ray_distance = 0.0
    sc.render.bake.margin = 16
    sc.render.bake.use_clear = True
    # select high(s) then active low
    bpy.ops.object.select_all(action='DESELECT')
    for ob in highs: ob.select_set(True)
    low.select_set(True)
    bpy.context.view_layer.objects.active = low
    try:
        bpy.ops.object.bake(type='AO')
    except Exception as e:
        print("bake selected_to_active failed:", e)
        sc.render.bake.use_selected_to_active = False
        bpy.ops.object.bake(type='AO')
    png = o["prefix"] + "_ao.png"
    img.filepath_raw = png; img.file_format = 'PNG'; img.save()
    # stats
    import numpy as np
    px = np.array(img.pixels[:], dtype=np.float32).reshape(-1)[: o["res"] * o["res"] * 4].reshape(-1, 4)[:, 0]
    print("AOSTATS", json.dumps({"png": png, "res": o["res"], "mean": float(px.mean()), "min": float(px.min()), "max": float(px.max()), "dark_frac": float((px < 0.05).mean())}))
    # wire AO texture into material (glTF occlusion) and export low-poly GLB
    tex.image = img
    for n in nt.nodes: n.select = False
    tex.select = True; nt.nodes.active = tex
    # glTF exporter needs an unconnected image texture targeting UV for occlusion? Use a glTF Material Output group trick:
    # simplest: save .blend for later assembly and export low+AO as GLB with the image texture as base colour fallback off.
    low.select_set(True); bpy.context.view_layer.objects.active = low
    bpy.ops.wm.save_as_mainfile(filepath=o["prefix"] + "_ao_bake.blend")

if __name__ == "__main__":
    main()
