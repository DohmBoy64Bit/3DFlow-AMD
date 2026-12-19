"""Lay out UI-format ComfyUI workflows professionally in the live ComfyUI frontend (headless Edge/Chromium via Playwright).

Usage:
  python scripts/layout_ui.py --all [--port 8188]          # every workflow that has a layout spec
  python scripts/layout_ui.py --pipeline CharacterPipeline --workflow 07_texture
  python scripts/layout_ui.py --list

For each workflow:
  API JSON  workflows/<Pipeline>/api/<name>.json      -> converted with /object_info (scripts/api_to_ui.py)
  spec      workflows/<Pipeline>/layout/<name>.json   -> coloured groups (title, colour, member node ids), row arrangement, titles
  output    workflows/<Pipeline>/ui/<name>.json       -> UI workflow for ComfyUI (also copied to comfyui/user/default/workflows/)
  preview   previews/ui/<name>.png                    -> screenshot of the laid-out graph

Algorithm: load -> settle -> measure real node sizes (computeSize) -> inside every group build the flow lanes
(weakly connected components of the group's links, left-to-right by longest-path layer, barycenter ordering) ->
place groups in the spec's rows -> reload -> re-measure until sizes are stable -> verify (no overlaps, every node inside
its group, group titles fit) -> fit view -> screenshot -> serialize.
"""
from __future__ import annotations

import argparse
import base64
import copy
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from flowlib import ROOT, load_config  # noqa: E402
import api_to_ui  # noqa: E402


class Block:
    def __init__(self, w, h, place):
        self.w, self.h, self.place = w, h, place


def compute_layout(spec, sizes, edges):
    """Return POS {node_id: (x, y)} and group bounds {key: (x, y, w, h)}."""
    POS = {}
    PAD, PAD_TOP, GAP_X, GAP_Y = 46, 80, 120, 132
    NODE_GAP, LANE_GAP, COL_GAP = 30, 44, 46

    def node_block(i):
        w, h = sizes[i]
        return Block(w, h, lambda dx, dy, i=i: POS.__setitem__(i, (dx, dy)))

    def key_of(i):
        return int(i) if str(i).isdigit() else 10 ** 6

    def group_block(key, g):
        members = [str(n) for n in g["nodes"]]
        mset = set(members)
        me = {a: set(b for b in edges.get(a, ()) if b in mset) for a in members}
        rev = {a: set() for a in members}
        for a, bs in me.items():
            for b in bs:
                rev[b].add(a)
        # weakly connected components (lanes)
        seen, comps = set(), []
        for m in sorted(members, key=key_of):
            if m in seen:
                continue
            stack, comp = [m], []
            seen.add(m)
            while stack:
                x = stack.pop()
                comp.append(x)
                for y in me[x] | rev[x]:
                    if y not in seen:
                        seen.add(y)
                        stack.append(y)
            comps.append(sorted(comp, key=key_of))
        # keep lanes ordered by their smallest node id; nodes of a lane grouped by layer
        lane_blocks = []
        for comp in comps:
            cset = set(comp)
            # longest-path layering within the component
            layer = {}
            def depth(n, guard=0):
                if n in layer:
                    return layer[n]
                preds = [p for p in rev[n] if p in cset]
                layer[n] = 0 if not preds or guard > len(comp) else 1 + max(depth(p, guard + 1) for p in preds)
                return layer[n]
            for n in comp:
                depth(n)
            cols = {}
            for n in comp:
                cols.setdefault(layer[n], []).append(n)
            layers = sorted(cols)
            ordered = []
            prev_pos = {}
            for L in layers:
                col = cols[L]
                def bary(n):
                    ps = [p for p in rev[n] if p in cset and p in prev_pos]
                    return (sum(prev_pos[p] for p in ps) / len(ps)) if ps else key_of(n)
                col.sort(key=lambda n: (bary(n), key_of(n)))
                ordered.append(col)
                for idx, n in enumerate(col):
                    prev_pos[n] = idx
            col_items, xx, lane_h = [], 0.0, 0.0
            for col in ordered:
                yy, cw = 0.0, 0.0
                items = []
                for n in col:
                    b = node_block(n)
                    items.append((b, yy))
                    yy += b.h + NODE_GAP
                    cw = max(cw, b.w)
                col_items.append((items, xx))
                xx += cw + COL_GAP
                lane_h = max(lane_h, yy - NODE_GAP)
            lane_w = xx - COL_GAP
            def place_lane(dx, dy, col_items=col_items):
                for items, cx in col_items:
                    for b, cy in items:
                        b.place(dx + cx, dy + cy)
            lane_blocks.append((Block(lane_w, lane_h, place_lane), lane_w))
        # stack lanes vertically inside the group
        offsets, yy, gw = [], 0.0, 0.0
        for lb, lw in lane_blocks:
            offsets.append(yy)
            yy += lb.h + LANE_GAP
            gw = max(gw, lw)
        gh = yy - LANE_GAP if lane_blocks else 0.0
        return Block(gw, gh, lambda dx, dy: [lb.place(dx, dy + off_y) for (lb, _), off_y in zip(lane_blocks, offsets)])

    blocks = {k: group_block(k, spec["groups"][k]) for k in spec["groups"]}
    gbounds = {}
    y = 0.0
    for row in spec["rows"]:
        x, row_h = 0.0, 0.0
        for k in row:
            b = blocks[k]
            # place() is relative; group calls happen with absolute offsets below
            gbounds[k] = [x, y, b.w + 2 * PAD, b.h + PAD_TOP + PAD]
            row_h = max(row_h, b.h + PAD_TOP + PAD)
            x += b.w + 2 * PAD + GAP_X
        y += row_h + GAP_Y
    # place groups at their absolute origins
    for k in spec["groups"]:
        gx, gy, gw, gh = gbounds[k]
        blocks[k].place(gx + PAD, gy + PAD_TOP)
    return POS, gbounds


