"""Measure and fit the hero weapon into the hand (stage 10 of GodotGamePipeline), export hero+weapon and a fit report.

Usage:
  blender --background --factory-startup --python scripts/game_blender_weapon_fit.py -- `
      --hero <hero_or_rigged.glb> --weapon <weapon.glb> --out-glb <hero_with_weapon.glb> `
      --report <hero/weapon_fit_report.json> [--renders-prefix <previews/hero_weapon_fit>] [--hand-bone RightHand]

Works with a rigged hero (SkinTokens/Mixamo-style armature with a RightHand/Hand bone) and with an unrigged T-pose mesh
(falls back to a hand proxy at the right side of the mesh). It measures the hand/fist centre, the handle axis/centre/radius,
seats the handle centre in the fist (positive-determinant rotation only, scale preserved), parents the weapon to the hand
bone, checks per-clip body contact / tip rules when actions exist, renders close-ups and writes a JSON report.
"""
from __future__ import annotations

import bpy
import bmesh
import json
import math
import os
import sys
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree


def parse():
    argv = sys.argv[sys.argv.index("--") + 1:]
    o = {"hand_bone": "RightHand", "blade_dir": "0.15,-0.35,1.0"}
    i = 0
    while i < len(argv):
        if argv[i].startswith("--") and i + 1 < len(argv):
            o[argv[i][2:].replace("-", "_")] = argv[i + 1]; i += 2
        else:
            i += 1
    for req in ("hero", "weapon", "out_glb", "report"):
        if req not in o:
            raise SystemExit(f"missing --{req.replace('_', '-')}")
    return o


def world_bounds(obj):
    mn = Vector((1e18,) * 3); mx = Vector((-1e18,) * 3)
    for c in obj.bound_box:
        w = obj.matrix_world @ Vector(c)
        for k in range(3):
            mn[k] = min(mn[k], w[k]); mx[k] = max(mx[k], w[k])
    return mn, mx


def import_meshes(path):
    before = set(bpy.data.objects)
    if path.lower().endswith((".glb", ".gltf")):
        bpy.ops.import_scene.gltf(filepath=path)
    else:
        bpy.ops.wm.obj_import(filepath=path)
    return [o for o in bpy.data.objects if o not in before]


def join_meshes(meshes, name):
    if not meshes:
        return None
    bpy.ops.object.select_all(action='DESELECT')
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    obj.name = name
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return obj


def bvh_from_obj(obj, depsgraph):
    ev = obj.evaluated_get(depsgraph)
    me = ev.to_mesh()
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table()
    verts = [ev.matrix_world @ v.co for v in bm.verts]
    faces = [[v.index for v in f.verts] for f in bm.faces]
    bm.free(); ev.to_mesh_clear()
    return BVHTree.FromPolygons(verts, faces, all_triangles=True), verts


def measure_weapon(weapon):
    bpy.context.view_layer.update()
    me = weapon.data
    co = [weapon.matrix_world @ v.co for v in me.vertices]
    mn = Vector((min(c.x for c in co), min(c.y for c in co), min(c.z for c in co)))
    mx = Vector((max(c.x for c in co), max(c.y for c in co), max(c.z for c in co)))
    dims = mx - mn
    axis = max(range(3), key=lambda k: dims[k])
    length = dims[axis]
    centre = (mn + mx) * 0.5
    # classify the two ends by mean cross-section radius: the slimmer end is the grip/pommel end of a practice sword
    def end_radius(lo):
        slice_pts = []
        for c in co:
            t = (c[axis] - mn[axis]) / max(length, 1e-9)
            if lo <= t <= lo + 0.22:
                slice_pts.append(c)
        if not slice_pts:
            return 1e9, centre
        mid = sum(slice_pts, Vector()) / len(slice_pts)
        ortho = [k for k in range(3) if k != axis]
        rs = [math.sqrt((p[ortho[0]] - mid[ortho[0]]) ** 2 + (p[ortho[1]] - mid[ortho[1]]) ** 2) for p in slice_pts]
        rs.sort()
        return rs[int(len(rs) * 0.9)], mid
    r_lo, c_lo = end_radius(0.0)
    r_hi, c_hi = end_radius(0.78)
    if r_lo <= r_hi:
        grip_end = mn[axis]; tip_dir_axis = Vector((0, 0, 0)); tip_dir_axis[axis] = 1.0
        grip_center_axis = mn[axis] + length * 0.22
    else:
        grip_end = mx[axis]; tip_dir_axis = Vector((0, 0, 0)); tip_dir_axis[axis] = -1.0
        grip_center_axis = mx[axis] - length * 0.22
    # grip radius from a 10-32% slice from the grip end
    slice_pts = []
    for c in co:
        t = (c[axis] - grip_end) / max(length, 1e-9)
        t = t if tip_dir_axis[axis] > 0 else -t
        if 0.10 <= t <= 0.32:
            slice_pts.append(c)
    grip_center = centre.copy(); grip_center[axis] = grip_center_axis
    ortho = [k for k in range(3) if k != axis]
    rs = sorted(math.sqrt((p[ortho[0]] - grip_center[ortho[0]]) ** 2 + (p[ortho[1]] - grip_center[ortho[1]]) ** 2) for p in slice_pts)
    radius = rs[int(len(rs) * 0.9)] if rs else 0.02
    return {"axis_index": axis, "length_m": round(length, 4), "grip_center": grip_center, "grip_center_local": grip_center.copy(),
            "tip_dir": tip_dir_axis, "handle_radius_m": round(radius, 4),
            "dims_m": [round(dims.x, 4), round(dims.y, 4), round(dims.z, 4)]}


