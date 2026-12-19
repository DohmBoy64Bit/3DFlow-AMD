"""Submit an API-format ComfyUI workflow and wait for completion; print outputs.

Usage:
  python comfy_run.py <workflow_api.json> [--port 8188] [--no-wait] [--timeout 7200] [--tag name]
                      [--blender-path PATH] [--subst OLD=NEW ...]
Also: --object-info <outfile> dumps /object_info; --validate <workflow.json> checks node classes/inputs exist.
--blender-path replaces every workflow input named "blender_path" whose value is "blender" (portable default)
with the given executable, so checked-in workflows never contain machine-specific paths.
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid


def http_json(url, data=None, timeout=30):
    req = urllib.request.Request(url, data=data)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def patch_workflow(wf, blender_path=None, subst=None):
    wf = json.loads(json.dumps(wf))
    for n in wf.values():
        if not isinstance(n, dict) or not isinstance(n.get("inputs"), dict):
            continue
        if blender_path and n["inputs"].get("blender_path") == "blender":
            n["inputs"]["blender_path"] = blender_path
        for old, new in (subst or {}).items():
            for k, v in list(n["inputs"].items()):
                if v == old:
                    n["inputs"][k] = new
    return wf


def submit(base, wf, tag=""):
    cid = str(uuid.uuid4())
    try:
        r = http_json(base + "/prompt", data=json.dumps({"prompt": wf, "client_id": cid}).encode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        print("PROMPT REJECTED:", e.code)
        print(body[:4000])
        raise SystemExit(1)
    pid = r.get("prompt_id")
    print(f"submitted {tag or 'workflow'} -> prompt_id {pid} (queue {r.get('number')})", flush=True)
    return pid


def wait(base, pid, timeout=7200, poll=2.0):
    t0 = time.time()
    while True:
        time.sleep(poll)
        if time.time() - t0 > timeout:
            print("TIMEOUT waiting for", pid)
            return False, {}
        try:
            h = http_json(f"{base}/history/{pid}")
        except Exception as e:
            print("poll error", e)
            continue
        if pid in h:
            entry = h[pid]
            st = entry.get("status", {})
            ok = st.get("status_str")
            print(f"status={ok} completed={st.get('completed')} elapsed={time.time()-t0:.1f}s", flush=True)
            outs = entry.get("outputs", {})
            for nid, out in outs.items():
                for key, vals in out.items():
                    if isinstance(vals, list):
                        for v in vals:
                            if isinstance(v, dict):
                                print(f"  output node {nid} [{key}]: {json.dumps(v)[:300]}")
                    elif isinstance(vals, (str, int, float, bool)):
                        print(f"  output node {nid} [{key}]: {str(vals)[:300]}")
            if ok != "success":
                for m in st.get("messages", [])[-8:]:
                    print("  msg:", json.dumps(m)[:500])
                return False, entry
            return True, entry


def run_workflow(wf, port=8188, timeout=7200, tag=""):
    base = f"http://127.0.0.1:{port}"
    pid = submit(base, wf, tag)
    ok, entry = wait(base, pid, timeout)
    if not ok:
        raise SystemExit(f"workflow failed: {tag or pid}")
    return entry


def validate_file(path, port=8188):
    wf = json.load(open(path, encoding="utf-8"))
    if "nodes" in wf and "links" in wf and not all(isinstance(v, dict) and "class_type" in v for v in wf.values()):
        print("ERROR: this looks like a UI-format workflow; convert to API format (class_type/inputs).")
        return 2
    info = http_json(f"http://127.0.0.1:{port}/object_info", timeout=120)
    bad = 0
    for nid, n in wf.items():
        ct = n.get("class_type")
        if ct not in info:
            print(f"MISSING node class {nid}: {ct}")
            bad += 1
            continue
        req = info[ct].get("input", {}).get("required", {})
        opts = info[ct].get("input", {}).get("optional", {})
        for k in n.get("inputs", {}):
            base_k = k.split(".")[0]
            if k not in req and k not in opts and base_k not in req and base_k not in opts:
                print(f"WARN {ct}#{nid}: input '{k}' not in schema. valid: {list(req)+list(opts)}")
    print("validate done, missing classes:", bad)
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("workflow", nargs="?")
    ap.add_argument("--port", type=int, default=8188)
    ap.add_argument("--no-wait", action="store_true")
    ap.add_argument("--timeout", type=int, default=7200)
    ap.add_argument("--tag", default="")
    ap.add_argument("--blender-path", default=None)
    ap.add_argument("--object-info", default=None)
    ap.add_argument("--validate", action="store_true")
    a = ap.parse_args()
    base = f"http://127.0.0.1:{a.port}"
    if a.object_info:
        info = http_json(base + "/object_info", timeout=120)
        with open(a.object_info, "w", encoding="utf-8") as f:
            json.dump(info, f)
        print(f"object_info: {len(info)} nodes -> {a.object_info}")
        return 0
    if a.validate:
        return validate_file(a.workflow, a.port)
    wf = json.load(open(a.workflow, encoding="utf-8"))
    if "nodes" in wf and "links" in wf and not all(isinstance(v, dict) and "class_type" in v for v in wf.values()):
        print("ERROR: this looks like a UI-format workflow; convert to API format (class_type/inputs).")
        return 2
    wf = patch_workflow(wf, a.blender_path)
    pid = submit(base, wf, a.tag or os.path.basename(a.workflow))
    if a.no_wait:
        return 0
    ok, _ = wait(base, pid, a.timeout)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
