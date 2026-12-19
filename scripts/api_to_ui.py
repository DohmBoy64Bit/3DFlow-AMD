"""Convert an API-format ComfyUI workflow to UI-format using live /object_info.

Usage: python scripts/api_to_ui.py <api_workflow.json> <out_ui_workflow.json> [--port 8188]
Rules: API input value [node_id, slot] -> link/socket; any other API input value -> widget value;
inputs absent from the API prompt -> schema default (socket if connection type, else widget).
Special: LOAD_3D widgets (Load3DAdvanced viewport_state) serialize as "" in UI workflows.
"""
import argparse
import json
import sys
import urllib.request
import uuid

CONNECTION = {"MODEL", "CLIP", "VAE", "CONDITIONING", "LATENT", "IMAGE", "MASK", "MESH", "FILE_3D", "FILE_3D_GLB", "FILE_3D_GLTF", "FILE_3D_OBJ",
              "FILE_3D_STL", "FILE_3D_FBX", "FILE_3D_PLY", "FILE_3D_USDZ", "FILE_3D_SPLAT", "FILE_3D_SPZ", "FILE_3D_KSPLAT", "FILE_3D_SPLAT_ANY",
              "FILE_3D_POINT_CLOUD_ANY", "LOAD3D_CAMERA", "LOAD3D_MODEL_INFO", "CAMERA_INFO_STATE", "SKINTOKENS_MODEL", "VECSHAPE_MODEL",
              "VECSHAPE_LATENTS", "BACKGROUND_REMOVAL", "MESH_PATH", "NOISE", "GUIDER", "SAMPLER", "SIGMAS", "UPSCALE_MODEL", "CLIP_VISION", "CONTROL_NET",
              "VIDEO", "WEBCAM", "AUDIO", "IMAGE_LIST"}


def is_conn_type(t):
    if not isinstance(t, str):
        return False
    if t in CONNECTION or t == "*":
        return True
    if "," in t:
        return all(p.strip() in CONNECTION or p.strip() == "*" for p in t.split(","))
    return False


def is_link(v):
    return isinstance(v, list) and len(v) == 2 and isinstance(v[0], str) and isinstance(v[1], (int, float))


def build(api, obj, wf_id=None):
    ids = sorted(api.keys(), key=lambda k: int(k) if k.isdigit() else 9999)
    idmap = {nid: int(nid) if nid.isdigit() else i + 1 for i, nid in enumerate(ids)}
    nodes = []
    for i, nid in enumerate(ids):
        n = api[nid]
        cls = n["class_type"]
        api_inputs = n.get("inputs", {})
        d = obj[cls]
        order = []
        for sec in ("required", "optional"):
            order += list(d.get("input_order", {}).get(sec, []))
        if not order:
            for sec in ("required", "optional"):
                order += list(d.get("input", {}).get(sec, {}).keys())
        order += [k for k in api_inputs if k not in order]   # dotted/autogrow extras
        inputs, widgets = [], []
        for name in order:
            spec = d.get("input", {}).get("required", {}).get(name) or d.get("input", {}).get("optional", {}).get(name)
            in_api = name in api_inputs
            val = api_inputs.get(name)
            if spec is None:
                if in_api and is_link(val):
                    inputs.append({"name": name, "type": "IMAGE", "link": None})
                continue
            t = spec[0]
            opts = spec[1] if len(spec) > 1 and isinstance(spec[1], dict) else {}
            if in_api:
                is_socket = is_link(val)
            else:
                is_socket = (not isinstance(t, list)) and is_conn_type(t) and t not in ("COMBO",)
                if t in ("INT", "FLOAT", "STRING", "BOOLEAN") and opts.get("force_input"):
                    is_socket = True
            if is_socket:
                inputs.append({"name": name, "type": t if isinstance(t, str) else "COMBO", "link": None})
                continue
            if in_api:
                wv = val
                if t == "LOAD_3D" and not isinstance(wv, str):
                    wv = ""
            elif isinstance(t, list):
                wv = opts.get("default", t[0] if t else None)
            elif t == "COMBO":
                wv = opts.get("default", (opts.get("options") or [None])[0])
            elif t == "COMFY_DYNAMICCOMBO_V3":
                wv = (opts.get("options") or [{}])[0].get("key")
            else:
                wv = opts.get("default")
            widgets.append(wv)
            if opts.get("control_after_generate"):
                widgets.append("fixed")
        num = idmap[nid]
        node = {"id": num, "type": cls, "pos": [200.0 * (i % 8), 200.0 * (i // 8)], "size": [320, 180], "flags": {}, "order": len(nodes),
                "mode": 0, "inputs": inputs, "outputs": [], "properties": {"Node name for S&R": cls}, "widgets_values": widgets}
        outs = d.get("output") or []
        names = d.get("output_name") or outs
        node["outputs"] = [{"name": (names[j] if j < len(names) and names[j] else f"out{j}"), "type": (outs[j] if not isinstance(outs[j], list) else "COMBO"),
                            "links": [], "slot_index": j} for j in range(len(outs))]
        nodes.append(node)
    node_by_id = {n["id"]: n for n in nodes}
    links = []
    lid = 0
    for nid in ids:
        tgt = node_by_id[idmap[nid]]
        for name, v in api[nid].get("inputs", {}).items():
            if not is_link(v) or v[0] not in idmap:
                continue
            lid += 1
            src = node_by_id[idmap[v[0]]]
            oslot = int(v[1])
            tslot = next((j for j, inp in enumerate(tgt["inputs"]) if inp["name"] == name), None)
            if tslot is None:
                tgt["inputs"].append({"name": name, "type": "IMAGE", "link": None})
                tslot = len(tgt["inputs"]) - 1
            ltype = src["outputs"][oslot]["type"] if oslot < len(src["outputs"]) else "*"
            tgt["inputs"][tslot]["link"] = lid
            if oslot < len(src["outputs"]):
                src["outputs"][oslot]["links"].append(lid)
            links.append([lid, src["id"], oslot, tgt["id"], tslot, ltype])
    return {"id": wf_id or str(uuid.uuid5(uuid.NAMESPACE_URL, "3dflow-" + str(len(nodes)))), "revision": 0, "last_node_id": max(node_by_id),
            "last_link_id": lid, "nodes": nodes, "links": links, "groups": [], "config": {},
            "extra": {"ds": {"scale": 0.5, "offset": [40, 40]}}, "version": 0.4}


def fetch_object_info(port=8188):
    return json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/object_info", timeout=120).read().decode())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("api_path")
    ap.add_argument("out_path")
    ap.add_argument("--port", type=int, default=8188)
    a = ap.parse_args()
    wf = build(json.load(open(a.api_path, encoding="utf-8")), fetch_object_info(a.port))
    json.dump(wf, open(a.out_path, "w", encoding="utf-8"), indent=1)
    print(f"wrote {a.out_path}: {len(wf['nodes'])} nodes, {len(wf['links'])} links")
