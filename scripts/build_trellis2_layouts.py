"""Write the UI layout specifications for the CharacterPipeline-Trellis2 module (+ mirror shared UI files).

Usage: python scripts/build_trellis2_layouts.py [--check]

The nine shared stages reuse the exact CharacterPipeline layout specs and UI files (identical graphs). The four
TRELLIS.2 stage-3 workflows get their own specs below; scripts/layout_ui.py --pipeline CharacterPipeline-Trellis2
turns them into UI workflows against a live ComfyUI server.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_layouts as bl  # noqa: E402
from build_trellis2_workflows import MODULE, MAIN_PIPE, SHARED  # noqa: E402

g = bl.g


def g23():
    return g("3 · FINISH — Remesh 768 → Decimate 700k → smooth normals", "#6a55b0", [23, 24, 25, 26])


def paint_group(nodes):
    return g("built-in painter — texture slat → voxel colours → UV + voxel bake", "#a04a2f", nodes)


PAINT_TITLES = {
    "27": "Trellis2 Texture Stage · shape latent → texture slat", "28": "KSampler · 12 st · cfg 1 · s43",
    "29": "VAE Decode Texture Trellis · voxel colours", "30": "Unwrap Mesh · pec · 2048",
    "31": "Bake Texture From Voxel · 2048 (base colour/metallic/roughness)", "32": "Apply Texture To Mesh",
    "33": "SAVE · trellis2/03_trellis2/textured",
}
COMMON_TITLES = {
    "1": "CLIP Vision · dino_v3_vit_l", "2": "TRELLIS.2 UNet · int8_convrot", "3": "VAE · shape bf16",
    "4": "VAE · texture bf16", "5": "BiRefNet loader", "6": "Upload / pick image (cp_trellis2_input.png)",
    "7": "Remove Background · 1024", "8": "Crop To Mask · 1024², pad 1.1, black", "9": "Trellis2 Conditioning",
    "10": "CFG Override · 1.0 (0.667→1)", "11": "Rescale CFG · 0.7", "12": "Model Sampling SD3 · shift 5",
    "13": "Empty Trellis2 Latent Structure", "14": "KSampler · structure · 12 st · s56",
    "15": "VAE Decode Structure · 32", "16": "CFG Override · 1.0 (0.769→1)", "17": "Rescale CFG · 0.5",
    "18": "Trellis2 Shape Stage · 512", "19": "KSampler · shape 512 · 20 st · s42",
    "20": "Trellis2 Upsample Stage · 1024", "21": "KSampler · upsample 1024 · 12 st · s42",
    "22": "VAE Decode Shape Trellis", "23": "Remesh Mesh · res 768 · solid",
    "24": "Decimate Mesh · 700k · midpoint", "25": "Mesh Smooth Normals · 180°",
    "26": "SAVE · trellis2/03_trellis2/mesh",
}

G_IN = lambda: g("3 · INPUT + ENCODERS — BiRefNet mask → crop 1024² → Trellis2 conditioning", "#9a8a2e",
                 [1, 2, 3, 5, 6, 7, 8, 9, 4])
G_STRUCT = lambda: g("3a · STRUCTURE — sparse 32-cell voxel grid (12 st, cfg 7.5)", "#31679e", [10, 11, 12, 13, 14, 15])
G_SHAPE = lambda: g("3b · SHAPE 512 — shape stage (20 st, cfg 7.5)", "#1c8a8a", [16, 17, 18, 19, 22])
G_UP = lambda: g("3c · UPSAMPLE 1024 — cascade 512 → 1024 (12 st, cfg 7.5)", "#2f8a4a", [20, 21])


def build_specs() -> dict:
    specs = {}
    for name in SHARED:
        specs[MODULE / "layout" / f"{name}.json"] = bl.SPECS[MAIN_PIPE / name]
    base = {"workflow": None, "rows": None, "groups": {}, "titles": {}}

    s = dict(base, workflow="03a_trellis2_coarse_mesh", rows=[["g1", "g2"], ["g3", "g4"]],
             groups={"g1": g("3 · INPUT + ENCODERS — BiRefNet mask → crop 1024² → Trellis2 conditioning", "#9a8a2e", [1, 2, 3, 5, 6, 7, 8, 9]),
                     "g2": g("3a · STRUCTURE — sparse 32-cell voxel grid (12 st, cfg 7.5)", "#31679e", [10, 11, 12, 13, 14, 15]),
                     "g3": g("3b · SHAPE 512 — shape stage (20 st, cfg 7.5)", "#1c8a8a", [16, 17, 18, 19, 22]),
                     "g4": g("3 · FINISH — Remesh 768 → Decimate 700k → smooth normals", "#6a55b0", [23, 24, 25, 26])},
             titles=dict(COMMON_TITLES))
    s["titles"].update({"6": "Upload / pick image (cp_trellis2_input.png)", "26": "SAVE · trellis2/03_trellis2/mesh"})
    specs[MODULE / "layout" / "03a_trellis2_coarse_mesh.json"] = s

    s = dict(base, workflow="03b_trellis2_full_mesh", rows=[["g1", "g2"], ["g3", "g4"], ["g5"]],
             groups={"g1": g("3 · INPUT + ENCODERS — BiRefNet mask → crop 1024² → Trellis2 conditioning", "#9a8a2e", [1, 2, 3, 5, 6, 7, 8, 9]),
                     "g2": g("3a · STRUCTURE — sparse 32-cell voxel grid (12 st, cfg 7.5)", "#31679e", [10, 11, 12, 13, 14, 15]),
                     "g3": g("3b · SHAPE 512 — shape stage (20 st, cfg 7.5)", "#1c8a8a", [16, 17, 18, 19]),
                     "g4": g("3c · UPSAMPLE 1024 — cascade 512 → 1024 (12 st) + decode", "#2f8a4a", [20, 21, 22]),
                     "g5": g("3 · FINISH — Remesh 768 → Decimate 700k → smooth normals", "#6a55b0", [23, 24, 25, 26])},
             titles=dict(COMMON_TITLES))
    specs[MODULE / "layout" / "03b_trellis2_full_mesh.json"] = s

    paint_g = g("3d · BUILT-IN PAINTER — texture slat → voxel colours → UV + voxel bake 2048", "#a04a2f",
                [27, 28, 29, 30, 31, 32, 33])
    s = dict(base, workflow="03c_trellis2_coarse_builtin_paint", rows=[["g1", "g2"], ["g3", "g4", "g5"]],
             groups={"g1": g("3 · INPUT + ENCODERS — BiRefNet mask → crop 1024² → Trellis2 conditioning", "#9a8a2e", [1, 2, 3, 4, 5, 6, 7, 8, 9]),
                     "g2": g("3a · STRUCTURE — sparse 32-cell voxel grid (12 st, cfg 7.5)", "#31679e", [10, 11, 12, 13, 14, 15]),
                     "g3": g("3b · SHAPE 512 — shape stage (20 st, cfg 7.5)", "#1c8a8a", [16, 17, 18, 19, 22]),
                     "g4": g("3 · FINISH — Remesh 768 → Decimate 700k → smooth normals", "#6a55b0", [23, 24, 25, 26]),
                     "g5": paint_g},
             titles=dict(COMMON_TITLES, **PAINT_TITLES))
    specs[MODULE / "layout" / "03c_trellis2_coarse_builtin_paint.json"] = s

    s = dict(base, workflow="03d_trellis2_full_builtin_paint", rows=[["g1", "g2"], ["g3", "g4"], ["g5", "g6"]],
             groups={"g1": g("3 · INPUT + ENCODERS — BiRefNet mask → crop 1024² → Trellis2 conditioning", "#9a8a2e", [1, 2, 3, 4, 5, 6, 7, 8, 9]),
                     "g2": g("3a · STRUCTURE — sparse 32-cell voxel grid (12 st, cfg 7.5)", "#31679e", [10, 11, 12, 13, 14, 15]),
                     "g3": g("3b · SHAPE 512 — shape stage (20 st, cfg 7.5)", "#1c8a8a", [16, 17, 18, 19]),
                     "g4": g("3c · UPSAMPLE 1024 — cascade 512 → 1024 (12 st) + decode", "#2f8a4a", [20, 21, 22]),
                     "g5": g("3 · FINISH — Remesh 768 → Decimate 700k → smooth normals", "#6a55b0", [23, 24, 25, 26]),
                     "g6": paint_g},
             titles=dict(COMMON_TITLES, **PAINT_TITLES))
    specs[MODULE / "layout" / "03d_trellis2_full_builtin_paint.json"] = s
    return specs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    bad = 0
    for path, spec in build_specs().items():
        text = json.dumps(spec, indent=1, ensure_ascii=False) + "\n"
        if a.check:
            if not path.is_file() or json.loads(path.read_text(encoding="utf-8")) != spec:
                print("OUT OF DATE:", path.relative_to(bl.ROOT))
                bad += 1
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            print("wrote", path.relative_to(bl.ROOT))
    if not a.check:
        for name in SHARED:
            src = MAIN_PIPE / "ui" / f"{name}.json"
            if src.is_file():
                dst = MODULE / "ui" / f"{name}.json"
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