def _fit_font(title, gw, base=30):
    est = sum(0.36 if ch == " " else (0.9 if ch in "—·→×" else 0.58) for ch in title) * base
    return base if est <= gw - 26 else max(18, int(base * (gw - 26) / est))


def apply_layout(ui, spec, sizes, POS, gbounds):
    by = {str(n["id"]): n for n in ui["nodes"]}
    color_of = {k: spec["groups"][k]["color"] for k in spec["groups"]}
    member_of = {str(n): k for k in spec["groups"] for n in spec["groups"][k]["nodes"]}
    missing = [n for n in by if n not in member_of]
    if missing:
        print("WARNING: nodes not in any layout group (left unplaced):", missing)
    for i, k in member_of.items():
        if i not in by:
            print(f"WARNING: layout refers to unknown node {i} in group {k}")
            continue
        n = by[i]
        px, py = POS[i]
        w, h = sizes[i]
        n["pos"] = [round(px, 1), round(py, 1)]
        n["size"] = [round(w, 1), round(h, 1)]
        n["title"] = spec.get("titles", {}).get(i, n.get("title") or n["type"])
        n["color"] = color_of[k]
    ui["groups"] = [{"id": gi + 1, "title": spec["groups"][k]["title"], "color": spec["groups"][k]["color"],
                     "bounding": [round(gbounds[k][0], 1), round(gbounds[k][1], 1), round(gbounds[k][2], 1), round(gbounds[k][3], 1)],
                     "font_size": _fit_font(spec["groups"][k]["title"], gbounds[k][2]), "flags": {}}
                    for gi, k in enumerate(spec["groups"])]
    ui["extra"] = {"ds": {"scale": 0.5, "offset": [40, 40]}}