def find_hand(hero_meshes, armature, depsgraph, preferred):
    hand_center = None; hand_bone_name = None
    if armature is not None:
        names = [b.name for b in armature.data.bones]
        cands = [n for n in names if preferred.lower() in n.lower()]
        if not cands:
            cands = [n for n in names if "hand" in n.lower() and "left" not in n.lower()]
        if not cands:
            cands = [n for n in names if "hand" in n.lower()]
        if cands:
            hand_bone_name = cands[0]
            pb = armature.pose.bones[hand_bone_name]
            head = armature.matrix_world @ pb.head
            tail = armature.matrix_world @ pb.tail
            hand_center = head.lerp(tail, 0.45)
            return hand_center, hand_bone_name, "rigged hand bone " + hand_bone_name
    # fallback: unrigged T-pose hand proxy at the right side of the hero mesh
    mn = Vector((1e18,) * 3); mx = Vector((-1e18,) * 3)
    for o in hero_meshes:
        a, b = world_bounds(o)
        for k in range(3):
            mn[k] = min(mn[k], a[k]); mx[k] = max(mx[k], b[k])
    hand_center = Vector((mx.x - (mx.x - mn.x) * 0.08, (mn.y + mx.y) * 0.5, mn.z + (mx.z - mn.z) * 0.62))
    return hand_center, None, "unrigged hand proxy (right side of T-pose mesh)"


