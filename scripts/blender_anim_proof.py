"""Render proof frames for each animation clip from the animated .blend.

Usage: blender --background --factory-startup --python blender_anim_proof.py -- <animated.blend> <out_dir> [res] [samples]
"""
import bpy, sys, os, math
from mathutils import Vector

def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    blend, outdir = argv[0], argv[1]
    res = int(argv[2]) if len(argv) > 2 else 320
    samples = int(argv[3]) if len(argv) > 3 else 8
    os.makedirs(outdir, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=blend)
    sc = bpy.context.scene
    arm = next(o for o in sc.objects if o.type == "ARMATURE")
    for o in sc.objects:
        if o.type == "MESH" and len(o.data.vertices) <= 100:
            o.hide_render = True
    # camera + lights
    cam_d = bpy.data.cameras.new("ProofCam"); cam_d.type = 'ORTHO'; cam_d.ortho_scale = 1.55
    cam = bpy.data.objects.new("ProofCam", cam_d); sc.collection.objects.link(cam); sc.camera = cam
    center = Vector((0.0, 0.0, -0.02)); dist = 4.0
    off = Vector((dist * 0.45, -dist * 0.85, dist * 0.28))
    cam.location = center + off
    cam.rotation_euler = (center - cam.location).to_track_quat('-Z', 'Y').to_euler()
    def area(name, loc, energy, sz):
        ld = bpy.data.lights.new(name, 'AREA'); ld.energy = energy; ld.size = sz
        ob = bpy.data.objects.new(name, ld); sc.collection.objects.link(ob); ob.location = loc
        ob.rotation_euler = (center - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    area("Key", center + Vector((1.8, -2.4, 2.0)), 55, 2.0)
    area("Fill", center + Vector((-2.4, -1.6, 0.6)), 22, 2.4)
    area("Rim", center + Vector((0.4, 2.6, 1.8)), 35, 1.6)
    w = bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    if bg: bg.inputs[0].default_value = (0.20, 0.20, 0.23, 1.0); bg.inputs[1].default_value = 1.0
    sc.render.engine = 'CYCLES'; sc.cycles.samples = samples; sc.cycles.use_denoising = True
    try:
        prefs = bpy.context.preferences.addons['cycles'].preferences
        prefs.compute_device_type = 'HIP'; prefs.get_devices()
        for d in prefs.devices: d.use = (d.type == 'HIP')
        sc.cycles.device = 'GPU'
    except Exception as e:
        print("GPU fallback:", e); sc.cycles.device = 'CPU'
    sc.render.resolution_x = res; sc.render.resolution_y = res; sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = 'PNG'
    try: sc.view_settings.view_transform = 'AgX'
    except Exception: sc.view_settings.view_transform = 'Filmic'
    sc.view_settings.look = 'None'; sc.view_settings.exposure = 0.9
    plan = {"Idle": [24, 72], "Walk": [0, 6, 12, 18], "Run": [0, 4, 8, 12], "Jump": [6, 12, 18, 30],
            "LightAttack": [5, 9, 11, 16], "Combo": [8, 10, 23, 26], "HeavyAttack": [13, 18, 20, 28],
            "Roar": [10, 24, 38], "HitReact": [3, 8, 14], "Death": [12, 24, 36, 46]}
    for name, frames in plan.items():
        act = bpy.data.actions.get(name)
        if act is None:
            print("MISSING ACTION", name); continue
        arm.animation_data.action = act
        try:
            if hasattr(arm.animation_data, "action_slot") and act.slots:
                arm.animation_data.action_slot = act.slots[0]
        except Exception:
            pass
        for f in frames:
            sc.frame_set(f)
            sc.render.filepath = os.path.join(outdir, f"{name}_{f:03d}.png")
            bpy.ops.render.render(write_still=True)
            print("FRAME", name, f, flush=True)

if __name__ == "__main__":
    main()

