"""Qwen Image 2.1 generation (text-to-image or reference-image-guided) with optional transparent cutout.

Uses the local ComfyUI 0.49 stack: qwen_image_2.1_int8_convrot + QwenImage21Cache + qwen3vl_8b_int8_convrot +
qwen_image_2.1_vae_bf16 (same model stack as CharacterPipeline stage 01 and the A-pose edit 02a).
A reference image is optional; when given it is passed to TextEncodeQwenImage21 as images.image_1 so Qwen Image 2.1
generates a new image conditioned on it (e.g. a fresh logo based on an existing logo). `--transparent` appends the
core BiRefNet RemoveBackground -> InvertMask -> JoinImageWithAlpha chain to produce an RGBA PNG.

Examples:
  python scripts/qwen_image_generate.py --reference ref.png --prompt-file brief.txt --output new_logo.png --raw-output raw.png --transparent --size reference
  python scripts/qwen_image_generate.py --prompt "A clean vector logo ..." --output logo.png --transparent --width 1536 --height 1024
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from qwen_image_edit import Comfy, log, save_bytes  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TEMPLATE = ROOT / "workflows" / "ImageGenQwen" / "graph" / "qwen_image21_ref.json"


def parse_size(text: str):
    if not text or text.lower() in ("native", "none"):
        return None
    for sep in ("x", "X", ","):
        if sep in text:
            a, b = text.lower().split(sep, 1)
            return int(a), int(b)
    raise ValueError(f"bad size {text!r}; use WxH")


def build_workflow(tpl: dict, prompt: str, negative: str, seed: int, steps: int, cfg: float, resolution: int,
                   ref_names: list[str], width: int, height: int, prefix: str, transparent: bool,
                   bg_model: str, bg_resolution: int) -> dict:
    wf = json.loads(json.dumps(tpl))
    wf.pop("10", None)
    wf["5"]["inputs"]["prompt"] = prompt
    wf["5"]["inputs"]["negative_prompt"] = negative
    wf["5"]["inputs"]["resolution"] = int(resolution)
    wf["7"]["inputs"].update({"seed": int(seed), "steps": int(steps), "cfg": float(cfg)})
    wf["9"]["inputs"]["filename_prefix"] = prefix + "/raw"
    if ref_names:
        for i, ref_name in enumerate(ref_names):
            node_id = str(30 + i)
            wf[node_id] = {"class_type": "LoadImage", "inputs": {"image": ref_name}}
            wf["5"]["inputs"][f"images.image_{i + 1}"] = [node_id, 0]
        wf["5"]["inputs"]["vae"] = ["4", 0]
        wf["7"]["inputs"]["latent_image"] = ["5", 2]
    else:
        wf["5"]["inputs"].pop("vae", None)
        wf["5"]["inputs"]["images"] = {}
        wf["11"] = {"class_type": "EmptyLatentImage", "inputs": {"width": int(width), "height": int(height), "batch_size": 1}}
        wf["7"]["inputs"]["latent_image"] = ["11", 0]
    if transparent:
        wf["20"] = {"class_type": "LoadBackgroundRemovalModel", "inputs": {"bg_removal_name": bg_model}}
        wf["21"] = {"class_type": "RemoveBackground", "inputs": {"bg_removal_model": ["20", 0], "image": ["8", 0], "resolution": int(bg_resolution)}}
        # Comfy masks: 1 = selected foreground; JoinImageWithAlpha writes alpha = 1 - mask, so invert first
        wf["21b"] = {"class_type": "InvertMask", "inputs": {"mask": ["21", 0]}}
        wf["22"] = {"class_type": "JoinImageWithAlpha", "inputs": {"image": ["8", 0], "alpha": ["21b", 0]}}
        wf["23"] = {"class_type": "SaveImage", "inputs": {"images": ["22", 0], "filename_prefix": prefix + "/rgba"}}
    return wf


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--prompt", default="")
    ap.add_argument("--prompt-file", default="")
    ap.add_argument("--negative", default="")
    ap.add_argument("--reference", action="append", default=[], help="optional reference image for images.image_N (repeat for multiple refs; first ref sets output aspect)")
    ap.add_argument("--output", required=True)
    ap.add_argument("--raw-output", default="")
    ap.add_argument("--transparent", action="store_true")
    ap.add_argument("--seed", type=int, default=2026122501)
    ap.add_argument("--steps", type=int, default=25)
    ap.add_argument("--cfg", type=float, default=1.0)
    ap.add_argument("--resolution", type=int, default=1024, help="Qwen 2.1 reference resolution (area reference; 0 = native)")
    ap.add_argument("--width", type=int, default=1024, help="output width when no --reference is given")
    ap.add_argument("--height", type=int, default=1024, help="output height when no --reference is given")
    ap.add_argument("--size", default="reference", help="final WxH, 'reference' (match reference/input size), or 'native'")
    ap.add_argument("--port", type=int, default=8188)
    ap.add_argument("--prefix", default="image_gen/generated")
    ap.add_argument("--bg-model", default="birefnet.safetensors")
    ap.add_argument("--bg-resolution", type=int, default=1024)
    ap.add_argument("--matte-smoothstep", nargs=2, type=float, default=None, metavar=("LO", "HI"),
                    help="tighten the BiRefNet alpha: remap alpha through smoothstep(LO,HI) and unpremultiply RGB (e.g. 0.40 0.85 for crisp vector-logo edges)")
    ap.add_argument("--key-black", nargs=2, type=float, default=None, metavar=("LO", "HI"),
                    help="derive transparency from a pure-black generated background instead of BiRefNet: alpha = smoothstep(LO,HI) of max(R,G,B) and RGB unpremultiplied (e.g. 3 24 for flat logos on black)")
    ap.add_argument("--timeout", type=float, default=1800.0)
    ap.add_argument("--workflow-template", default=str(DEFAULT_TEMPLATE))
    ap.add_argument("--save-workflow", default="")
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
    ref_names: list[str] = []
    for ref in args.reference:
        name = comfy.upload_image(Path(ref))
        ref_names.append(name)
        log(f"uploaded reference {Path(ref).name} -> {name}")
    use_birefnet = args.transparent and args.key_black is None
    wf = build_workflow(tpl, prompt, args.negative, args.seed, args.steps, args.cfg, args.resolution,
                        ref_names, args.width, args.height, args.prefix, use_birefnet, args.bg_model, args.bg_resolution)
    if args.save_workflow:
        save_bytes(Path(args.save_workflow), json.dumps(wf, indent=1).encode("utf-8"))
    outputs, elapsed = comfy.run(wf, args.timeout)
    log(f"done in {elapsed:.1f}s")
    raw_img = outputs["9"]["images"][0]
    raw_bytes = comfy.fetch_output(raw_img["filename"], raw_img.get("subfolder", ""), raw_img.get("type", "output"))
    if args.raw_output:
        save_bytes(Path(args.raw_output), raw_bytes)
        log(f"raw -> {args.raw_output}")
    if use_birefnet:
        rgba_img = outputs["23"]["images"][0]
        final_bytes = comfy.fetch_output(rgba_img["filename"], rgba_img.get("subfolder", ""), rgba_img.get("type", "output"))
    else:
        final_bytes = raw_bytes
    out_path = Path(args.output)
    save_bytes(out_path, final_bytes)
    target_size = None
    if args.size.lower() == "reference" and args.reference:
        from PIL import Image
        target_size = Image.open(args.reference[0]).size
    elif args.size.lower() not in ("native", "reference"):
        target_size = parse_size(args.size)
    if target_size:
        from PIL import Image
        im = Image.open(out_path)
        if im.size != target_size:
            native = im.size
            im = im.resize(target_size, Image.Resampling.LANCZOS)
            im.save(out_path)
            log(f"resized {native} -> {target_size}")
    if args.transparent and args.key_black is not None:
        import numpy as np
        from PIL import Image
        lo, hi = args.key_black
        if hi <= lo:
            ap.error("--key-black LO must be smaller than HI")
        raw_rgb = np.asarray(Image.open(out_path).convert("RGB")).astype(np.float32)
        a2 = np.clip((raw_rgb.max(axis=2) - lo) / (hi - lo), 0.0, 1.0)
        straight = np.clip(raw_rgb / np.maximum(a2, 0.02)[:, :, None], 0, 255)
        straight = np.where(a2[:, :, None] > 0.01, straight, 0.0)
        out = np.concatenate([straight, a2[:, :, None] * 255.0], axis=2).astype(np.uint8)
        Image.fromarray(out, "RGBA").save(out_path)
        log(f"transparency keyed from black background with max(RGB) smoothstep({lo}, {hi}) + RGB unpremultiplied")
    if args.transparent and args.matte_smoothstep:
        import numpy as np
        from PIL import Image
        lo, hi = args.matte_smoothstep
        if hi <= lo:
            ap.error("--matte-smoothstep LO must be smaller than HI")
        im = Image.open(out_path).convert("RGBA")
        arr = np.asarray(im).astype(np.float32)
        a = arr[:, :, 3] / 255.0
        rgb = arr[:, :, :3]
        a2 = np.clip((a - lo) / (hi - lo), 0.0, 1.0)
        straight = np.clip(rgb / np.maximum(a2, 1e-3)[:, :, None], 0, 255)
        straight = np.where(a2[:, :, None] > 0.01, straight, 0.0)
        out = np.concatenate([straight, a2[:, :, None] * 255.0], axis=2).astype(np.uint8)
        Image.fromarray(out, "RGBA").save(out_path)
        log(f"matte tightened with smoothstep({lo}, {hi}) + RGB unpremultiplied")
    meta = {
        "output": str(out_path.resolve()), "reference": str(Path(args.reference[0]).resolve()) if args.reference else None,
        "references": [str(Path(r).resolve()) for r in args.reference],
        "matte_smoothstep": args.matte_smoothstep, "key_black": args.key_black,
        "transparent": bool(args.transparent), "seed": args.seed, "steps": args.steps, "cfg": args.cfg,
        "resolution": args.resolution, "prompt": prompt, "negative": args.negative,
        "elapsed_s": round(elapsed, 2), "raw_file": raw_img["filename"],
        "comfyui_version": info["system"]["comfyui_version"],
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