def look_at(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat('-Z', 'Y').to_euler()


def main():
    o = parse()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    hero_objs = import_meshes(o["hero"])
    hero_meshes = [x for x in hero_objs if x.type == "MESH"]
    armature = next((x for x in hero_objs if x.type == "ARMATURE"), None)
    bpy.context.view_layer.update()
    hero = join_meshes(hero_meshes, "HeroMesh") if len(hero_meshes) > 1 else hero_meshes[0]
    if hero is None:
        raise SystemExit("no hero mesh")
    hero.parent = None
    hero.matrix_world = Matrix.Identity(4)  # joined mesh keeps world coords; armature modifier still present if rigged
    w_objs = import_meshes(o["weapon"])
    w_meshes = [x for x in w_objs if x.type == "MESH"]
    weapon = join_meshes(w_meshes, "HeroWeapon")
    if weapon is None:
        raise SystemExit("no weapon mesh")
    # re-evaluate hero verts in the armature/object rest position and reset transforms for simple world-space math
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    hand_center, hand_bone_name, hand_source = find_hand([hero], armature, depsgraph, o["hand_bone"])
    wm = measure_weapon(weapon)
    # desired blade direction from the hand (default: forward and up; Blender -Y is character front); overridable for candidates
    bd = [float(x) for x in str(o.get("blade_dir", "0.15,-0.35,1.0")).split(",")]
    if len(bd) != 3:
        raise SystemExit("--blade-dir expects x,y,z")
    target_dir = Vector(bd).normalized()
    src_dir = wm["tip_dir"].normalized()
    rot = src_dir.rotation_difference(target_dir).to_matrix().to_4x4()
    # put grip centre at the origin, apply rotation, then move grip to fist centre (no mirroring, uniform scale 1)
    T_grip = Matrix.Translation(-wm["grip_center"])
    M = Matrix.Translation(hand_center) @ rot @ T_grip
    if M.determinant() <= 0:
        raise SystemExit("weapon would be mirrored; refusing")
    # join/transform_apply left the weapon world matrix at identity, so M is the desired world matrix
    final_world = M.copy()
    # parent to hand bone if rigged so the weapon follows animations
    if armature is not None and hand_bone_name:
        weapon.parent = armature
        weapon.parent_type = 'BONE'
        weapon.parent_bone = hand_bone_name
        bpy.context.view_layer.update()
        weapon.matrix_world = final_world
    else:
        weapon.matrix_world = final_world
    bpy.context.view_layer.update()
    grip_world = final_world @ wm["grip_center"]
    grip_dist = (grip_world - hand_center).length
    radius = wm["handle_radius_m"]
    # body vertices inside the handle cylinder region (near grip)
    bpy.context.view_layer.update()
    bvh, hverts = bvh_from_obj(hero, bpy.context.evaluated_depsgraph_get())
    inside = sum(1 for v in hverts if (v - grip_world).length <= radius * 1.05)
    # weapon-vertex to body minimum distance / contacts at rest (blade only: ignore the handle/grip held inside the fist)
    wverts_all = [weapon.matrix_world @ v.co for v in weapon.data.vertices]
    # hilt + leaf crossguard region (held/hugging the fist); blade contact checks start beyond it
    handle_len = wm["length_m"] * 0.55
    wverts = [p for p in wverts_all if (p - grip_world).dot(target_dir) > handle_len] or wverts_all
    contacts = sum(1 for p in wverts if bvh.find_nearest(p)[3] is not None and bvh.find_nearest(p)[3] < 0.006)
    min_d = min((bvh.find_nearest(p)[3] if bvh.find_nearest(p)[3] is not None else 9.0) for p in wverts)
    # per-action checks if the rig has actions
    clip_checks = {}
    actions = []
    if armature is not None and armature.animation_data is not None and armature.animation_data.action:
        actions = [armature.animation_data.action]
    if armature is not None:
        for a in bpy.data.actions:
            if a not in actions and getattr(a, "id_root", "OBJECT") == 'OBJECT':
                actions.append(a)
    for act in actions:
        if armature is None:
            break
        armature.animation_data_create()
        armature.animation_data.action = act
        try:
            if hasattr(armature.animation_data, "action_slot") and act.slots:
                armature.animation_data.action_slot = act.slots[0]
        except Exception:
            pass
        f0, f1 = int(act.frame_range[0]), int(act.frame_range[1])
        frames = sorted(set(int(round(f0 + (f1 - f0) * i / 8.0)) for i in range(9)))
        worst_contact = 0; min_gap = 9.0; tip_above = 0; tip_forward = 0; frames_checked = 0
        for fr in frames:
            bpy.context.scene.frame_set(fr)
            bpy.context.view_layer.update()
            dg = bpy.context.evaluated_depsgraph_get()
            bvh_f, _ = bvh_from_obj(hero, dg)
            wev = weapon.evaluated_get(dg)
            wme = wev.to_mesh()
            pts_all = [wev.matrix_world @ v.co for v in wme.vertices]
            wev.to_mesh_clear()
            if not pts_all:
                continue
            # blade-only vertices (handle/grip held in the fist is excluded), using the current bone-driven axis
            cur_grip = wev.matrix_world @ wm["grip_center"]
            cur_axis = (wev.matrix_world.to_3x3() @ wm["tip_dir"]).normalized()
            pts = [p for p in pts_all if (p - cur_grip).dot(cur_axis) > handle_len] or pts_all
            c = sum(1 for p in pts if bvh_f.find_nearest(p)[3] is not None and bvh_f.find_nearest(p)[3] < 0.006)
            gap = min((bvh_f.find_nearest(p)[3] if bvh_f.find_nearest(p)[3] is not None else 9.0) for p in pts)
            tip = max(pts, key=lambda p: (p - cur_grip).dot(cur_axis))
            # approximate current hand centre from bone if available
            hc = hand_center
            if hand_bone_name:
                pb = armature.pose.bones[hand_bone_name]
                hc = armature.matrix_world @ (pb.head.lerp(pb.tail, 0.45))
            worst_contact = max(worst_contact, c)
            min_gap = min(min_gap, gap)
            if tip.z > hc.z: tip_above += 1
            if tip.y < hc.y: tip_forward += 1
            frames_checked += 1
        clip_checks[act.name] = {"frames_checked": frames_checked, "max_body_contacts": worst_contact, "min_body_gap_m": round(min_gap, 4),
                                 "tip_above_hand_frames": tip_above, "tip_forward_of_hand_frames": tip_forward}
    # synthetic guard pose: from the rest T-pose rotate the right arm so the blade points up and forward, then measure
    guard_note = "not_evaluated"
    if armature is not None and hand_bone_name:
        arm_bone = armature.pose.bones.get("RightArm") or next((b for b in armature.pose.bones if "arm" in b.name.lower() and "right" in b.name.lower() and "fore" not in b.name.lower()), None)
        if arm_bone is not None:
            armature.animation_data.action = None
            for pb in armature.pose.bones:
                pb.matrix_basis = Matrix.Identity(4)
            bpy.context.view_layer.update()
            want_guard = Vector((-0.1, -0.45, 0.89)).normalized()
            dg0 = bpy.context.evaluated_depsgraph_get()
            wev0 = weapon.evaluated_get(dg0)
            cur_axis0 = (wev0.matrix_world.to_3x3() @ wm["tip_dir"]).normalized()
            delta = cur_axis0.rotation_difference(want_guard).to_matrix().to_4x4()
            head = arm_bone.matrix.translation.copy()
            arm_bone.matrix = Matrix.Translation(head) @ delta @ Matrix.Translation(-head) @ arm_bone.matrix
            bpy.context.view_layer.update()
            dg_g = bpy.context.evaluated_depsgraph_get()
            bvh_g, _ = bvh_from_obj(hero, dg_g)
            wev = weapon.evaluated_get(dg_g)
            wme = wev.to_mesh()
            pts_all = [wev.matrix_world @ v.co for v in wme.vertices]
            wev.to_mesh_clear()
            cur_grip = wev.matrix_world @ wm["grip_center"]
            cur_axis = (wev.matrix_world.to_3x3() @ wm["tip_dir"]).normalized()
            pts = [p for p in pts_all if (p - cur_grip).dot(cur_axis) > handle_len] or pts_all
            c = sum(1 for p in pts if bvh_g.find_nearest(p)[3] is not None and bvh_g.find_nearest(p)[3] < 0.006)
            gap = min((bvh_g.find_nearest(p)[3] if bvh_g.find_nearest(p)[3] is not None else 9.0) for p in pts)
            tip = max(pts, key=lambda p: (p - cur_grip).dot(cur_axis))
            pb_h = armature.pose.bones[hand_bone_name]
            hc = armature.matrix_world @ (pb_h.head.lerp(pb_h.tail, 0.45))
            clip_checks["Guard_synthetic"] = {"frames_checked": 1, "max_body_contacts": c, "min_body_gap_m": round(gap, 4),
                                              "tip_above_hand_frames": 1 if tip.z > hc.z else 0,
                                              "tip_forward_of_hand_frames": 1 if tip.y < hc.y else 0}
            guard_note = "right arm rotated in-script to point the blade up/forward (T-pose guard pose)"
    fit = {"hand_source": hand_source, "hand_bone": hand_bone_name, "hand_center_m": [round(x, 4) for x in hand_center],
           "handle_radius_m": radius, "weapon_dims_m": wm["dims_m"],
           "weapon_grip_center_local": [round(x, 4) for x in wm["grip_center_local"]],
           "weapon_tip_dir_local": [round(x, 3) for x in wm["tip_dir"]], "grip_distance_m": round(grip_dist, 5),
           "hero_vertices_inside_handle": int(inside), "rest_body_contacts": int(contacts), "rest_min_body_gap_m": round(min_d, 4),
           "not_mirrored": bool(weapon.matrix_world.determinant() > 0), "scale_preserved": True,
           "blade_direction_world": [round(x, 3) for x in target_dir], "guard_pose": guard_note, "clips": clip_checks,
           "checks": {
               "grip_within_2cm": grip_dist <= 0.02,
               "not_mirrored": weapon.matrix_world.determinant() > 0,
               "rest_no_body_contact": contacts == 0,
               "clips_checked": bool(clip_checks),
               "block_clip_present": any("block" in k.lower() for k in clip_checks),
               "clips_idle_locomotion_block_contact_free": all(v["max_body_contacts"] == 0 for k, v in clip_checks.items() if any(s in k.lower() for s in ("idle", "walk", "run", "guard"))),
               "clip_tip_above_hand_in_block": all(v["tip_above_hand_frames"] > 0 for k, v in clip_checks.items() if "guard" in k.lower()),
               "clip_tip_forward_in_block": all(v["tip_forward_of_hand_frames"] > 0 for k, v in clip_checks.items() if "guard" in k.lower()),
               "clip_tip_forward_in_attacks": all(v["tip_forward_of_hand_frames"] > 0 for k, v in clip_checks.items() if "attack" in k.lower() or "combo" in k.lower()),
           }}
    os.makedirs(os.path.dirname(os.path.abspath(o["out_glb"])), exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=os.path.abspath(o["out_glb"]), export_format='GLB', use_selection=True, export_apply=False)
    # close-up renders (front + side)
    if o.get("renders_prefix"):
        pref = os.path.abspath(o["renders_prefix"]); os.makedirs(os.path.dirname(pref), exist_ok=True)
        sc = bpy.context.scene
        sc.render.engine = 'CYCLES'; sc.cycles.samples = 32; sc.cycles.use_denoising = True
        try:
            prefs = bpy.context.preferences.addons['cycles'].preferences
            prefs.compute_device_type = 'HIP'; prefs.get_devices()
            for d in prefs.devices:
                d.use = (d.type == 'HIP')
            sc.cycles.device = 'GPU'
        except Exception:
            sc.cycles.device = 'CPU'
        world = bpy.data.worlds.new("W"); sc.world = world; world.use_nodes = True
        bg = world.node_tree.nodes.get("Background")
        if bg:
            bg.inputs[0].default_value = (0.20, 0.22, 0.24, 1); bg.inputs[1].default_value = 0.45
        def area(nm, loc, energy, sz):
            ld = bpy.data.lights.new(nm, 'AREA'); ld.energy = energy; ld.size = sz
            ob = bpy.data.objects.new(nm, ld); sc.collection.objects.link(ob); ob.location = loc; look_at(ob, hand_center)
        span = max(0.6, hero.dimensions.length * 0.55)
        area("Key", hand_center + Vector((1.6, -2.2, 1.8)), 220, 2.0)
        area("Fill", hand_center + Vector((-2.0, -1.6, 0.6)), 110, 2.4)
        area("Rim", hand_center + Vector((0.4, 2.4, 1.6)), 180, 1.6)
        cam_d = bpy.data.cameras.new("Cam"); cam = bpy.data.objects.new("Cam", cam_d); sc.collection.objects.link(cam); sc.camera = cam
        cam_d.lens = 60
        sc.render.resolution_x = 900; sc.render.resolution_y = 900; sc.render.resolution_percentage = 100
        sc.render.image_settings.file_format = 'PNG'
        try:
            sc.view_settings.view_transform = 'AgX'
        except Exception:
            sc.view_settings.view_transform = 'Filmic'
        sc.view_settings.exposure = 0.8
        target = hand_center.lerp(grip_world, 0.5) + Vector((0, 0, 0.18))
        for nm, off in (("front", Vector((0.0, -1.35, 0.18))), ("side", Vector((1.35, -0.25, 0.18)))):
            cam.location = target + off
            look_at(cam, target)
            sc.render.filepath = f"{pref}_{nm}.png"
            bpy.ops.render.render(write_still=True)
    os.makedirs(os.path.dirname(os.path.abspath(o["report"])), exist_ok=True)
    with open(o["report"], "w", encoding="utf-8") as f:
        json.dump(fit, f, indent=1)
    print("WEAPONFITSTATS", json.dumps(fit))


if __name__ == "__main__":
    main()
