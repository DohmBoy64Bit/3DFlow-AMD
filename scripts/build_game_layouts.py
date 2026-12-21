"""Write the UI layout specifications for the GodotGamePipeline ComfyUI workflows.

Usage: python scripts/build_game_layouts.py [--check]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_layouts as bl  # noqa: E402

ROOT = bl.ROOT
MODULE = ROOT / "workflows" / "GodotGamePipeline"
g = bl.g


def titles(overrides=None):
    base = {}
    if overrides:
        base.update(overrides)
    return base


SPECS = {}

SPECS[MODULE / "01_concept_qwen_image21"] = {
    "workflow": "01_concept_qwen_image21",
    "rows": [["g1"]],
    "groups": {"g1": g("01 · GAME CONCEPT — Qwen Image 2.1 text-to-image (1024², 25 steps, cfg 1.0)", "#31679e", range(1, 10))},
    "titles": {
        "1": "Qwen 2.1 UNet · int8_convrot", "2": "KV Cache · auto", "3": "CLIP · Qwen3-VL 8B int8", "4": "VAE · Qwen 2.1",
        "5": "Prompt · concept + negative (edit per asset)", "6": "Empty Latent 1024 × 1024", "7": "KSampler · 25 st · cfg 1",
        "8": "VAE Decode", "9": "SAVE · game/concepts/concept",
    },
}

SPECS[MODULE / "02_hero_tpose_qwen_edit2511"] = {
    "workflow": "02_hero_tpose_qwen_edit2511",
    "rows": [["g1", "g2", "g3"]],
    "groups": {
        "g1": g("02 · MODEL STACK — Qwen-Image-Edit-2511 int8 + Lightning 4-step LoRA", "#6f8f2e", ["1", "2", "3", "4", "5", "6"]),
        "g2": g("02 · INPUT — hero concept → Kontext scale → encode + prompts", "#9a8a2e", ["10", "11", "12", "13", "14", "15", "16"]),
        "g3": g("02 · T-POSE EDIT — 4 steps, cfg 1.0 → decode → save", "#1c8a8a", ["17", "18", "19"]),
    },
    "titles": {
        "1": "Edit-2511 UNet · int8_convrot", "2": "+ Lightning 4-step LoRA", "3": "AuraFlow shift 3.1", "4": "CFGNorm",
        "5": "CLIP · Qwen2.5-VL 7B", "6": "VAE · Qwen Image", "10": "Hero concept (cp_hero_concept.png)", "11": "Image Scale · Kontext",
        "12": "VAE Encode", "13": "Pos prompt · T-pose edit (proportions locked)", "14": "Neg prompt · generic constraints",
        "15": "Ref · timestep zero (pos)", "16": "Ref · timestep zero (neg)", "17": "KSampler · 4 st · cfg 1", "18": "VAE Decode",
        "19": "SAVE · game/hero/hero_tpose",
    },
}

_T_CORE = {
    "100": "Asset concept (cp_asset_input.png)", "101": "BiRefNet loader", "102": "Remove Background · 1024", "103": "Crop To Mask · 1024², pad 1.1",
    "104": "CLIP Vision · dino_v3_vit_l", "105": "TRELLIS.2 UNet · int8_convrot", "106": "VAE · shape bf16", "107": "Trellis2 Conditioning",
    "108": "Empty Trellis2 Latent Structure", "109": "CFG Override · 1.0 (0.667→1)", "110": "Rescale CFG · 0.7", "111": "Model Sampling SD3 · 5",
    "112": "KSampler · structure · 12 st", "113": "VAE Decode Structure · 32", "114": "CFG Override · 1.0 (0.769→1)", "115": "Rescale CFG · 0.5",
    "116": "Trellis2 Shape Stage · 512", "117": "KSampler · shape 512 · 12 st", "118": "Trellis2 Upsample Stage · 1024",
    "119": "KSampler · upsample · 8 st", "120": "VAE Decode Shape Trellis", "121": "Mesh Quad Reconstruct · 1024",
    "122": "WTiVo Watertight · 1024 / 1024", "123": "LODTailor high cap · 50k", "124": "LODTailor game low-poly · target tris",
    "125": "Unwrap Mesh · pec · 1536", "126": "Mesh Smooth Normals · 180°", "127": "High-poly → GLB (50k)", "128": "Low-poly → GLB (UV)",
    "129": "Bake Forger · normal only 2048", "130": "FLUX.2 klein 9B · int8", "131": "Block Sparse Attention · SLA 20%",
    "132": "+ Distill LoRA 0.5", "133": "+ UltraTex albedo LoRA", "134": "+ UltraTex MR LoRA", "135": "Empty prompt embedding",
    "136": "VAE · UltraTex FP32", "137": "Camera Orbit · 6 views", "138": "Render Mesh · world normals", "139": "Reference pad 512",
    "140": "Reference mask · BiRefNet", "141": "UltraTex Conditioning · extra views off", "142": "Empty Flux2 Latent · batch 6",
    "143": "KSampler albedo · 4 st · s1", "144": "VAE Decode albedo", "145": "Bake Texture From Views · 2048 (albedo)",
    "146": "KSampler MR · 8 st · s4", "147": "VAE Decode MR", "148": "Bake Texture From Views · 2048 (MR)", "149": "Split Image Channels",
    "150": "SAVE · basecolor 2048", "151": "SAVE · roughness 2048", "152": "SAVE · metallic 2048", "153": "SAVE · normal 2048",
    "154": "Apply Texture To Mesh · colour + MR + normal", "155": "SAVE · game/assets/asset_final",
}

SPECS[MODULE / "03_lowpoly_asset_trellis2_core"] = {
    "workflow": "03_lowpoly_asset_trellis2_core",
    "rows": [["g1", "g2"], ["g3"], ["g4", "g5"]],
    "groups": {
        "g1": g("03 · TRELLIS.2 — structure stage (12 st, cfg 7.5)", "#31679e", ["100", "101", "102", "103", "104", "105", "106", "107", "108", "109", "110", "111", "112", "113"]),
        "g2": g("03 · TRELLIS.2 — shape 512 → upsample 1024 → mesh", "#1c8a8a", ["114", "115", "116", "117", "118", "119", "120"]),
        "g3": g("03 · GAME MESH — clean → cap 50k → low-poly UV → normal bake", "#6a55b0", ["121", "122", "123", "124", "125", "126", "127", "128", "129"]),
        "g4": g("03 · CORETEX — FLUX.2 klein model + orbit normals + conditioning", "#6f8f2e", ["130", "131", "132", "133", "134", "135", "136", "137", "138", "139", "140", "141", "142"]),
        "g5": g("03 · CORETEX — albedo + MR bake 2048 → apply → GLB", "#a04a2f", ["143", "144", "145", "146", "147", "148", "149", "150", "151", "152", "153", "154", "155"]),
    },
    "titles": {k: v for k, v in _T_CORE.items() if v},
}

_T_MOD = {k: v for k, v in _T_CORE.items() if k in [str(i) for i in range(100, 130)]}
_T_MOD.update({
    "220": "SAVE · normal 2048 (Bake Forger)", "201": "UTX Unwrap Mesh UV · keep_existing 2048",
    "202": "UTX Configure Runtime", "203": "UTX Prepare Texture · front / foreground / 1024",
    "204": "FLUX.2 klein 9B · int8", "205": "VAE · UltraTex FP32", "206": "UTX Foreground Decoder", "207": "Empty prompt embedding",
    "208": "Generate views · albedo · 12 × 1024", "209": "Generate views · MR · 6 × 1024", "210": "UTX Fast Surface Baker · 2048",
    "211": "UTX Apply Materials · base/rough/metal", "212": "UTX Create 3D File", "213": "UTX Cache Cleaner", "214": "SAVE · game/assets/asset_final",
    "215": "SAVE · UltraTex-only GLB", "216": "SAVE · basecolor 2048", "217": "SAVE · roughness 2048", "218": "SAVE · metallic 2048",
    "219": "SAVE · albedo views",
})

SPECS[MODULE / "03b_lowpoly_asset_trellis2_modular"] = {
    "workflow": "03b_lowpoly_asset_trellis2_modular",
    "rows": [["g1", "g2"], ["g3"], ["g4", "g5"]],
    "groups": {
        "g1": g("03b · TRELLIS.2 — structure stage (12 st, cfg 7.5)", "#31679e", ["100", "101", "102", "103", "104", "105", "106", "107", "108", "109", "110", "111", "112", "113"]),
        "g2": g("03b · TRELLIS.2 — shape 512 → upsample 1024 → mesh", "#1c8a8a", ["114", "115", "116", "117", "118", "119", "120"]),
        "g3": g("03b · GAME MESH — clean → cap 50k → low-poly UV → normal bake", "#6a55b0", ["121", "122", "123", "124", "125", "126", "127", "128", "129"]),
        "g4": g("03b · ULTRATEX MODULAR — runtime + prepare (12 albedo / 6 MR views)", "#6f8f2e", ["201", "202", "203", "204", "205", "206", "207", "208", "209"]),
        "g5": g("03b · ULTRATEX MODULAR — bake 2048 → materials → GLB + maps", "#a04a2f", ["210", "211", "212", "213", "214", "215", "216", "217", "218", "219", "220"]),
    },
    "titles": _T_MOD,
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    bad = 0
    for base, spec in SPECS.items():
        path = base.parent / "layout" / (spec["workflow"] + ".json")
        text = json.dumps(spec, indent=1, ensure_ascii=False) + "\n"
        if a.check:
            if not path.is_file() or json.loads(path.read_text(encoding="utf-8")) != spec:
                print("OUT OF DATE:", path.relative_to(ROOT)); bad += 1
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            print("wrote", path.relative_to(ROOT))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
