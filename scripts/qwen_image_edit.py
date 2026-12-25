"""Qwen-Image-Edit-2511 Lightning (4-step) image editor for the local ComfyUI stack.

Uploads an input image, runs workflows/ImageEditQwen/graph/qwen_image_edit2511.json on a running ComfyUI
(127.0.0.1:8188 by default) with a free-form edit instruction, downloads the result, and can derive a
transparent PNG using ComfyUI's BiRefNet RemoveBackground node + JoinImageWithAlpha.

Examples:
  python scripts/qwen_image_edit.py --input in.png --prompt "Remove the red lines; keep everything else." --output out.png
  python scripts/qwen_image_edit.py --input logo.png --prompt-file edit.txt --output logo_rgba.png --transparent --raw-output logo_rgb.png
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TEMPLATE = ROOT / "workflows" / "ImageEditQwen" / "graph" / "qwen_image_edit2511.json"


def log(msg: str) -> None:
    print(msg, flush=True)


class Comfy:
    def __init__(self, port: int = 8188, host: str = "127.0.0.1") -> None:
        self.base = f"http://{host}:{port}"

    def get_json(self, path: str):
        with urllib.request.urlopen(self.base + path, timeout=30) as r:
            return json.loads(r.read().decode("utf-8"))

    def post_json(self, path: str, obj) -> dict:
        data = json.dumps(obj).encode("utf-8")
        req = urllib.request.Request(self.base + path, data=data, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode("utf-8"))

    def upload_image(self, path: Path, name: str | None = None) -> str:
        boundary = "----qwenedit" + uuid.uuid4().hex
        filename = name or f"qwen_edit_input_{path.stem}{path.suffix.lower()}"
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        parts: list[bytes] = []
        def field(k: str, v: str) -> None:
            parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode())
        field("overwrite", "true")
        field("type", "input")
        parts.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{filename}\"\r\n"
            f"Content-Type: {ctype}\r\n\r\n".encode() + path.read_bytes() + b"\r\n"
        )
        parts.append(f"--{boundary}--\r\n".encode())
        body = b"".join(parts)
        req = urllib.request.Request(
            self.base + "/upload/image", data=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode("utf-8"))["name"]

    def run(self, workflow: dict, timeout: float = 900.0) -> tuple[dict, float]:
        t0 = time.time()
        res = self.post_json("/prompt", {"prompt": workflow, "client_id": uuid.uuid4().hex})
        pid = res["prompt_id"]
        log(f"queued {pid}")
        while True:
            el = time.time() - t0
            if el > timeout:
                raise TimeoutError(f"prompt {pid} did not finish in {timeout}s")
            try:
                hist = self.get_json(f"/history/{pid}")
            except urllib.error.URLError:
                hist = {}
            if pid in hist:
                item = hist[pid]
                status = (item.get("status") or {}).get("status_str", "")
                if status == "error":
                    raise RuntimeError(f"workflow failed: {json.dumps(item.get('status'))[:800]}")
                if item.get("outputs"):
                    return item["outputs"], time.time() - t0
            time.sleep(1.0)

    def fetch_output(self, filename: str, subfolder: str, kind: str = "output") -> bytes:
        q = urllib.parse.urlencode({"filename": filename, "subfolder": subfolder, "type": kind})
        with urllib.request.urlopen(self.base + "/view?" + q, timeout=120) as r:
            return r.read()


def build_workflow(template: dict, image_name: str, prompt: str, negative: str, seed: int, steps: int, cfg: float,
                   prefix: str, transparent: bool, bg_model: str, bg_resolution: int) -> dict:
    wf = json.loads(json.dumps(template))
    wf["10"]["inputs"]["image"] = image_name
    wf["13"]["inputs"]["prompt"] = prompt
    wf["14"]["inputs"]["prompt"] = negative
    wf["17"]["inputs"]["seed"] = int(seed)
    wf["17"]["inputs"]["steps"] = int(steps)
    wf["17"]["inputs"]["cfg"] = float(cfg)
    wf["19"]["inputs"]["filename_prefix"] = prefix + "/raw"
    if transparent:
        wf["20"] = {"class_type": "LoadBackgroundRemovalModel", "inputs": {"bg_removal_name": bg_model}}
        wf["21"] = {"class_type": "RemoveBackground", "inputs": {"bg_removal_model": ["20", 0], "image": ["18", 0], "resolution": int(bg_resolution)}}
        # ComfyUI masks use 1 = selected foreground; JoinImageWithAlpha writes alpha = 1 - mask, so invert first
        wf["21b"] = {"class_type": "InvertMask", "inputs": {"mask": ["21", 0]}}
        wf["22"] = {"class_type": "JoinImageWithAlpha", "inputs": {"image": ["18", 0], "alpha": ["21b", 0]}}
        wf["23"] = {"class_type": "SaveImage", "inputs": {"images": ["22", 0], "filename_prefix": prefix + "/rgba"}}
    return wf


def save_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", required=True)
    ap.add_argument("--prompt", default="")
    ap.add_argument("--prompt-file", default="")
    ap.add_argument("--negative", default="")
    ap.add_argument("--output", required=True)
    ap.add_argument("--raw-output", default="")
    ap.add_argument("--transparent", action="store_true")
    ap.add_argument("--seed", type=int, default=2026122501)
    ap.add_argument("--steps", type=int, default=4)
    ap.add_argument("--cfg", type=float, default=1.0)
    ap.add_argument("--port", type=int, default=8188)
    ap.add_argument("--prefix", default="image_edit/edit")
    ap.add_argument("--bg-model", default="birefnet.safetensors")
    ap.add_argument("--bg-resolution", type=int, default=1024)
    ap.add_argument("--timeout", type=float, default=900.0)
    ap.add_argument("--workflow-template", default=str(DEFAULT_TEMPLATE))
    ap.add_argument("--save-workflow", default="")
    ap.add_argument("--no-resize", action="store_true", help="keep Qwen output size instead of matching input size")
    args = ap.parse_args()

    prompt = args.prompt
    if args.prompt_file:
        prompt = Path(args.prompt_file).read_text(encoding="utf-8").strip()
    if not prompt:
        ap.error("provide --prompt or --prompt-file")

    tpl = json.loads(Path(args.workflow_template).read_text(encoding="utf-8"))
    comfy = Comfy(args.port)
    info = comfy.get_json("/system_stats")
    log(f"ComfyUI {info['system']['comfyui_version']} · {info['devices'][0]['name']}")
    name = comfy.upload_image(Path(args.input))
    log(f"uploaded {Path(args.input).name} -> {name}")
    wf = build_workflow(tpl, name, prompt, args.negative, args.seed, args.steps, args.cfg, args.prefix,
                        args.transparent, args.bg_model, args.bg_resolution)
    if args.save_workflow:
        save_bytes(Path(args.save_workflow), json.dumps(wf, indent=1).encode("utf-8"))
    outputs, elapsed = comfy.run(wf, args.timeout)
    log(f"done in {elapsed:.1f}s")

    raw_img = outputs["19"]["images"][0]
    raw_bytes = comfy.fetch_output(raw_img["filename"], raw_img.get("subfolder", ""), raw_img.get("type", "output"))
    if args.raw_output:
        save_bytes(Path(args.raw_output), raw_bytes)
        log(f"raw -> {args.raw_output}")
    final_bytes = raw_bytes
    if args.transparent:
        rgba_img = outputs["23"]["images"][0]
        final_bytes = comfy.fetch_output(rgba_img["filename"], rgba_img.get("subfolder", ""), rgba_img.get("type", "output"))

    out_path = Path(args.output)
    save_bytes(out_path, final_bytes)
    if not args.no_resize:
        try:
            from PIL import Image
            src = Image.open(args.input)
            im = Image.open(out_path)
            if im.size != src.size:
                im = im.resize(src.size, Image.Resampling.LANCZOS)
                im.save(out_path)
                log(f"resized {im.size} -> input size {src.size}")
        except Exception as ex:  # pragma: no cover
            log(f"resize skipped: {ex}")
    meta = {
        "input": str(Path(args.input).resolve()), "output": str(out_path.resolve()),
        "transparent": bool(args.transparent), "seed": args.seed, "steps": args.steps, "cfg": args.cfg,
        "prompt": prompt, "negative": args.negative, "elapsed_s": round(elapsed, 2),
        "raw_file": raw_img["filename"], "comfyui_version": info["system"]["comfyui_version"],
    }
    try:
        from PIL import Image
        im = Image.open(out_path)
        meta["output_size"] = list(im.size)
        meta["mode"] = im.mode
    except Exception:
        pass
    save_bytes(out_path.with_suffix(out_path.suffix + ".json"), json.dumps(meta, indent=1).encode("utf-8"))
    log(f"saved {out_path} ({meta.get('output_size')} {meta.get('mode')})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
