"""Deterministic PBR map sanity pass + GLB material check for the Stage 8 bake.

Two modes (can be combined):

1. Map post-pass (before `08b_assemble`):
   python scripts/pbr_postpass.py --basecolor bake_basecolor.png --roughness bake_roughness.png \
       --metallic bake_metallic.png --ao cycles_ao_ao.png --out-dir 08_bake --report pbr_postpass_report.json \
       [--rules-json '{"skin_metal_scale":0.15,...}']

   Reads the baked base colour (semantic mask source), roughness, metallic and AO maps, then applies
   configurable, deterministic dielectric clean-up rules driven by the base-colour albedo:
     - crimson cloth / ember glow / warm skin are dielectric: their metallic is scaled down (0 by default for
       cloth and glow, 15 % kept for skin to tolerate edge pixels) and their roughness is clamped to a floor
       (cloth 0.70, glow 0.70, skin 0.50) so they do not read as polished metal.
     - neutral/dark armour pixels are left untouched: the UltraTex MR pass already separates them (metallic
       ~0.45, roughness ~0.54), only the material factors and MR conditioning had to be fixed elsewhere.
   Writes `bake_roughness_fixed.png` and `bake_metallic_fixed.png` next to the report (all 8-bit RGB PNGs with the
   value replicated to R=G=B, the same layout Load Image -> ApplyTextureToMesh reads as its first channel).
   `metal_noise_amplitude` (default 0.0) optionally adds deterministic high-frequency roughness variation on
   metallic pixels; leave at 0 to keep the model's baked detail.

2. GLB material check (after assembly, regression guard):
   python scripts/pbr_postpass.py --glb character_final_textured_lowpoly.glb --report pbr_glb_report.json

   Verifies the glTF material multiplies the packed ORM texture by 1.0 (`metallicFactor`/`roughnessFactor` must be
   1.0 or omitted when `metallicRoughnessTexture` is present) and that the ORM blue (metallic) channel is not all
   zero. Exits non-zero on failure. This is the check that would have caught the Blender placeholder-material
   `metallicFactor: 0` bug without rendering anything.

Rule keys (all optional, defaults shown):
  chroma_neutral_max 0.08, crimson_metal_scale 0.0, crimson_rough_floor 0.70,
  skin_metal_scale 0.15, skin_rough_floor 0.50, glow_metal_scale 0.0, glow_rough_floor 0.70,
  metal_noise_amplitude 0.0, noise_seed 0
"""
from __future__ import annotations

import argparse
import io
import json
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

DEFAULTS = {
    "chroma_neutral_max": 0.08,
    "crimson_metal_scale": 0.0, "crimson_rough_floor": 0.70,
    "skin_metal_scale": 0.15, "skin_rough_floor": 0.50,
    "glow_metal_scale": 0.0, "glow_rough_floor": 0.70,
    "metal_noise_amplitude": 0.0, "noise_seed": 0,
}


def _load_gray(path: Path, size=None) -> np.ndarray:
    im = Image.open(path).convert("L")
    if size and im.size != size:
        im = im.resize(size, Image.Resampling.BILINEAR)
    return np.asarray(im, dtype=np.float32) / 255.0


def _load_rgb(path: Path, size=None) -> np.ndarray:
    im = Image.open(path).convert("RGB")
    if size and im.size != size:
        im = im.resize(size, Image.Resampling.BILINEAR)
    return np.asarray(im, dtype=np.float32) / 255.0


def _save_gray_rgb(path: Path, value: np.ndarray) -> None:
    g = np.rint(np.clip(value, 0.0, 1.0) * 255.0).astype(np.uint8)
    Image.fromarray(np.stack([g, g, g], axis=-1), mode="RGB").save(path)


def _segments(base: np.ndarray, fg: np.ndarray, neutral_max: float):
    r, g, b = base[..., 0], base[..., 1], base[..., 2]
    ch = base.max(-1) - base.min(-1)
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    crimson = fg & (r > 0.18) & (r > g * 1.5) & (r > b * 1.3) & (ch > 0.10)
    glow = fg & ~crimson & (r > 0.55) & (g > 0.25) & (b < 0.45) & ((r - b) > 0.25)
    skin = fg & ~crimson & ~glow & (r > 0.22) & (r > g * 1.06) & (g > b * 1.02) & (ch > 0.04) & (ch < 0.25)
    neutral = fg & (ch < neutral_max) & (lum < 0.45)
    return {"crimson": crimson, "skin": skin, "glow": glow, "neutral": neutral}


