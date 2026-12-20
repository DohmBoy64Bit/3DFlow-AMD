"""Custom UV charting for the character pipeline (article stage 5 'UVs': group faces by direction, merge small charts, unwrap, pack).

Usage: blender --background --factory-startup --python blender_uv_chart.py -- <in_mesh> <out_glb> <out_blend> <out_prefix>
        [--dirs 14] [--min-faces 20] [--res 2048] [--check-res 512] [--samples 12] [--no-render]

Algorithm:
 1. classify every face by the nearest direction from a fixed set (6 axes, 14 with diagonals)
 2. connected components inside each direction bucket = charts
 3. merge charts smaller than --min-faces into the adjacent chart that shares the most edges
 4. mark seams on every edge between two charts (and boundaries), unwrap with ANGLE_BASED conformal unwrap
 5. pack islands into the 0..1 atlas (rotate+scale)
 6. measure: island count, atlas coverage, inverted faces, produce checker renders + JSON
"""
import bpy, bmesh, sys, os, json, math, time
import numpy as np
from mathutils import Vector

def parse():
    argv = sys.argv[sys.argv.index("--") + 1:]
    o = {"inp": argv[0], "out_glb": argv[1], "out_blend": argv[2], "prefix": argv[3], "dirs": 14, "min_faces": 20, "res": 2048, "check_res": 512, "samples": 12, "render": True}
    i = 4
    while i < len(argv):
        a = argv[i]
        if a == "--dirs": o["dirs"] = int(argv[i+1]); i += 2
        elif a == "--min-faces": o["min_faces"] = int(argv[i+1]); i += 2
        elif a == "--res": o["res"] = int(argv[i+1]); i += 2
        elif a == "--check-res": o["check_res"] = int(argv[i+1]); i += 2
        elif a == "--samples": o["samples"] = int(argv[i+1]); i += 2
        elif a == "--no-render": o["render"] = False; i += 1
        else: i += 1
    return o

def directions(n):
    d = [Vector((1,0,0)), Vector((-1,0,0)), Vector((0,1,0)), Vector((0,-1,0)), Vector((0,0,1)), Vector((0,0,-1))]
    if n >= 14:
        for sx in (-1, 1):
            for sy in (-1, 1):
                for sz in (-1, 1):
                    v = Vector((sx, sy, sz)); v.normalize(); d.append(v)
    return d[:n]

