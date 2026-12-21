"""Render a line-up of all cleaned game props next to a 1.8 m reference box (stage 06 check).

Usage:
  blender --background --factory-startup --python scripts/game_blender_lineup.py -- --template <game_template.json> `
      --props-dir <game/assets/props> --out <props/lineup.png> [--res 1400] [--samples 24]
"""
from __future__ import annotations

import bpy
import math
import sys
from mathutils import Vector


def parse():
    argv = sys.argv[sys.argv.index("--") + 1:]
    o = {"res": 1400, "samples": 24}
    i = 0
    while i < len(argv):
        if argv[i].startswith("--") and i + 1 < len(argv):
            k = argv[i][2:].replace("-", "_"); v = argv[i + 1]
            o[k] = int(v) if k in ("res", "samples") else v; i += 2
        else:
            i += 1
    return o


def main():
    o = parse()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'; sc.cycles.samples = o["samples"]; sc.cycles.use_denoising = True
    try:
        prefs = bpy.context.preferences.addons['cycles'].preferences
        prefs.compute_device_type = 'HIP'; prefs.get_devices()
        for d in prefs.devices: d.use = (d.type == 'HIP')
        sc.cycles.device = 'GPU'
    except Exception:
        sc.cycles.device = 'CPU'
    world = bpy.data.worlds.new("W"); sc.world = world; world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg: bg.inputs[0].default_value = (0.22, 0.24, 0.26, 1); bg.inputs[1].default_value = 0.5
    props = sorted([p for p in __import__("pathlib").Path(o["props_dir"]).glob("*.glb") if "-colonly" not in p.stem and p.is_file()])
    x = 0.0; spacing = 0.45; placed = 0
    for p in props:
        before = set(bpy.context.scene.objects)
        bpy.ops.import_scene.gltf(filepath=str(p))
        new = [o2 for o2 in bpy.context.scene.objects if o2 not in before]
        # drop collision helper objects from the line-up render
        for ob in list(new):
            if "-colonly" in ob.name:
                bpy.data.objects.remove(ob, do_unlink=True); new.remove(ob)
        roots = [ob for ob in new if ob.parent is None]
        for ob in roots:
            if ob.type == "MESH":
                # ground the mesh at z=0 and centre X/Y
                mn = Vector((1e18,) * 3); mx = Vector((-1e18,) * 3)
                for c in ob.bound_box:
                    w = ob.matrix_world @ Vector(c)
                    for k in range(3): mn[k] = min(mn[k], w[k]); mx[k] = max(mx[k], w[k])
                cx = (mn.x + mx.x) * 0.5; cy = (mn.y + mx.y) * 0.5
                ob.location.x += x - cx; ob.location.y -= cy; ob.location.z -= mn.z
                x += max(0.6, (mx.x - mn.x)) + spacing
                placed += 1
    # 1.8 m reference box at the right end
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(x + 0.7, 0.0, 0.9))
    box = bpy.context.view_layer.objects.active; box.name = "ScaleRef_1.8m"; box.scale = (0.8, 0.8, 1.8)
    mat = bpy.data.materials.new("RefBoxMat"); mat.use_nodes = True
    bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf: bsdf.inputs["Base Color"].default_value = (0.75, 0.2, 0.2, 1); bsdf.inputs["Roughness"].default_value = 0.8
    box.data.materials.append(mat)
    total_w = x + 2.2; cx = total_w * 0.5
    # ground plane
    bpy.ops.mesh.primitive_plane_add(size=max(20, total_w * 2.2), location=(cx, 0, -0.002))
    gmat = bpy.data.materials.new("Ground"); gmat.use_nodes = True
    gb = next((n for n in gmat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if gb: gb.inputs["Base Color"].default_value = (0.18, 0.19, 0.2, 1); gb.inputs["Roughness"].default_value = 0.95
    bpy.context.view_layer.objects.active.data.materials.append(gmat)
    # lights + camera
    def area(name, loc, energy, sz):
        ld = bpy.data.lights.new(name, 'AREA'); ld.energy = energy; ld.size = sz
        ob = bpy.data.objects.new(name, ld); sc.collection.objects.link(ob); ob.location = loc
        ob.rotation_euler = (Vector((cx, 0, 1.0)) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    area("Key", (cx - 3, -7, 7), 900, 5); area("Fill", (cx + 5, -5, 4), 350, 6); area("Rim", (cx, 6, 5), 500, 5)
    cam_d = bpy.data.cameras.new("Cam"); cam = bpy.data.objects.new("Cam", cam_d); sc.collection.objects.link(cam); sc.camera = cam
    cam_d.lens = 50
    cam.location = (cx, -max(6.0, total_w * 1.05), 2.6)
    cam.rotation_euler = (Vector((cx, 0, 1.0)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
    sc.render.resolution_x = o["res"]; sc.render.resolution_y = int(o["res"] * 0.55); sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = 'PNG'
    try: sc.view_settings.view_transform = 'AgX'
    except Exception: sc.view_settings.view_transform = 'Filmic'
    sc.view_settings.exposure = 0.6
    sc.render.filepath = o["out"]
    bpy.ops.render.render(write_still=True)
    print("LINEUP", o["out"], "props", placed)


if __name__ == "__main__":
    main()
