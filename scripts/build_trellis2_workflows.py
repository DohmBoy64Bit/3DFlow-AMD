"""Build the API-format ComfyUI workflows of the CharacterPipeline-Trellis2 module and mirror the shared stages.

Usage: python scripts/build_trellis2_workflows.py [--check]

The module uses ComfyUI's native TRELLIS.2 nodes (core since 0.48) with the Comfy-Org/TRELLIS.2 INT8-convrot model
set - no custom node pack and no custom wheels. Its stage 3 is new:
  03a_trellis2_coarse_mesh            shape stage only (512 latent, no cascade) -> coarse mesh (no texture)
  03b_trellis2_full_mesh              shape stage + upsample cascade to 1024 -> full-detail mesh (no texture)
  03c_trellis2_coarse_builtin_paint   512 shape + TRELLIS.2 built-in painter (texture slat -> voxel bake -> UV/textured GLB)
  03d_trellis2_full_builtin_paint     1024 cascade shape + TRELLIS.2 built-in painter
Other stages (concept, turnaround, cleanup, retopo, UltraTex, bake, assemble, rig) are the exact proven CharacterPipeline
graphs, mirrored into this module's api/ folder so the module is self-contained; their UI/layout files are mirrored too.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_workflows as bw  # noqa: E402

ROOT = bw.ROOT
MODULE = ROOT / "workflows" / "CharacterPipeline-Trellis2"
API = MODULE / "api"
UI = MODULE / "ui"
MAIN_PIPE = ROOT / "workflows" / "CharacterPipeline"

SHARED = ["01_concept", "02a_front_apose", "02b_turnaround_views", "04_cleanup", "05a_retopo_lato2",
          "07_texture", "08a_bake", "08b_assemble", "09_rig"]

# TRELLIS.2 stage tuning (matches the official ComfyUI TRELLIS.2 graph structure; our own output/option layout)
SHAPE_STEPS = 20
UPSAMPLE_STEPS = 12
TEXTURE_STEPS = 12
STRUCTURE_STEPS = 12
UPSAMPLE_RESOLUTION = 1024
REMESH_RESOLUTION = 768
DECIMATE_TARGET = 700_000
BAKE_TEXTURE_SIZE = 2048
UNWRAP_RESOLUTION = 2048


def build_trellis2(full: bool, paint: bool) -> dict:
    """Native ComfyUI TRELLIS.2 image-to-3D graph. Input: cp_trellis2_input.png. Outputs under trellis2/03_trellis2/."""
    wf = {
        # --- encoders / models ---
        "1": {"class_type": "CLIPVisionLoader", "inputs": {"clip_name": "dino_v3_vit_l.safetensors"}},
        "2": {"class_type": "UNETLoader", "inputs": {"unet_name": "trellis_2_int8_convrot.safetensors", "weight_dtype": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "trellis_2_shape_vae_bf16.safetensors"}},
        # --- input image: BiRefNet foreground mask -> square crop on black, as TRELLIS.2 was trained ---
        "5": {"class_type": "LoadBackgroundRemovalModel", "inputs": {"bg_removal_name": "birefnet.safetensors"}},
        "6": {"class_type": "LoadImage", "inputs": {"image": "cp_trellis2_input.png"}},
        "7": {"class_type": "RemoveBackground", "inputs": {"bg_removal_model": ["5", 0], "image": ["6", 0], "resolution": 1024}},
        "8": {"class_type": "ImageCropToMask", "inputs": {"images": ["6", 0], "masks": ["7", 0], "width": 1024, "height": 1024,
                                                         "pad_factor": 1.1, "grow_mask": 0, "background": "#000000"}},
        "9": {"class_type": "Trellis2Conditioning", "inputs": {"clip_vision_model": ["1", 0], "image": ["8", 0]}},
        # --- sparse structure stage (32-cell voxel grid) ---
        "10": {"class_type": "CFGOverride", "inputs": {"model": ["2", 0], "cfg": 1.0, "start_percent": 0.667, "end_percent": 1.0}},
        "11": {"class_type": "RescaleCFG", "inputs": {"model": ["10", 0], "multiplier": 0.7}},
        "12": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["11", 0], "shift": 5.0}},
        "13": {"class_type": "EmptyTrellis2LatentStructure", "inputs": {"batch_size": 1}},
        "14": {"class_type": "KSampler", "inputs": {"model": ["12", 0], "positive": ["9", 0], "negative": ["9", 1], "latent_image": ["13", 0],
                                                    "seed": 56, "steps": STRUCTURE_STEPS, "cfg": 7.5, "sampler_name": "euler",
                                                    "scheduler": "normal", "denoise": 1.0}},
        "15": {"class_type": "VaeDecodeStructureTrellis2", "inputs": {"samples": ["14", 0], "vae": ["3", 0], "resolution": "32"}},
        # --- shape stage at 512 ---
        "16": {"class_type": "CFGOverride", "inputs": {"model": ["2", 0], "cfg": 1.0, "start_percent": 0.769, "end_percent": 1.0}},
        "17": {"class_type": "RescaleCFG", "inputs": {"model": ["16", 0], "multiplier": 0.5}},
        "18": {"class_type": "Trellis2ShapeStage", "inputs": {"positive": ["9", 0], "negative": ["9", 1], "voxel": ["15", 0]}},
        "19": {"class_type": "KSampler", "inputs": {"model": ["17", 0], "positive": ["18", 0], "negative": ["18", 1], "latent_image": ["18", 2],
                                                    "seed": 42, "steps": SHAPE_STEPS, "cfg": 7.5, "sampler_name": "euler",
                                                    "scheduler": "normal", "denoise": 1.0}},
        # --- mesh decode + finish (shared by all variants) ---
        "23": {"class_type": "RemeshMesh", "inputs": {"mesh": ["22", 0], "resolution": REMESH_RESOLUTION, "sign_mode": "solid",
                                                        "sign_mode.fill": 20.0, "sign_mode.qef": False, "band": 1.0, "project_back": 0.0,
                                                        "fix_poles": False, "smooth_iters": 20, "drop_small_components": 0.01,
                                                        "precluster_max_verts": 20000000}},
        "24": {"class_type": "DecimateMesh", "inputs": {"mesh": ["23", 0], "target_face_count": DECIMATE_TARGET, "placement_mode": "midpoint"}},
        "25": {"class_type": "MeshSmoothNormals", "inputs": {"mesh": ["24", 0], "crease_angle": 180.0}},
        "26": {"class_type": "SaveGLB", "inputs": {"mesh": ["25", 0], "filename_prefix": "trellis2/03_trellis2/mesh"}},
    }
    if full:
        # --- upsample cascade 512 -> 1024 ---
        wf["20"] = {"class_type": "Trellis2UpsampleStage", "inputs": {"positive": ["18", 0], "negative": ["18", 1], "shape_latent": ["19", 0],
                                                                         "vae": ["3", 0], "target_resolution": UPSAMPLE_RESOLUTION}}
        wf["21"] = {"class_type": "KSampler", "inputs": {"model": ["17", 0], "positive": ["20", 0], "negative": ["20", 1], "latent_image": ["20", 2],
                                                          "seed": 42, "steps": UPSAMPLE_STEPS, "cfg": 7.5, "sampler_name": "euler",
                                                          "scheduler": "simple", "denoise": 1.0}}
        shape_latent, cond_pos, cond_neg = ["21", 0], ["20", 0], ["20", 1]
    else:
        shape_latent, cond_pos, cond_neg = ["19", 0], ["18", 0], ["18", 1]
    wf["22"] = {"class_type": "VaeDecodeShapeTrellis", "inputs": {"samples": shape_latent, "vae": ["3", 0]}}
    if paint:
        # --- built-in painter: texture slat -> voxel colours -> UV unwrap + voxel bake -> textured GLB ---
        wf["4"] = {"class_type": "VAELoader", "inputs": {"vae_name": "trellis_2_texture_vae_bf16.safetensors"}}
        wf["27"] = {"class_type": "Trellis2TextureStage", "inputs": {"positive": cond_pos, "negative": cond_neg, "shape_latent": shape_latent}}
        wf["28"] = {"class_type": "KSampler", "inputs": {"model": ["2", 0], "positive": ["27", 0], "negative": ["27", 1], "latent_image": ["27", 2],
                                                          "seed": 43, "steps": TEXTURE_STEPS, "cfg": 1.0, "sampler_name": "euler",
                                                          "scheduler": "normal", "denoise": 1.0}}
        wf["29"] = {"class_type": "VaeDecodeTextureTrellis", "inputs": {"samples": ["28", 0], "vae": ["4", 0], "shape_subdivides": ["22", 1]}}
        wf["30"] = {"class_type": "UnwrapMesh", "inputs": {"mesh": ["25", 0], "segmenter": "pec", "resolution": UNWRAP_RESOLUTION,
                                                            "padding": 2, "weld_distance": 0.0002}}
        wf["31"] = {"class_type": "BakeTextureFromVoxel", "inputs": {"mesh": ["30", 0], "voxel_colors": ["29", 0], "reference_mesh": ["22", 0],
                                                                       "texture_size": BAKE_TEXTURE_SIZE}}
        wf["32"] = {"class_type": "ApplyTextureToMesh", "inputs": {"mesh": ["30", 0], "base_color": ["31", 0], "metallic": ["31", 1], "roughness": ["31", 2]}}
        wf["33"] = {"class_type": "SaveGLB", "inputs": {"mesh": ["32", 0], "filename_prefix": "trellis2/03_trellis2/textured"}}
    return wf


def build_all() -> dict:
    out = {}
    # shared graphs: regenerate from the proven CharacterPipeline builders -> identical graphs in this module
    for name in SHARED:
        src = MAIN_PIPE / "api" / f"{name}.json"
        out[API / f"{name}.json"] = json.loads(src.read_text(encoding="utf-8"))
    out[API / "03a_trellis2_coarse_mesh.json"] = build_trellis2(full=False, paint=False)
    out[API / "03b_trellis2_full_mesh.json"] = build_trellis2(full=True, paint=False)
    out[API / "03c_trellis2_coarse_builtin_paint.json"] = build_trellis2(full=False, paint=True)
    out[API / "03d_trellis2_full_builtin_paint.json"] = build_trellis2(full=True, paint=True)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="verify checked-in module API files match generator output")
    a = ap.parse_args()
    bad = 0
    for path, wf in build_all().items():
        text = json.dumps(wf, indent=1, ensure_ascii=False) + "\n"
        if a.check:
            cur = path.read_text(encoding="utf-8") if path.is_file() else ""
            if not cur or json.loads(cur) != json.loads(text):
                print("OUT OF DATE:", path.relative_to(ROOT))
                bad += 1
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            print(f"wrote {path.relative_to(ROOT)}: {len(wf)} nodes")
    if not a.check:
        # mirror the proven UI files (and module README) for the shared graphs; new 03* UIs are laid out separately
        for name in SHARED:
            src = MAIN_PIPE / "ui" / f"{name}.json"
            if src.is_file():
                UI.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, UI / f"{name}.json")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
