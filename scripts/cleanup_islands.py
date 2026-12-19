"""Remove floating islands (< ratio of largest face-connected component), compact, verify manifoldness, save GLB.

Usage: python cleanup_islands.py <in.glb> <out.glb> [ratio=0.005]
"""
import sys, json, os
import numpy as np
import trimesh

def stats(m):
    e = m.edges_sorted
    ue, cnt = np.unique(e, axis=0, return_counts=True)
    cc = trimesh.graph.connected_components(m.face_adjacency, nodes=np.arange(len(m.faces)))
    sizes = sorted([len(c) for c in cc], reverse=True)
    return {"verts": int(len(m.vertices)), "faces": int(len(m.faces)),
            "boundary_edges": int((cnt == 1).sum()), "nonmanifold_edges": int((cnt > 2).sum()),
            "components": len(cc), "component_sizes": sizes[:10],
            "watertight": bool(m.is_watertight), "winding_consistent": bool(m.is_winding_consistent),
            "euler": int(m.euler_number), "extents": [round(float(x), 4) for x in m.extents]}

def main():
    inp, out = sys.argv[1], sys.argv[2]
    ratio = float(sys.argv[3]) if len(sys.argv) > 3 else 0.005
    m = trimesh.load(inp, process=False, force="mesh")
    before = stats(m)
    cc = trimesh.graph.connected_components(m.face_adjacency, nodes=np.arange(len(m.faces)))
    if cc:
        largest = max(len(c) for c in cc)
        keep = np.zeros(len(m.faces), dtype=bool)
        for c in cc:
            if len(c) >= max(1, int(largest * ratio)):
                keep[c] = True
        if not keep.all():
            m.update_faces(keep)
            m.remove_unreferenced_vertices()
    after = stats(m)
    m.export(out)
    res = {"input": inp, "output": out, "ratio": ratio, "before": before, "after": after, "out_mb": round(os.path.getsize(out) / 1e6, 2)}
    print(json.dumps(res, indent=1))
    with open(os.path.splitext(out)[0] + "_metrics.json", "w") as f:
        json.dump(res, f, indent=1)

if __name__ == "__main__":
    main()