def _stats(v, m):
    if not m.any():
        return None
    x = v[m]
    return {"mean": round(float(x.mean()), 4), "p50": round(float(np.median(x)), 4),
            "p95": round(float(np.percentile(x, 95)), 4), "max": round(float(x.max()), 4)}


def map_postpass(a) -> int:
    rules = dict(DEFAULTS)
    if a.rules_json:
        raw = json.loads(a.rules_json)
        rules.update({k: v for k, v in raw.items() if not k.startswith("_") and k != "enabled"})
    out_dir = Path(a.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rough = _load_gray(Path(a.roughness))
    metal = _load_gray(Path(a.metallic))
    H, W = rough.shape
    if metal.shape != (H, W):
        raise SystemExit(f"roughness/metallic resolution mismatch: {rough.shape} vs {metal.shape}")
    base = _load_rgb(Path(a.basecolor), size=(W, H))
    ao = _load_gray(Path(a.ao), size=(W, H)) if a.ao else np.ones((H, W), np.float32)
    fg = ao > 0.02
    seg = _segments(base, fg, float(rules["chroma_neutral_max"]))

    r0, m0 = rough.copy(), metal.copy()
    applied = {}
    for name in ("crimson", "skin", "glow"):
        mask = seg[name]
        if not mask.any():
            continue
        ms = float(rules[f"{name}_metal_scale"])
        rf = float(rules[f"{name}_rough_floor"])
        metal[mask] = np.clip(metal[mask] * ms, 0.0, 1.0)
        rough[mask] = np.maximum(rough[mask], rf)
        applied[name] = {"pixels": int(mask.sum()), "metal_scale": ms, "rough_floor": rf}

    amp = float(rules.get("metal_noise_amplitude", 0.0))
    if amp > 0.0:
        ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
        seed = float(rules.get("noise_seed", 0))
        n = np.modf(np.sin(xs * 12.9898 + ys * 78.233 + seed * 3.17) * 43758.5453)[0]
        target = seg["neutral"] & (m0 > 0.5)
        rough[target] = np.clip(rough[target] + amp * (n[target] * 2.0 - 1.0), 0.0, 1.0)
        applied["metal_noise"] = {"pixels": int(target.sum()), "amplitude": amp}

    rough = np.clip(rough, 0.0, 1.0)
    metal = np.clip(metal, 0.0, 1.0)
    out_r = out_dir / "bake_roughness_fixed.png"
    out_m = out_dir / "bake_metallic_fixed.png"
    _save_gray_rgb(out_r, rough)
    _save_gray_rgb(out_m, metal)

    report = {
        "stage": "pbr_postpass", "resolution": [W, H], "rules": rules, "applied": applied,
        "outputs": {"roughness": str(out_r.name), "metallic": str(out_m.name)},
        "foreground_fraction": round(float(fg.mean()), 4),
        "changed_pixels": {"roughness": int((np.abs(rough - r0) > 1e-4).sum()), "metallic": int((np.abs(metal - m0) > 1e-4).sum())},
        "overall": {
            "roughness_before": _stats(r0, fg), "roughness_after": _stats(rough, fg),
            "metallic_before": _stats(m0, fg), "metallic_after": _stats(metal, fg),
            "metallic_after_frac_gt_0.1": round(float((metal[fg] > 0.1).mean()), 4),
            "metallic_after_frac_gt_0.5": round(float((metal[fg] > 0.5).mean()), 4),
        },
        "segments": {},
    }
    for name, mask in seg.items():
        if not mask.any():
            continue
        report["segments"][name] = {
            "fraction_of_foreground": round(float(mask.sum() / max(int(fg.sum()), 1)), 4),
            "metallic_before": _stats(m0, mask), "metallic_after": _stats(metal, mask),
            "roughness_before": _stats(r0, mask), "roughness_after": _stats(rough, mask),
        }
    if a.report:
        Path(a.report).write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print("PBR_POSTPASS", json.dumps({
        "changed": report["changed_pixels"],
        "metallic_mean": [report["overall"]["metallic_before"]["mean"], report["overall"]["metallic_after"]["mean"]],
        "roughness_mean": [report["overall"]["roughness_before"]["mean"], report["overall"]["roughness_after"]["mean"]],
        "segments": {k: {"metal": [v["metallic_before"]["mean"], v["metallic_after"]["mean"]],
                         "rough": [v["roughness_before"]["mean"], v["roughness_after"]["mean"]]}
                     for k, v in report["segments"].items()}}))
    return 0


def glb_check(a) -> int:
    path = Path(a.glb)
    with open(path, "rb") as f:
        magic, ver, total = struct.unpack("<III", f.read(12))
        clen, ctype = struct.unpack("<II", f.read(8))
        js = json.loads(f.read(clen))
        blen, btype = struct.unpack("<II", f.read(8))
        buf = f.read(blen)
    mats = js.get("materials") or []
    report = {"stage": "pbr_glb_check", "glb": str(path.name), "ok": True, "problems": []}
    if not mats:
        report["ok"] = False
        report["problems"].append("no material in GLB")
    for i, m in enumerate(mats):
        pbr = m.get("pbrMetallicRoughness", {})
        mr_info = pbr.get("metallicRoughnessTexture")
        mf = float(pbr.get("metallicFactor", 1.0))
        rf = float(pbr.get("roughnessFactor", 1.0))
        entry = {"material": i, "metallicFactor": mf, "roughnessFactor": rf, "has_mr_texture": mr_info is not None,
                 "has_normal_texture": "normalTexture" in m, "occlusion_in_mr": bool(m.get("occlusionTexture") and mr_info is not None and m["occlusionTexture"]["index"] == mr_info["index"])}
        if mr_info is not None:
            if abs(mf - 1.0) > 1e-6:
                entry["problem"] = f"metallicFactor={mf} zeroes/scales the metallic channel of the ORM texture"
            if abs(rf - 1.0) > 1e-6:
                entry["problem"] = (entry.get("problem", "") + f" roughnessFactor={rf} scales the roughness channel").strip()
            tidx = mr_info["index"]
            source = js["textures"][tidx].get("source")
            if source is None:
                entry["problem"] = entry.get("problem", "ORM texture has no source image")
            else:
                bv = js["bufferViews"][js["images"][source]["bufferView"]]
                im = Image.open(io.BytesIO(buf[bv.get("byteOffset", 0): bv.get("byteOffset", 0) + bv["byteLength"]])).convert("RGB")
                arr = np.asarray(im, dtype=np.float32) / 255.0
                entry["orm_size"] = list(im.size)
                entry["orm_channels"] = {k: {"mean": round(float(arr[..., c].mean()), 4), "max": round(float(arr[..., c].max()), 4),
                                              "frac_gt_0.1": round(float((arr[..., c] > 0.1).mean()), 4)}
                                         for c, k in ((0, "R_occlusion"), (1, "G_roughness"), (2, "B_metallic"))}
                if arr[..., 2].max() <= 0.05:
                    entry["problem"] = (entry.get("problem", "") + " ORM blue (metallic) channel is empty").strip()
        else:
            entry["problem"] = "material has no metallicRoughnessTexture"
        if entry.get("problem"):
            report["problems"].append(f"material {i}: {entry['problem']}")
        report.setdefault("materials", []).append(entry)
    report["ok"] = not report["problems"]
    if a.report:
        Path(a.report).write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print("PBR_GLB_CHECK", json.dumps({"ok": report["ok"], "problems": report["problems"],
                                       "channels": {k: v.get("mean") for k, v in (report.get("materials", [{}])[0].get("orm_channels") or {}).items()}}))
    for p in report["problems"]:
        print("ERROR:", p)
    return 0 if report["ok"] else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--basecolor")
    ap.add_argument("--roughness")
    ap.add_argument("--metallic")
    ap.add_argument("--ao")
    ap.add_argument("--out-dir")
    ap.add_argument("--rules-json", default=None)
    ap.add_argument("--glb", default=None)
    ap.add_argument("--report", default=None)
    a = ap.parse_args()
    rc = 0
    map_mode = any((a.roughness, a.metallic, a.out_dir))
    if map_mode:
        if not (a.basecolor and a.roughness and a.metallic and a.out_dir):
            ap.error("map mode needs --basecolor --roughness --metallic --out-dir (and --ao for the foreground mask)")
        rc = max(rc, map_postpass(a))
    if a.glb:
        rc = max(rc, glb_check(a))
    if not map_mode and not a.glb:
        ap.error("nothing to do: give map inputs (--basecolor/--roughness/--metallic/--out-dir) and/or --glb")
    return rc


if __name__ == "__main__":
    sys.exit(main())