def import_and_join(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == ".obj":
        try: bpy.ops.wm.obj_import(filepath=path)
        except Exception: bpy.ops.import_scene.obj(filepath=path)
    elif ext == ".ply": bpy.ops.wm.ply_import(filepath=path)
    elif ext == ".stl": bpy.ops.wm.stl_import(filepath=path)
    elif ext == ".fbx": bpy.ops.import_scene.fbx(filepath=path)
    else: raise SystemExit("unsupported " + ext)
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if not objs: raise SystemExit("no mesh")
    bpy.context.view_layer.objects.active = objs[0]
    for o in objs: o.select_set(True)
    if len(objs) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    obj.name = "CharacterLowPoly"
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return obj

class DSU:
    def __init__(self, n): self.p = list(range(n))
    def find(self, a):
        while self.p[a] != a:
            self.p[a] = self.p[self.p[a]]; a = self.p[a]
        return a
    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb: self.p[rb] = ra

def main():
    o = parse()
    t0 = time.time()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    obj = import_and_join(o["inp"])
    me = obj.data
    bm = bmesh.new(); bm.from_mesh(me)
    bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table(); bm.edges.ensure_lookup_table()
    bm.normal_update()
    dirs = directions(o["dirs"])
    nf = len(bm.faces)
    # 1. direction bucket
    bucket = [0] * nf
    for f in bm.faces:
        n = f.normal
        best, bd = 0, -2.0
        for k, d in enumerate(dirs):
            s = n.x*d.x + n.y*d.y + n.z*d.z
            if s > bd: bd, best = s, k
        bucket[f.index] = best
    # 2. components within bucket (edge-connected)
    dsu = DSU(nf)
    edges_between = {}
    for e in bm.edges:
        lf = e.link_faces
        if len(lf) == 2:
            a, b = lf[0].index, lf[1].index
            if bucket[a] == bucket[b]:
                dsu.union(a, b)
            else:
                edges_between.setdefault(a, {}).setdefault(b, 0)
                edges_between[a][b] = edges_between[a].get(b, 0) + 1
                edges_between.setdefault(b, {}).setdefault(a, 0)
                edges_between[b][a] = edges_between[b].get(a, 0) + 1
    roots = {}
    for i in range(nf):
        r = dsu.find(i)
        roots.setdefault(r, []).append(i)
    charts_before = len(roots)
    # 3. merge small charts into the adjacent chart sharing the most edges (chart-adjacency graph, O(E))
    sizes = {r: len(v) for r, v in roots.items()}
    adj = {}
    for a, nbrs in edges_between.items():
        ra = dsu.find(a)
        for b, w in nbrs.items():
            rb = dsu.find(b)
            if ra == rb: continue
            da = adj.setdefault(ra, {}); da[rb] = da.get(rb, 0) + w
    order = sorted((r for r in sizes if sizes[r] < o["min_faces"]), key=lambda r: sizes[r])
    for r in order:
        r = dsu.find(r)
        nbrs = adj.get(r)
        if not nbrs:
            continue
        # resolve current roots of neighbours and pick the heaviest
        best, bw = None, -1
        resolved = {}
        for nb, w in nbrs.items():
            rn = dsu.find(nb)
            if rn == r: continue
            resolved[rn] = resolved.get(rn, 0) + w
        for rn, w in resolved.items():
            if w > bw:
                best, bw = rn, w
        if best is None:
            continue
        # union r into best, merging adjacency
        dsu.p[r] = best
        sizes[best] = sizes.get(best, 0) + sizes.get(r, 0)
        da = adj.setdefault(best, {})
        for nb, w in resolved.items():
            if nb != best:
                da[nb] = da.get(nb, 0) + w
                dn = adj.setdefault(nb, {}); dn.pop(r, None); dn[best] = dn.get(best, 0) + w
        da.pop(r, None); da.pop(best, None)
        adj.pop(r, None)
    chart_id = {}
    for i in range(nf):
        r = dsu.find(i)
        if r not in chart_id: chart_id[r] = len(chart_id)
    face_chart = [chart_id[dsu.find(i)] for i in range(nf)]
    n_charts = len(chart_id)
    # 4. seams on chart boundaries (and non-manifold/boundary edges)
    for e in bm.edges:
        lf = e.link_faces
        if len(lf) != 2:
            e.seam = True
        else:
            e.seam = face_chart[lf[0].index] != face_chart[lf[1].index]
    bm.to_mesh(me); bm.free(); me.update()
    # 5. unwrap + pack
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    uv_layer = me.uv_layers.active or me.uv_layers.new(name="UVMap")
    uv_layer.name = "UVMap"
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.select_all(action='SELECT')
    try:
        bpy.ops.uv.unwrap(method='ANGLE_BASED', margin=0.001)
    except Exception as e:
        print("unwrap angle_based failed, trying conformal:", e); bpy.ops.uv.unwrap(method='CONFORMAL', margin=0.001)
    try:
        bpy.ops.uv.pack_islands(rotate=True, scale=True, margin=0.0025)
    except Exception as e:
        print("pack_islands arg fallback:", e); bpy.ops.uv.pack_islands()
    bpy.ops.object.mode_set(mode='OBJECT')
    me.update()
    # 6. metrics
    uv = me.uv_layers.active.data
    polys = [list(p.loop_indices) for p in me.polygons]
    fuv = []
    for li in polys:
        fuv.append(np.array([[uv[k].uv[0], uv[k].uv[1]] for k in li], dtype=np.float64))
    # islands: union faces whose shared edge has identical UVs on both sides
    edge_map = {}
    for pi, p in enumerate(me.polygons):
        vs = list(p.vertices)
        for k in range(len(vs)):
            a, b = vs[k], vs[(k+1) % len(vs)]
            key = (min(a, b), max(a, b))
            edge_map.setdefault(key, []).append((pi, k))
    uvdsu = DSU(len(polys))
    for key, lst in edge_map.items():
        if len(lst) == 2:
            (f1, k1), (f2, k2) = lst
            e1a, e1b = fuv[f1][k1], fuv[f1][(k1+1) % len(fuv[f1])]
            a2 = list(me.polygons[f2].vertices); k2b = None
            for kk in range(len(a2)):
                if {a2[kk], a2[(kk+1) % len(a2)]} == set(key):
                    e2a, e2b = fuv[f2][kk], fuv[f2][(kk+1) % len(fuv[f2])]
                    if (np.abs(e1a - e2a).max() < 1e-5 and np.abs(e1b - e2b).max() < 1e-5) or (np.abs(e1a - e2b).max() < 1e-5 and np.abs(e1b - e2a).max() < 1e-5):
                        uvdsu.union(f1, f2)
    islands = len({uvdsu.find(i) for i in range(len(polys))})
    # area / inverted / raster coverage
    signed = []
    for t in fuv:
        s = 0.0
        for k in range(1, len(t) - 1):
            s += 0.5 * ((t[k][0]-t[0][0])*(t[k+1][1]-t[0][1]) - (t[k+1][0]-t[0][0])*(t[k][1]-t[0][1]))
        signed.append(s)
    signed = np.array(signed)
    uv_area = float(np.abs(signed).sum()); inverted = int((signed < -1e-12).sum())
    N = 1024
    grid = np.zeros((N, N), dtype=bool)
    for t in fuv:
        if len(t) < 3: continue
        for k in range(1, len(t) - 1):
            tri = t[[0, k, k+1]]
            mn = np.floor(tri.min(0) * N).astype(int).clip(0, N-1); mx = np.ceil(tri.max(0) * N).astype(int).clip(0, N-1)
            if mx[0] < mn[0] or mx[1] < mn[1]: continue
            xs = (np.arange(mn[0], mx[0] + 1) + 0.5) / N; ys = (np.arange(mn[1], mx[1] + 1) + 0.5) / N
            X, Y = np.meshgrid(xs, ys)
            a, b, c = tri[0], tri[1], tri[2]
            den = (b[1]-c[1])*(a[0]-c[0]) + (c[0]-b[0])*(a[1]-c[1])
            if abs(den) < 1e-14: continue
            w0 = ((b[1]-c[1])*(X-c[0]) + (c[0]-b[0])*(Y-c[1])) / den
            w1 = ((c[1]-a[1])*(X-c[0]) + (a[0]-c[0])*(Y-c[1])) / den
            w2 = 1 - w0 - w1
            inside = (w0 >= -1e-9) & (w1 >= -1e-9) & (w2 >= -1e-9)
            if inside.any():
                sub = grid[mn[1]:mx[1]+1, mn[0]:mx[0]+1]
                sub |= inside
    coverage = float(grid.mean())
    # out-of-bounds
    alluv = np.concatenate(fuv, axis=0)
    metrics = {"input": o["inp"], "verts": len(me.vertices), "faces": len(me.polygons), "direction_buckets": o["dirs"],
               "charts_after_direction_split": charts_before, "charts_after_merge": n_charts, "min_faces_merge": o["min_faces"],
               "uv_islands": islands, "uv_signed_area_sum": uv_area, "uv_inverted_faces": inverted,
               "uv_atlas_coverage_1024": round(coverage, 4), "uv_min": [round(float(alluv.min(0)[0]), 4), round(float(alluv.min(0)[1]), 4)],
               "uv_max": [round(float(alluv.max(0)[0]), 4), round(float(alluv.max(0)[1]), 4)],
               "uv_faces_outside_0_1": int(((alluv < -1e-4) | (alluv > 1.0001)).any(axis=1).sum()), "seconds": round(time.time() - t0, 1)}
    os.makedirs(os.path.dirname(o["prefix"]) or ".", exist_ok=True)
    with open(o["prefix"] + "_uv_metrics.json", "w", encoding="utf-8") as f: json.dump(metrics, f, indent=1)
    print("UVMETRICS", json.dumps(metrics))
    # Drop the imported placeholder material before saving/exporting: a Blender Principled default exports
    # {"metallicFactor": 0}, and ComfyUI's glTF reader keeps that as a material override that later forces
    # metallicFactor=0 on ApplyTextureToMesh/SaveGLB outputs (zeroing the metallic-roughness texture and the
    # BakeForger metallic bake). With no material the glTF defaults (metallicFactor=1, roughnessFactor=1) apply,
    # so texture-packed ORM values pass through unchanged. The checker preview material is added below, after export.
    obj.data.materials.clear()
    # save blend (before checker material so the asset stays clean)
    bpy.ops.wm.save_as_mainfile(filepath=o["out_blend"])
    # export glb with UVs
    obj.select_set(True); bpy.context.view_layer.objects.active = obj
    try:
        bpy.ops.export_scene.gltf(filepath=o["out_glb"], export_format='GLB', use_selection=True, export_apply=True)
    except Exception as e:
        print("gltf export fallback:", e); bpy.ops.export_scene.gltf(filepath=o["out_glb"], export_format='GLB', use_selection=True)
    # checker preview render
    if o["render"]:
        mat = bpy.data.materials.new("CheckerPreview"); mat.use_nodes = True
        nt = mat.node_tree; nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial"); bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        tc = nt.nodes.new("ShaderNodeTexCoord"); chk = nt.nodes.new("ShaderNodeTexChecker")
        chk.inputs["Scale"].default_value = 48.0
        chk.inputs["Color1"].default_value = (0.72, 0.72, 0.72, 1); chk.inputs["Color2"].default_value = (0.05, 0.05, 0.05, 1)
        nt.links.new(tc.outputs["UV"], chk.inputs["Vector"]); nt.links.new(chk.outputs["Color"], bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = 0.7
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        obj.data.materials.clear(); obj.data.materials.append(mat)
        sc = bpy.context.scene
        sc.render.engine = 'CYCLES'; sc.cycles.samples = o["samples"]; sc.cycles.use_denoising = True
        try:
            prefs = bpy.context.preferences.addons['cycles'].preferences
            prefs.compute_device_type = 'HIP'; prefs.get_devices()
            for d in prefs.devices: d.use = (d.type == 'HIP')
            sc.cycles.device = 'GPU'
        except Exception as e:
            print("GPU fallback CPU:", e); sc.cycles.device = 'CPU'
        w = bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
        bg = w.node_tree.nodes.get("Background")
        if bg: bg.inputs[0].default_value = (0.25, 0.25, 0.27, 1); bg.inputs[1].default_value = 0.35
        mn = Vector((1e18,)*3); mx = Vector((-1e18,)*3)
        for c in obj.bound_box:
            wc = obj.matrix_world @ Vector(c)
            for k in range(3): mn[k] = min(mn[k], wc[k]); mx[k] = max(mx[k], wc[k])
        center = (mn + mx) / 2; size = mx - mn; maxdim = max(size)
        def area(name, loc, energy, sz):
            ld = bpy.data.lights.new(name, 'AREA'); ld.energy = energy; ld.size = sz
            ob = bpy.data.objects.new(name, ld); sc.collection.objects.link(ob); ob.location = loc
            ob.rotation_euler = (center - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
        r = maxdim
        area("Key", center + Vector((1.6*r, -2.2*r, 1.8*r)), 225*(r/2)**2, 1.5*r)
        area("Fill", center + Vector((-2.2*r, -1.6*r, 0.6*r)), 87.5*(r/2)**2, 2.0*r)
        area("Rim", center + Vector((0.4*r, 2.4*r, 1.6*r)), 150*(r/2)**2, 1.2*r)
        cam_d = bpy.data.cameras.new("Cam"); cam_d.type = 'ORTHO'; cam_d.ortho_scale = maxdim * 1.18
        cam = bpy.data.objects.new("Cam", cam_d); sc.collection.objects.link(cam); sc.camera = cam
        dist = maxdim * 4.0
        sc.render.resolution_x = o["check_res"]; sc.render.resolution_y = o["check_res"]; sc.render.resolution_percentage = 100
        sc.render.image_settings.file_format = 'PNG'
        try: sc.view_settings.view_transform = 'AgX'
        except Exception: sc.view_settings.view_transform = 'Filmic'
        sc.view_settings.look = 'None'
        sc.view_settings.exposure = 0.0
        for name, off in (("front", (0, -dist, 0)), ("three_quarter", (dist*0.62, -dist*0.78, dist*0.22)), ("back", (0, dist, 0))):
            cam.location = center + Vector(off); cam.rotation_euler = (center - cam.location).to_track_quat('-Z', 'Y').to_euler()
            sc.render.filepath = f"{o['prefix']}_checker_{name}.png"
            bpy.ops.render.render(write_still=True)
            print("RENDERED", sc.render.filepath)
    print("UV DONE %.1fs" % (time.time() - t0))

if __name__ == "__main__":
    main()