def layout_one(page, name, api_path, spec_path, out_ui_path, shot_path, user_wf_path, obj):
    api = json.loads(api_path.read_text(encoding="utf-8"))
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    # every node must belong to exactly one group
    all_ids = [str(n) for n in spec["groups"] and [x for k in spec["groups"] for x in spec["groups"][k]["nodes"]]]
    dups = sorted({i for i in all_ids if all_ids.count(i) > 1}, key=lambda s: int(s) if s.isdigit() else 0)
    if dups:
        raise SystemExit(f"{name}: nodes in more than one group: {dups}")
    ui = api_to_ui.build(api, obj, wf_id=f"3dflow-{name}")
    edges = {}
    for lid, src, oslot, dst, tslot, ltype in ui["links"]:
        edges.setdefault(str(src), []).append(str(dst))

    def load(wf, wait=2.0):
        page.evaluate("async (wf) => { await window.app.loadGraphData(wf); }", wf)
        time.sleep(wait)

    def live_sizes():
        raw = page.evaluate("""() => window.app.graph._nodes.map(n => ({id:String(n.id),
            w: Math.max(n.size[0], n.computeSize ? n.computeSize()[0] : 0), h: Math.max(n.size[1], n.computeSize ? n.computeSize()[1] : 0)}))""")
        return {r["id"]: (float(r["w"]), float(r["h"])) for r in raw}

    ui0 = copy.deepcopy(ui)
    ui0["groups"] = []
    for n in ui0["nodes"]:
        n.pop("size", None)
        n.pop("title", None)
        n.pop("color", None)
    load(ui0, 2.2)
    sizes = live_sizes()
    missing = [i for k in spec["groups"] for i in map(str, spec["groups"][k]["nodes"]) if i not in sizes]
    if missing:
        print(f"{name}: WARNING nodes missing in live graph: {missing}")
    POS, gbounds = compute_layout(spec, sizes, edges)
    apply_layout(ui, spec, sizes, POS, gbounds)
    for it in range(3):
        load(ui, 2.2)
        live = live_sizes()
        diff = {k: (round(sizes[k][0]), round(sizes[k][1]), round(live[k][0]), round(live[k][1]))
                for k in sizes if k in live and (abs(sizes[k][0] - live[k][0]) > 1 or abs(sizes[k][1] - live[k][1]) > 1)}
        if not diff:
            break
        sizes = live
        POS, gbounds = compute_layout(spec, sizes, edges)
        apply_layout(ui, spec, sizes, POS, gbounds)
    chk = page.evaluate("""() => {
        const nodes = window.app.graph._nodes.map(n => ({id:String(n.id), x:n.pos[0], y:n.pos[1], w:n.size[0], h:n.size[1], t:n.title}));
        const overlaps = [];
        for (let i=0;i<nodes.length;i++) for (let j=i+1;j<nodes.length;j++){ const a=nodes[i],b=nodes[j]; if (a.x<b.x+b.w && b.x<a.x+a.w && a.y<b.y+b.h && b.y<a.y+a.h) overlaps.push([a.id,b.id]); }
        const groups = window.app.graph._groups.map(g => ({t:g.title, b:g._bounding, fs:g.font_size}));
        const outside = [];
        for (const n of nodes) if (!groups.some(g => n.x>=g.b[0]-1 && n.y>=g.b[1]-1 && n.x+n.w<=g.b[0]+g.b[2]+1 && n.y+n.h<=g.b[1]+g.b[3]+1)) outside.push([n.id, n.t]);
        const cv = document.createElement('canvas').getContext('2d');
        const titleFit = [];
        const defFont = (window.LiteGraph && window.LiteGraph.DEFAULT_GROUP_FONT) || 24;
        for (const g of groups) { const fsz = g.fs || defFont; cv.font = `bold ${Math.round(fsz)}px Arial`; const tw = cv.measureText(g.t).width; if (tw > g.b[2]-16) titleFit.push({t:g.t.slice(0,34), tw:Math.round(tw), gw:Math.round(g.b[2]), fsz}); }
        return {nodes:nodes.length, links: window.app.graph.links ? Object.keys(window.app.graph.links).length : -1, groups: groups.length, overlaps, outside, titleFit};
    }""")
    page.evaluate("""() => {
        let minx=1e9,miny=1e9,maxx=-1e9,maxy=-1e9;
        for (const g of window.app.graph._groups) { const b=g._bounding; minx=Math.min(minx,b[0]); miny=Math.min(miny,b[1]); maxx=Math.max(maxx,b[0]+b[2]); maxy=Math.max(maxy,b[1]+b[3]); }
        const c = window.app.canvas, ds = c.ds, dpr = window.devicePixelRatio || 1;
        const vw = c.canvas.width / dpr, vh = c.canvas.height / dpr, bw = maxx-minx, bh = maxy-miny;
        const scale = Math.min((vw-48)/bw, (vh-48)/bh);
        ds.scale = scale; ds.offset[0] = -minx + (vw/scale - bw)/2; ds.offset[1] = -miny + (vh/scale - bh)/2;
        window.app.graph.setDirtyCanvas(true, true);
    }""")
    time.sleep(0.7)
    page.evaluate("() => { window.app.canvas.draw(true, true); }")
    time.sleep(0.3)
    data_url = page.evaluate("() => document.querySelector('#graph-canvas').toDataURL('image/png')")
    shot_path.parent.mkdir(parents=True, exist_ok=True)
    shot_path.write_bytes(base64.b64decode(data_url.split(",", 1)[1]))
    ser = page.evaluate("() => window.app.graph.serialize()")
    ser.setdefault("extra", {})["ds"] = {"scale": 0.5, "offset": [40, 40]}
    out_ui_path.parent.mkdir(parents=True, exist_ok=True)
    out_ui_path.write_text(json.dumps(ser, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    if user_wf_path:
        user_wf_path.parent.mkdir(parents=True, exist_ok=True)
        user_wf_path.write_text(json.dumps(ser, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    ok = not chk["overlaps"] and not chk["outside"] and not chk["titleFit"]
    print(f"{name}: nodes={chk['nodes']} links={chk['links']} groups={chk['groups']} overlaps={len(chk['overlaps'])} "
          f"outside={len(chk['outside'])} titleOverflow={len(chk['titleFit'])} -> {'OK' if ok else 'CHECK'}")
    if not ok:
        print("   details:", json.dumps({k: chk[k] for k in ('overlaps', 'outside', 'titleFit')})[:700])
    return ok


def discover():
    items = []
    for spec_path in sorted((ROOT / "workflows").glob("*/layout/*.json")):
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        pipeline = spec_path.parent.parent
        name = spec["workflow"]
        items.append({"pipeline": pipeline.name, "name": name, "spec": spec_path,
                      "api": pipeline / "api" / f"{name}.json",
                      "ui": pipeline / "ui" / f"{name}.json"})
    return items


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--pipeline", default=None)
    ap.add_argument("--workflow", default=None)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--port", type=int, default=None)
    ap.add_argument("--keep-open", action="store_true")
    a = ap.parse_args()
    cfg = load_config()
    port = a.port or int(cfg.get("port", 8188))
    items = discover()
    if a.list:
        for it in items:
            print(f"{it['pipeline']}/{it['name']}")
        return 0
    if a.pipeline:
        items = [it for it in items if it["pipeline"] == a.pipeline]
    if a.workflow:
        items = [it for it in items if it["name"] == a.workflow]
    if not items:
        print("no workflows matched")
        return 1
    obj = api_to_ui.fetch_object_info(port)
    missing = sorted({n["class_type"] for it in items for n in json.loads(it["api"].read_text(encoding="utf-8")).values()} - set(obj))
    if missing:
        print("MISSING node classes on the server:", missing)
        return 2
    from playwright.sync_api import sync_playwright
    comfy_user = Path(cfg["comfyui_dir"]) / "user" / "default" / "workflows"
    all_ok = True
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="msedge", headless=True, args=["--window-size=1920,1080"])
        except Exception:
            browser = p.chromium.launch(headless=True, args=["--window-size=1920,1080"])
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.goto(f"http://127.0.0.1:{port}", wait_until="domcontentloaded", timeout=60000)
        for _ in range(90):
            if page.evaluate("() => !!(window.app && window.app.graph && window.LiteGraph && typeof window.app.loadGraphData === 'function')"):
                break
            time.sleep(0.5)
        time.sleep(1.2)
        for it in items:
            if not it["api"].is_file():
                print("skip (no API file):", it["name"])
                all_ok = False
                continue
            ok = layout_one(page, it["name"], it["api"], it["spec"], it["ui"],
                            ROOT / "previews" / "ui" / f"{it['name']}.png",
                            comfy_user / it["pipeline"] / f"{it['name']}.json", obj)
            all_ok = all_ok and ok
        browser.close()
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
