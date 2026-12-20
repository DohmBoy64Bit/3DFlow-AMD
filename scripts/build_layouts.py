"""Write the UI layout specifications used by scripts/layout_ui.py.

Usage: python scripts/build_layouts.py [--check]

Each spec (workflows/<Pipeline>/layout/<workflow>.json) lists the coloured groups (title, colour, member
API node ids), the row arrangement of those groups, and optional display titles for nodes. layout_ui.py measures
real node sizes in the live ComfyUI frontend, arranges every group as left-to-right flow lanes by graph topology,
then verifies the result (no node overlaps, every node inside its group, group titles fit).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PIPE = ROOT / "workflows" / "CharacterPipeline"
TEMPLATE = ROOT / "workflows" / "ModuleTemplate"


def g(title, color, nodes):
    return {"title": title, "color": color, "nodes": [str(n) for n in nodes]}


def views(prefix):
    return list(range(prefix, prefix + 7))


SPECS = {}

SPECS[PIPE / "01_concept"] = {
    "workflow": "01_concept",
    "rows": [["g1"]],
    "groups": {"g1": g("1 · CONCEPT — Qwen Image 2.1 text-to-image (1408², 25 steps, cfg 1.0)", "#31679e", range(1, 10))},
    "titles": {
        "1": "Qwen 2.1 UNet · int8_convrot", "2": "KV Cache · auto", "3": "CLIP · Qwen3-VL 8B int8", "4": "VAE · Qwen 2.1",
        "5": "Prompt · Concept › negative empty", "6": "Empty Latent 1408 × 1408", "7": "KSampler · 25 st · cfg 1 · seed 101",
        "8": "VAE Decode", "9": "SAVE · 01_concept/concept",
    },
}

SPECS[PIPE / "02a_front_apose"] = {
    "workflow": "02a_front_apose",
    "rows": [["g1"]],
    "groups": {
        "g1": g("2a · A-POSE EDIT — Qwen Image 2.1 Edit (input: cp_concept.png, seed 7001, 1408², 25 steps)", "#1c8a8a",
                ["1", "2", "3", "4", "10", "5", "7", "8", "9"]),
    },
    "titles": {
        "1": "Qwen 2.1 UNet · int8_convrot", "2": "KV Cache · auto", "3": "CLIP · Qwen3-VL 8B int8", "4": "VAE · Qwen 2.1",
        "10": "Upload / pick concept image (cp_concept.png)", "5": "Prompt · A-pose edit", "7": "KSampler · 25 st · cfg 1 · s7001",
        "8": "VAE Decode", "9": "SAVE · 02_turnaround/front_apose",
    },
}

SPECS[PIPE / "02b_turnaround_views"] = {
    "workflow": "02b_turnaround_views",
    "rows": [["g0"], ["g1"], ["g2"]],
    "groups": {
        "g0": g("2b · INPUT — front A-pose (cp_front_apose.png) → scale → encode", "#2f5d8a", ["10", "11", "12"]),
        "g1": g("2b · 2511 MODEL STACK — Qwen-Image-Edit-2511 + Angles LoRA + Lightning 4-step + CFGNorm", "#6f8f2e",
                ["1", "2", "5", "4", "3", "13", "14"]),
        "g2": g("2c · TURNAROUND VIEWS ×4 — back · right side · three-quarter · left side (1024², 4 steps)", "#4f8a3a",
                views(30) + views(40) + views(50) + views(60)),
    },
    "titles": {
        "1": "Edit-2511 UNet · int8_convrot", "2": "+ Multiple-Angles LoRA 0.9", "3": "AuraFlow shift 3.1", "4": "CLIP · Qwen2.5-VL 7B",
        "5": "VAE · Qwen Image", "13": "+ Lightning 4-step LoRA", "14": "CFGNorm",
        "10": "A-pose front (cp_front_apose.png)", "11": "Image Scale · Kontext", "12": "VAE Encode · A-pose",
        "30": "Pos prompt · back view", "31": "Ref · timestep zero", "32": "Neg prompt · empty", "33": "Ref · timestep zero", "34": "KSampler · 4 st · s7102", "35": "VAE Decode", "36": "SAVE · back",
        "40": "Pos prompt · right side", "41": "Ref · timestep zero", "42": "Neg prompt · empty", "43": "Ref · timestep zero", "44": "KSampler · 4 st · s7101", "45": "VAE Decode", "46": "SAVE · right side",
        "50": "Pos prompt · 3/4 view", "51": "Ref · timestep zero", "52": "Neg prompt · empty", "53": "Ref · timestep zero", "54": "KSampler · 4 st · s7103", "55": "VAE Decode", "56": "SAVE · three-quarter",
        "60": "Pos prompt · left side", "61": "Ref · timestep zero", "62": "Neg prompt · empty", "63": "Ref · timestep zero", "64": "KSampler · 4 st · s7104", "65": "VAE Decode", "66": "SAVE · left side",
    },
}

SPECS[PIPE / "03_image_to_3d"] = {
    "workflow": "03_image_to_3d",
    "rows": [["g1", "g2", "g3"]],
    "groups": {
        "g1": g("3 · INPUTS + MASKS — front · back · right views → BiRefNet", "#9a8a2e", ["1", "2", "3", "4", "5", "6", "7"]),
        "g2": g("3a · VECSHAPE — coarse shape (512, 50 steps, guidance 5.0)", "#a03a8a", ["8", "9", "10", "11"]),
        "g3": g("3b · DIRECT3D-V3 — multiview refine 1536, dual contouring (~32 min)", "#b5562a", ["12", "13"]),
    },
    "titles": {
        "1": "Front A-pose (cp_front_apose.png)", "2": "Back view (cp_back.png)", "3": "Right side (cp_right_side.png)",
        "4": "BiRefNet loader", "5": "Mask · front", "6": "Mask · back", "7": "Mask · right side",
        "8": "VecShape loader · int8", "9": "VecShape sampler · 50 st", "10": "VecShape decode · 512", "11": "SAVE · 03_image_to_3d/vecshape_coarse",
        "12": "Direct3D-V3 Refine Multiview · 1536 DC (front+back+right)", "13": "SAVE · 03_image_to_3d/direct3d_refined",
    },
}

SPECS[PIPE / "04_cleanup"] = {
    "workflow": "04_cleanup",
    "rows": [["g1"]],
    "groups": {"g1": g("4 · CLEANUP — MeshQuad Reconstruct → WTiVo Watertight → LODTailor Trimmer 300k", "#6a55b0", range(1, 7))},
    "titles": {
        "1": "Input refined GLB (cp_refined.glb)", "2": "Get 3D Components", "3": "MeshQuad Reconstruct · res 512, band 1.0",
        "4": "WTiVo Watertight · 512 → 512, keep_all", "5": "LODTailor Trimmer → 300k · 3 passes · voxel rebuild",
        "6": "SAVE · 04_cleanup/clean_raw_300k",
    },
}

SPECS[PIPE / "05a_retopo_lato2"] = {
    "workflow": "05a_retopo_lato2",
    "rows": [["g1"]],
    "groups": {"g1": g("5a · RETOPO (variant A) — LATO.2 Low-Poly Remesh · ZGltYQ/ComfyUI-LATO2 (AMD pure-PyTorch stand-ins)", "#1c8a8a", range(1, 5))},
    "titles": {
        "1": "Input clean 300k GLB (cp_clean_300k.glb)", "2": "Get 3D Components",
        "3": "LATO.2 Low-Poly Remesh · 5000 verts · rebuilt closed surface", "4": "SAVE · 05_retopo/lato2",
    },
}

SPECS[PIPE / "07_texture"] = {
    "workflow": "07_texture",
    "rows": [["g1", "g2"], ["g3", "g4"], ["g5", "g6", "g7"]],
    "groups": {
        "g1": g("7 · MODEL STACK — FLUX.2 klein 9B + UltraTex LoRAs + SLA", "#6f8f2e", range(1, 8)),
        "g2": g("7a · MESH + CAMERA — Load 3D → orbit (6 views) → world normals", "#2f5d8a", ["10", "11", "12", "13"]),
        "g3": g("7b · REFERENCE + EXTRA VIEWS — front reference 512 + right · back · left at 1024 (required)", "#9a8a2e",
                ["14", "15", "16", "17", "70", "72", "74"]),
        "g4": g("7c · CONDITIONING — albedo extra_views ON · MR clean", "#1c8a8a", ["20", "21", "22"]),
        "g5": g("7d · ALBEDO PASS — 4 steps, seed 1 → bake 4096", "#a03a8a", ["30", "31", "32", "53", "50"]),
        "g6": g("7e · METALLIC / ROUGHNESS PASS — 8 steps, seed 4 → bake 4096", "#b5562a", ["40", "41", "42", "43", "51", "52"]),
        "g7": g("7f · ASSEMBLE + SAVE — ApplyTextureToMesh → SaveGLB", "#6a55b0", ["60", "61"]),
    },
    "titles": {
        "1": "FLUX.2 klein base 9B · int8_convrot", "2": "BlockSparseAttention · SLA 20%", "3": "+ Distill LoRA 0.5",
        "4": "+ Albedo LoRA 1.0", "5": "+ Metallic/Roughness LoRA 1.0", "6": "Empty prompt conditioning", "7": "VAE · UltraTex flux2 fp32",
        "10": "High-poly UV GLB (cp_highpoly_uv.glb)", "11": "Get 3D Components", "12": "Camera orbit · 6 views", "13": "RenderMesh · world normal 1024",
        "14": "Front reference (cp_front_apose.png)", "15": "Resize + pad 512", "16": "BiRefNet loader", "17": "Mask · front reference",
        "70": "Extra · right side (cp_right_side.png 1024)", "72": "Extra · back (cp_back.png 1024)", "74": "Extra · left side (cp_left_side.png 1024)",
        "20": "UltraTex Conditioning · albedo · extra_views ON (right/back/left)", "21": "Empty Flux2 latent · batch 6",
        "22": "UltraTex Conditioning · MR pass · extra_views OFF (clean material separation)",
        "30": "KSampler · albedo · 4 st · s1", "31": "VAE Decode", "32": "BakeTextureFromViews · albedo 4096", "53": "SAVE · 6 albedo views",
        "50": "SAVE · albedo PNG",
        "40": "KSampler · metallic/roughness · 8 st · s4", "41": "VAE Decode", "42": "BakeTextureFromViews · MR 4096", "43": "Split channels (G rough · B metal)",
        "51": "SAVE · roughness PNG", "52": "SAVE · metallic PNG",
        "60": "Apply Texture To Mesh · albedo + roughness + metallic", "61": "SAVE · 07_texture/textured",
    },
}

SPECS[PIPE / "07b_texture_ultratex_modular"] = {
    "workflow": "07b_texture_ultratex_modular",
    "rows": [["g1", "g2"], ["g3", "g4"], ["g5", "g6", "g7"]],
    "groups": {
        "g1": g("7b · INPUTS — mesh, reference, runtime", "#2f5d8a",
                ["1", "2", "3", "4", "5", "6"]),
        "g2": g("7b · MODELS — FLUX.2 klein int8 + VAE + prompt", "#6f8f2e",
                ["8", "9", "10", "11"]),
        "g3": g("7b · PREPARE — G-buffers + reference", "#9a8a2e", ["7"]),
        "g4": g("7b · ALBEDO — 10 views @ 2048", "#a03a8a", ["12"]),
        "g5": g("7b · ENHANCER — Real-ESRGAN x4v3", "#1c8a8a", ["13", "14"]),
        "g6": g("7b · MR PASS — 6 views @ 1536", "#b5562a", ["20"]),
        "g7": g("7b · BAKE 8192 + SAVE", "#6a55b0", ["21", "22", "23", "24", "26"]),
    },
    "titles": {
        "1": "High-poly UV GLB (cp_highpoly_uv.glb)", "2": "Get 3D Components", "3": "Front reference (cp_front_apose.png)",
        "4": "BiRefNet loader", "5": "Mask · reference (foreground)", "6": "Configure Runtime · token_chunk 4096 · decode_tile 64",
        "8": "FLUX.2 klein base 9B · int8_convrot", "9": "VAE · UltraTex flux2 fp32", "10": "Apply Foreground Decoder (ultratex_flux2_decoder.pt)",
        "11": "Empty prompt conditioning (ConditioningLoader)",
        "7": "Prepare Texture v2.5 · front · auto_smooth · 2048",
        "12": "Generate Views + LoRA · albedo · 2048 · 10 views · 4 steps · seed 0",
        "13": "Upscale model · realesr-general-x4v3.pth", "14": "Intelligent View Enhancer · Native model scale",
        "20": "Generate Views + LoRA · MR · 1536 · 6 views · 4 steps · seed 0",
        "21": "Fast Surface Texture Baker · 8192 · Quality", "22": "SAVE · 07_texture/modular8k/textured_8k",
        "23": "SAVE · albedo contact sheet (10 views)", "24": "SAVE · MR contact sheet (6 views)", "26": "SAVE · base colour 8192 PNG",
    },
}

SPECS[PIPE / "08a_bake"] = {
    "workflow": "08a_bake",
    "rows": [["g1", "g2"]],
    "groups": {
        "g1": g("8 · INPUTS — high + low GLBs", "#2f5d8a", ["1", "2"]),
        "g2": g("8a · BAKE — BakeForger · normal/base 4096 · rough/metal 2048", "#a04a2f", ["3", "5", "6", "7", "8"]),
    },
    "titles": {
        "1": "High-poly · UltraTex textured 300k GLB (cp_textured.glb)", "2": "Low-poly · UV-unwrapped GLB (cp_lowpoly_uv.glb)",
        "3": "BakeForger · high → low (cage 0.006 / ray 0.06 · fallback ALWAYS)",
        "5": "SAVE · base colour 4096", "6": "SAVE · normal 4096", "7": "SAVE · roughness 2048", "8": "SAVE · metallic 2048",
    },
}

SPECS[PIPE / "08b_assemble"] = {
    "workflow": "08b_assemble",
    "rows": [["g1", "g2"]],
    "groups": {
        "g1": g("8 · INPUTS — low GLB + maps", "#2f5d8a", ["1", "10", "11", "12", "13", "14"]),
        "g2": g("8b · ASSEMBLE — ApplyTextureToMesh (+AO)", "#8a2f7a", ["2", "20", "21"]),
    },
    "titles": {
        "1": "Low-poly UV GLB (cp_lowpoly_uv.glb)", "10": "Base colour (cp_basecolor.png)", "11": "Normal (cp_normal.png)",
        "12": "Roughness (cp_roughness.png)", "13": "Metallic (cp_metallic.png)", "14": "Occlusion · Cycles AO (cp_ao.png)",
        "2": "Get 3D Components · low-poly mesh", "20": "Apply Texture To Mesh", "21": "SAVE · 08_bake/final_lowpoly",
    },
}

SPECS[PIPE / "09_rig"] = {
    "workflow": "09_rig",
    "rows": [["g1"]],
    "groups": {"g1": g("9 · RIG — SkinTokens (Mixamo, articulation, 10 beams) → SaveGLB", "#5a4aa0", range(1, 5))},
    "titles": {
        "1": "Assembled textured low-poly GLB (cp_rig_input.glb)", "2": "SkinTokens model · int8_convrot",
        "3": "SkinTokens Rig Generator · Mixamo / articulation / 10 beams", "4": "SAVE · 09_rig/rigged",
    },
}

SPECS[PIPE / "e2e_08_bake_to_09_rig"] = {
    "workflow": "e2e_08_bake_to_09_rig",
    "rows": [["g1", "g2", "g3", "g4"]],
    "groups": {
        "g1": g("7–8 · INPUTS", "#2f5d8a", ["1", "2", "11"]),
        "g2": g("8 · BAKE — LODTailor BakeForger", "#a04a2f", ["3"]),
        "g3": g("8 · ASSEMBLE — ApplyTextureToMesh", "#8a2f7a", ["10", "12"]),
        "g4": g("9 · RIG — SkinTokens → SaveGLB", "#5a4aa0", ["13", "14", "15"]),
    },
    "titles": {
        "1": "High-poly · UltraTex textured 300k GLB (cp_textured.glb)", "2": "Low-poly · UV-unwrapped GLB (cp_lowpoly_uv.glb)",
        "11": "AO map · Cycles 2048 PNG (cp_ao.png)", "3": "BakeForger · high → low (cage 0.006 / ray 0.06 · fallback ALWAYS)",
        "10": "Get 3D Components · low-poly mesh", "12": "Apply Texture To Mesh · base colour + normal + roughness + metallic + AO",
        "13": "SkinTokens model · int8_convrot", "14": "SkinTokens Rig Generator · Mixamo / articulation / 10 beams",
        "15": "SAVE · e2e/final_rigged",
    },
}

SPECS[PIPE / "e2e_01_concept_to_04_cleanup"] = {
    "workflow": "e2e_01_concept_to_04_cleanup",
    "rows": [["g1", "g1s", "g2"], ["g3a", "g3b"], ["g4", "g5", "g6", "g7"]],
    "groups": {
        "g1": g("1 · CONCEPT — Qwen Image 2.1 (text input)", "#31679e", range(1, 9)),
        "g1s": g("1B · IMAGE INPUT", "#b03a5a", ["74"]),
        "g2": g("2a · A-POSE EDIT — source selector + Qwen 2.1 Edit", "#1c8a8a", ["75", "76", "9", "10", "11", "12", "13"]),
        "g3a": g("2b · 2511 MODEL STACK — Edit-2511 + Angles LoRA + Lightning", "#6f8f2e", range(20, 29)),
        "g3b": g("2c · TURNAROUND VIEWS ×4 — back · right side · three-quarter · left side", "#4f8a3a",
                 views(30) + views(40) + views(50) + views(80)),
        "g4": g("3 · MASKS — BiRefNet", "#9a8a2e", ["60", "61", "62", "63"]),
        "g5": g("3a · VECSHAPE — coarse shape (512)", "#a03a8a", ["64", "65", "66", "67"]),
        "g6": g("3b · DIRECT3D-V3 — refine 1536", "#b5562a", ["68"]),
        "g7": g("4 · CLEANUP — MeshQuad → WTiVo → Trimmer 300k", "#6a55b0", ["70", "71", "72", "73"]),
    },
    "titles": {
        "1": "Qwen 2.1 UNet · int8_convrot", "2": "KV Cache · auto", "3": "CLIP · Qwen3-VL 8B int8", "4": "VAE · Qwen 2.1",
        "5": "Prompt · Concept", "6": "Empty Latent 1408 × 1408", "7": "KSampler · 25 st · cfg 1", "8": "VAE Decode",
        "9": "SAVE · 01 source image", "10": "Prompt · A-pose edit", "11": "KSampler · 25 st · s7001", "12": "VAE Decode", "13": "SAVE · 02 front A-pose",
        "74": "1B · Upload / pick source image (cp_source_image.png)", "75": "OFF Text (1) · ON Image (1B)", "76": "Selected source → 2a + SAVE 01",
        "20": "Edit-2511 UNet · int8_convrot", "21": "+ Multiple-Angles LoRA 0.9", "22": "AuraFlow shift 3.1", "23": "+ Lightning 4-step LoRA",
        "24": "CFGNorm", "25": "CLIP · Qwen2.5-VL 7B", "26": "VAE · Qwen Image", "27": "Image Scale · Kontext", "28": "VAE Encode · A-pose",
        "30": "Pos prompt · back view", "31": "Ref · timestep zero", "32": "Neg prompt · empty", "33": "Ref · timestep zero", "34": "KSampler · 4 st · s7102", "35": "VAE Decode", "36": "SAVE · back view",
        "40": "Pos prompt · right side", "41": "Ref · timestep zero", "42": "Neg prompt · empty", "43": "Ref · timestep zero", "44": "KSampler · 4 st · s7101", "45": "VAE Decode", "46": "SAVE · right side",
        "50": "Pos prompt · 3/4 view", "51": "Ref · timestep zero", "52": "Neg prompt · empty", "53": "Ref · timestep zero", "54": "KSampler · 4 st · s7103", "55": "VAE Decode", "56": "SAVE · three-quarter",
        "80": "Pos prompt · left side", "81": "Ref · timestep zero", "82": "Neg prompt · empty", "83": "Ref · timestep zero", "84": "KSampler · 4 st · s7104", "85": "VAE Decode", "86": "SAVE · left side",
        "60": "BiRefNet loader", "61": "Mask · front A-pose", "62": "Mask · back view", "63": "Mask · right side",
        "64": "VecShape loader · int8", "65": "VecShape sampler · 50 st", "66": "VecShape decode · 512", "67": "SAVE · 03 coarse GLB",
        "68": "Direct3D-V3 Multiview · 1536 DC (~32 min)",
        "70": "MeshQuad Reconstruct · 512", "71": "WTiVo Watertight · 512", "72": "LODTailor Trimmer → 300k", "73": "SAVE · 04 clean 300k GLB",
    },
}

SPECS[TEMPLATE / "example_text_to_image"] = {
    "workflow": "example_text_to_image",
    "rows": [["g1"]],
    "groups": {"g1": g("MODULE TEMPLATE · text-to-image (Qwen Image 2.1)", "#31679e", range(1, 10))},
    "titles": {
        "1": "Qwen 2.1 UNet · int8_convrot", "2": "KV Cache · auto", "3": "CLIP · Qwen3-VL 8B int8", "4": "VAE · Qwen 2.1",
        "5": "Prompt · Prop concept › negative empty", "6": "Empty Latent 1408 × 1408", "7": "KSampler · 25 st · cfg 1 · seed 42",
        "8": "VAE Decode", "9": "SAVE · module_example/prop",
    },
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
                print("OUT OF DATE:", path.relative_to(ROOT))
                bad += 1
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            print("wrote", path.relative_to(ROOT))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

