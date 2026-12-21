"""Build the API-format ComfyUI workflows of the GodotGamePipeline module (LLM-agnostic game asset workflow).

Usage: python scripts/build_game_workflows.py [--check]

Adapted from PixelArtistry's Kimi Game Pipeline ComfyUI workflows (MIT workflow template base; see
workflows/GodotGamePipeline/README.md and docs/GODOTGAME_PIPELINE.md) for this repository's AMD/ROCm stack:
  * 01_concept_qwen_image21            Qwen Image 2.1 int8_convrot text-to-image at 1024x1024 (game concept per asset)
  * 02_hero_tpose_qwen_edit2511        Qwen-Image-Edit-2511 int8_convrot + Lightning 4-step LoRA: concept -> T-pose
  * 03_lowpoly_asset_trellis2_core     TRELLIS.2 fast profile (12/12/8, upsample 1024) -> MeshQuad -> WTiVo -> LODTailor
                                       high cap 50k -> low-poly trimmer -> UnwrapMesh -> normal bake (BakeForger) ->
                                       core UltraTex pass -> final textured GLB
  * 03b_lowpoly_asset_trellis2_modular same geometry/low-poly/normal bake, textured with the optional UltraTex Modular
                                       fork (12 albedo + 6 MR views at 1024, 2048 surface bake) -> final GLB

All inputs use portable `cp_*` names staged into ComfyUI/input by scripts/run_game_pipeline.py.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_workflows as bw  # noqa: E402

ROOT = bw.ROOT
MODULE = ROOT / "workflows" / "GodotGamePipeline"
API = MODULE / "api"

STYLE_DEFAULT = ("Cozy hand-painted stylized fantasy game asset, chunky simplified silhouette, softly rounded low-poly forms "
                 "with broad bevels, clean hand-painted color blocking and subtle visible brush variation, warm golden-green "
                 "and moss tones, warm cream and honey-wood materials, restrained teal shadows and small amber-gold accents, "
                 "matte surfaces, appealing miniature-diorama proportions, readable from a distant isometric game camera, "
                 "charming rather than realistic, ")
FRAMING_DEFAULT = (" One single isolated object, fully visible with generous margin, three-quarter front view, orthographic-like "
                   "modeling reference, plain uniform light warm-gray background, soft even ambient lighting, no cast shadow, "
                   "no ground shadow, no floor plane, no text, no logo, no watermark, no extra objects, no cropped parts, "
                   "no surrounding scenery.")
CONCEPT_DEFAULT = STYLE_DEFAULT + "a plump golden-green glow slime with a rounded pear-shaped body, two tiny dark eyes and one small amber leaf sprout on its crown" + FRAMING_DEFAULT
CONCEPT_NEG_DEFAULT = ("Photorealistic materials, thin delicate parts, extra objects, cropped object, text, logos, watermark, "
                       "dramatic lighting, cast shadows, ground shadow, surrounding scenery.")
TPOSE_PROMPT_DEFAULT = ("Edit only the pose and viewing angle of the exact character in the supplied image; do not redesign the character. "
                        "Preserve EXACTLY the approved concept's chunky cute proportions and design: an oversized head, the same hood/helmet shape, "
                        "short torso, short arms and short legs, large round hands and chunky boots. Keep the head and limb proportions exactly as in "
                        "the input image; do not shrink the head, lengthen the arms or legs, lengthen the torso, slim the body, or make the anatomy more realistic. "
                        "Turn the character to face the camera straight on in a symmetrical full-body front view. Put both arms straight out to opposite sides, "
                        "perfectly horizontal at shoulder height, with straight elbows and open hands; keep empty background between the arms and torso. "
                        "Keep the legs straight with a small clear gap between the legs and feet, feet flat and pointing forward. Preserve the original colours, "
                        "materials and hand-painted look. No weapon, shield or held object; no cape, scarf, loose cloth or anything bridging body parts. "
                        "Plain uniform light warm-gray background, soft even lighting, no ground shadow, no floor plane, no text, no extra objects, "
                        "full body fully inside the frame with generous margin.")
TPOSE_NEG_DEFAULT = ("ordinary realistic human proportions, slim body, narrow torso, long arms, long legs, small head, cropped body, weapon, "
                     "shield, held object, cape, scarf, long loose hair, extra objects, text, logo, watermark, ground shadow, cast shadow, scenery")

# Game-asset budgets (from the Kimi/PixelArtistry low-poly game workflow tuning table)
GAME_REMESH_RES = 1024
GAME_WTIVO_RES = 1024
GAME_WTIVO_PROXY = 12000000
GAME_HIGH_CAP = 50000
GAME_LOW_TARGET = 6000
GAME_TEXTURE_SIZE = 2048
GAME_NORMAL_RES = 2048

GAME_TRIM_HIGH = {
    "blender_path": "blender", "target_tris": GAME_HIGH_CAP, "passes": 100, "tolerance": 1.05,
    "intermediate_ratio": 0.5, "last_ratio": 0.25, "final_ratio": 0.2, "triangulate": True, "symmetry": False,
    "voxel_rebuild": True, "relative_voxel_size": 0.001, "minimum_voxel_size": 1e-06, "seal_distance": 0.0001,
    "seal_max_steps": 100, "seal_keep_trying": True, "timeout_seconds": 1800,
}
GAME_TRIM_LOW = {
    "blender_path": "blender", "target_tris": GAME_LOW_TARGET, "passes": 3, "tolerance": 1.05,
    "intermediate_ratio": 0.5, "last_ratio": 0.25, "final_ratio": 0.2, "triangulate": True, "symmetry": False,
    "voxel_rebuild": True, "relative_voxel_size": 0.0015, "minimum_voxel_size": 1e-06, "seal_distance": 0.0001,
    "seal_max_steps": 100, "seal_keep_trying": True, "timeout_seconds": 1800,
}
# Normal-map-only bake (colour + metal/rough come from UltraTex) - reference Kimi game-asset settings
GAME_BAKE = {
    "blender_path": "blender", "prefer_gpu_baking": True, "hybrid_cpu_gpu_baking": True, "bake_sample_count": 1,
    "bake_normal_detail": True, "normal_map_resolution": GAME_NORMAL_RES,
    "copy_base_color_texture": False, "base_color_resolution": GAME_TEXTURE_SIZE,
    "bake_roughness_texture": False, "roughness_resolution": GAME_TEXTURE_SIZE,
    "bake_metallic_texture": False, "metallic_resolution": GAME_TEXTURE_SIZE,
    "bake_emission_texture": False, "emission_resolution": GAME_TEXTURE_SIZE,
    "bake_ao_texture": False, "ao_resolution": GAME_TEXTURE_SIZE,
    "brighter": False, "auto_bake_margin": True, "bake_margin_pixels": 16, "bake_margin_minimum_pixels": 16,
    "bake_margin_resolution_divisor": 256, "fallback_bake_mode": "AUTO", "coverage_probe_sample_count": 4096,
    "extended_ray_sample_ratio": 0.005, "fallback_minimum_recoverable_samples": 8,
    "tight_cage_extrusion_factor": 0.019, "tight_max_ray_distance_factor": 0.029,
    "far_cage_extrusion_factor": 0.02, "far_max_ray_distance_factor": 0.092,
    "coverage_alpha_threshold": 0.5, "normal_length_tolerance": 0.35, "neutral_normal_color": "0.5,0.5,1.0,1.0",
    "material_base_color": "0.8,0.8,0.8,1.0", "material_roughness": 0.9, "material_metallic": 0.0,
    "material_specular_level": 0.5, "load_output_images": True,
}


def build_concept():
    """01 - Qwen Image 2.1 text-to-image, 1024x1024 square (one clean concept image per game asset)."""
    return {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "qwen_image_2.1_int8_convrot.safetensors", "weight_dtype": "default"}},
        "2": {"class_type": "QwenImage21Cache", "inputs": {"model": ["1", 0], "device": "auto", "dtype": "default"}},
        "3": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen3vl_8b_int8_convrot.safetensors", "type": "qwen_image", "device": "default"}},
        "4": {"class_type": "VAELoader", "inputs": {"vae_name": "qwen_image_2.1_vae_bf16.safetensors"}},
        "5": {"class_type": "TextEncodeQwenImage21", "inputs": {"clip": ["3", 0], "prompt": CONCEPT_DEFAULT,
                                                                "negative_prompt": CONCEPT_NEG_DEFAULT, "resolution": 1024, "images": {}}},
        "6": {"class_type": "EmptyLatentImage", "inputs": {"width": 1024, "height": 1024, "batch_size": 1}},
        "7": {"class_type": "KSampler", "inputs": {"model": ["2", 0], "positive": ["5", 0], "negative": ["5", 1], "latent_image": ["6", 0],
                                                    "seed": 2026110201, "steps": 25, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["7", 0], "vae": ["4", 0]}},
        "9": {"class_type": "SaveImage", "inputs": {"images": ["8", 0], "filename_prefix": "game/concepts/concept"}},
    }


def build_hero_tpose():
    """02 - Qwen Image Edit 2511 (int8_convrot) + Lightning 4-step LoRA: approved hero concept -> T-pose."""
    return {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "qwen_image_edit_2511_int8_convrot.safetensors", "weight_dtype": "default"}},
        "2": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["1", 0], "lora_name": "Qwen-Image-Edit-2511-Lightning-4steps-V1.0-bf16.safetensors", "strength_model": 1.0}},
        "3": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["2", 0], "shift": 3.1}},
        "4": {"class_type": "CFGNorm", "inputs": {"model": ["3", 0], "strength": 1.0, "pre_cfg": False}},
        "5": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen_2.5_vl_7b_fp8_scaled.safetensors", "type": "qwen_image", "device": "default"}},
        "6": {"class_type": "VAELoader", "inputs": {"vae_name": "qwen_image_vae.safetensors"}},
        "10": {"class_type": "LoadImage", "inputs": {"image": "cp_hero_concept.png"}},
        "11": {"class_type": "FluxKontextImageScale", "inputs": {"image": ["10", 0]}},
        "12": {"class_type": "VAEEncode", "inputs": {"pixels": ["11", 0], "vae": ["6", 0]}},
        "13": {"class_type": "TextEncodeQwenImageEditPlus", "inputs": {"clip": ["5", 0], "vae": ["6", 0], "image1": ["11", 0], "prompt": TPOSE_PROMPT_DEFAULT}},
        "14": {"class_type": "TextEncodeQwenImageEditPlus", "inputs": {"clip": ["5", 0], "vae": ["6", 0], "image1": ["11", 0], "prompt": TPOSE_NEG_DEFAULT}},
        "15": {"class_type": "FluxKontextMultiReferenceLatentMethod", "inputs": {"conditioning": ["13", 0], "reference_latents_method": "index_timestep_zero"}},
        "16": {"class_type": "FluxKontextMultiReferenceLatentMethod", "inputs": {"conditioning": ["14", 0], "reference_latents_method": "index_timestep_zero"}},
        "17": {"class_type": "KSampler", "inputs": {"model": ["4", 0], "positive": ["15", 0], "negative": ["16", 0], "latent_image": ["12", 0],
                                                     "seed": 2026110405, "steps": 4, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
        "18": {"class_type": "VAEDecode", "inputs": {"samples": ["17", 0], "vae": ["6", 0]}},
        "19": {"class_type": "SaveImage", "inputs": {"images": ["18", 0], "filename_prefix": "game/hero/hero_tpose"}},
    }


def _geometry_block(wf: dict):
    """TRELLIS.2 fast game-asset geometry -> watertight -> 50k high cap -> low-poly UV mesh -> normal-only BakeForger.
    Node ids 100-129 are shared by the core and modular workflow variants."""
    wf.update({
        "100": {"class_type": "LoadImage", "inputs": {"image": "cp_asset_input.png"}},
        "101": {"class_type": "LoadBackgroundRemovalModel", "inputs": {"bg_removal_name": "birefnet.safetensors"}},
        "102": {"class_type": "RemoveBackground", "inputs": {"bg_removal_model": ["101", 0], "image": ["100", 0], "resolution": 1024}},
        "103": {"class_type": "ImageCropToMask", "inputs": {"images": ["100", 0], "masks": ["102", 0], "width": 1024, "height": 1024,
                                                             "pad_factor": 1.1, "grow_mask": 0, "background": "#000000"}},
        "104": {"class_type": "CLIPVisionLoader", "inputs": {"clip_name": "dino_v3_vit_l.safetensors"}},
        "105": {"class_type": "UNETLoader", "inputs": {"unet_name": "trellis_2_int8_convrot.safetensors", "weight_dtype": "default"}},
        "106": {"class_type": "VAELoader", "inputs": {"vae_name": "trellis_2_shape_vae_bf16.safetensors"}},
        "107": {"class_type": "Trellis2Conditioning", "inputs": {"clip_vision_model": ["104", 0], "image": ["103", 0]}},
        "108": {"class_type": "EmptyTrellis2LatentStructure", "inputs": {"batch_size": 1}},
        "109": {"class_type": "CFGOverride", "inputs": {"model": ["105", 0], "cfg": 1.0, "start_percent": 0.667, "end_percent": 1.0}},
        "110": {"class_type": "RescaleCFG", "inputs": {"model": ["109", 0], "multiplier": 0.7}},
        "111": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["110", 0], "shift": 5.0}},
        "112": {"class_type": "KSampler", "inputs": {"model": ["111", 0], "positive": ["107", 0], "negative": ["107", 1], "latent_image": ["108", 0],
                                                      "seed": 56, "steps": 12, "cfg": 7.5, "sampler_name": "euler", "scheduler": "normal", "denoise": 1.0}},
        "113": {"class_type": "VaeDecodeStructureTrellis2", "inputs": {"samples": ["112", 0], "vae": ["106", 0], "resolution": "32"}},
        "114": {"class_type": "CFGOverride", "inputs": {"model": ["105", 0], "cfg": 1.0, "start_percent": 0.769, "end_percent": 1.0}},
        "115": {"class_type": "RescaleCFG", "inputs": {"model": ["114", 0], "multiplier": 0.5}},
        "116": {"class_type": "Trellis2ShapeStage", "inputs": {"positive": ["107", 0], "negative": ["107", 1], "voxel": ["113", 0]}},
        "117": {"class_type": "KSampler", "inputs": {"model": ["115", 0], "positive": ["116", 0], "negative": ["116", 1], "latent_image": ["116", 2],
                                                      "seed": 42, "steps": 12, "cfg": 7.5, "sampler_name": "euler", "scheduler": "normal", "denoise": 1.0}},
        "118": {"class_type": "Trellis2UpsampleStage", "inputs": {"positive": ["116", 0], "negative": ["116", 1], "shape_latent": ["117", 0],
                                                                   "vae": ["106", 0], "target_resolution": 1024}},
        "119": {"class_type": "KSampler", "inputs": {"model": ["115", 0], "positive": ["118", 0], "negative": ["118", 1], "latent_image": ["118", 2],
                                                      "seed": 42, "steps": 8, "cfg": 7.5, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
        "120": {"class_type": "VaeDecodeShapeTrellis", "inputs": {"samples": ["119", 0], "vae": ["106", 0]}},
        "121": {"class_type": "MeshReconstructWithQuad", "inputs": {"mesh": ["120", 0], "remesh_band": 1.0, "resolution": GAME_REMESH_RES,
                                                                     "remove_floaters": True, "remove_inner_faces": True}},
        "122": {"class_type": "WTiVoNativeMeshToMesh", "inputs": {"mesh": ["121", 0], "input_res": GAME_WTIVO_RES, "final_res": GAME_WTIVO_RES,
                                                                   "proxy_points": GAME_WTIVO_PROXY, "proxy_eps_scale": 1.0, "proxy_feature_weight": 1.5,
                                                                   "lambda_fill": 20.0, "threads": 16, "thin_iso_vox": 0.0, "faithc_component_mode": "largest"}},
        "123": {"class_type": "LODTailorTheMeshTrimmer", "inputs": {"mesh": ["122", 0], **GAME_TRIM_HIGH}},
        "124": {"class_type": "LODTailorTheMeshTrimmer", "inputs": {"mesh": ["123", 0], **GAME_TRIM_LOW}},
        "125": {"class_type": "UnwrapMesh", "inputs": {"mesh": ["124", 0], "segmenter": "pec", "resolution": 1536, "padding": 2, "weld_distance": 0.0002}},
        "126": {"class_type": "MeshSmoothNormals", "inputs": {"mesh": ["125", 0], "crease_angle": 180.0}},
        "127": {"class_type": "MeshToFile3D", "inputs": {"mesh": ["123", 0]}},
        "128": {"class_type": "MeshToFile3D", "inputs": {"mesh": ["126", 0]}},
        "129": {"class_type": "LODTailorBakeForger", "inputs": {"high_poly": ["127", 0], "low_poly": ["128", 0], **GAME_BAKE}},
    })


def build_lowpoly_core():
    """03 - game low-poly asset with core UltraTex texture pass (uses only the already-installed repo models/nodes)."""
    wf = {}
    _geometry_block(wf)
    # core UltraTex stack (same trusted AMD-tested stack as CharacterPipeline 07_texture)
    wf.update({
        "130": {"class_type": "UNETLoader", "inputs": {"unet_name": "flux-2-klein-base-9b_int8_convrot.safetensors", "weight_dtype": "default"}},
        "131": {"class_type": "BlockSparseAttention", "inputs": {"model": ["130", 0], "selection": "sla", "selection.keep_percent": 20.0,
                                                                  "start_percent": 0.0, "end_percent": 1.0, "dense_blocks": "", "min_tokens": 12288,
                                                                  "extra_tokens": 256, "sink_conditioning": "exact_kv_and_rows", "verbose": True}},
        "132": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["131", 0], "lora_name": "flux-2-klein-9b_distill_lora_avg_rank_345_bf16.safetensors", "strength_model": 0.5}},
        "133": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["132", 0], "lora_name": "ultratex_flux2_klein_9b_albedo_lora_bf16.safetensors", "strength_model": 1.0}},
        "134": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["131", 0], "lora_name": "ultratex_flux2_klein_9b_metallic_roughness_lora_bf16.safetensors", "strength_model": 1.0}},
        "135": {"class_type": "ConditioningLoader", "inputs": {"conditioning_name": "flux-2-klein-9b_empty_prompt.safetensors"}},
        "136": {"class_type": "VAELoader", "inputs": {"vae_name": "ultratex_flux2_vae_fp32.safetensors"}},
        "137": {"class_type": "CreateCameraOrbit", "inputs": {"camera_info": ["126", 0], "count": 4, "yaw": 360.0, "pitch": 0.0, "poles": "top and bottom"}},
        "138": {"class_type": "RenderMesh", "inputs": {"mesh": ["126", 0], "mode": "world normal", "width": 1024, "height": 1024,
                                                       "background": "#ffffff", "camera_info": ["137", 0]}},
        "139": {"class_type": "ResizeAndPadImage", "inputs": {"image": ["100", 0], "target_width": 512, "target_height": 512,
                                                               "padding_color": "white", "interpolation": "area"}},
        "140": {"class_type": "RemoveBackground", "inputs": {"bg_removal_model": ["101", 0], "image": ["139", 0], "resolution": 512}},
        "141": {"class_type": "UltraTexConditioning", "inputs": {"conditioning": ["135", 0], "vae": ["136", 0], "normals": ["138", 0], "masks": ["138", 1],
                                                                  "reference": ["139", 0], "reference_mask": ["140", 0], "extra_views": "off"}},
        "142": {"class_type": "EmptyFlux2LatentImage", "inputs": {"width": 1024, "height": 1024, "batch_size": 6}},
        "143": {"class_type": "KSampler", "inputs": {"model": ["133", 0], "positive": ["141", 0], "negative": ["141", 0], "latent_image": ["142", 0],
                                                      "seed": 1, "steps": 4, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
        "144": {"class_type": "VAEDecode", "inputs": {"samples": ["143", 0], "vae": ["136", 0]}},
        "145": {"class_type": "BakeTextureFromViews", "inputs": {"mesh": ["126", 0], "images": ["144", 0], "camera_info": ["137", 0],
                                                                  "resolution": GAME_TEXTURE_SIZE, "blend_exponent": 4.0, "fill_unseen": True}},
        "146": {"class_type": "KSampler", "inputs": {"model": ["134", 0], "positive": ["141", 0], "negative": ["141", 0], "latent_image": ["142", 0],
                                                      "seed": 4, "steps": 8, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
        "147": {"class_type": "VAEDecode", "inputs": {"samples": ["146", 0], "vae": ["136", 0]}},
        "148": {"class_type": "BakeTextureFromViews", "inputs": {"mesh": ["126", 0], "images": ["147", 0], "camera_info": ["137", 0],
                                                                  "resolution": GAME_TEXTURE_SIZE, "blend_exponent": 4.0, "fill_unseen": True}},
        "149": {"class_type": "SplitImageChannels", "inputs": {"image": ["148", 0]}},
        "150": {"class_type": "SaveImageAdvanced", "inputs": {"images": ["145", 0], "filename_prefix": "game/texture/basecolor", "format": "png",
                                                               "format.bit_depth": "8-bit", "format.input_color_space": "sRGB", "format.channels": "auto"}},
        "151": {"class_type": "SaveImageAdvanced", "inputs": {"images": ["149", 1], "filename_prefix": "game/texture/roughness", "format": "png",
                                                               "format.bit_depth": "8-bit", "format.input_color_space": "sRGB", "format.channels": "grayscale (1 channel)"}},
        "152": {"class_type": "SaveImageAdvanced", "inputs": {"images": ["149", 2], "filename_prefix": "game/texture/metallic", "format": "png",
                                                               "format.bit_depth": "8-bit", "format.input_color_space": "sRGB", "format.channels": "grayscale (1 channel)"}},
        "153": {"class_type": "SaveImageAdvanced", "inputs": {"images": ["129", 2], "filename_prefix": "game/texture/normal", "format": "png",
                                                               "format.bit_depth": "8-bit", "format.input_color_space": "sRGB", "format.channels": "auto"}},
        "154": {"class_type": "ApplyTextureToMesh", "inputs": {"mesh": ["126", 0], "base_color": ["145", 0], "roughness": ["149", 1],
                                                                "metallic": ["149", 2], "normal_map": ["129", 2]}},
        "155": {"class_type": "SaveGLB", "inputs": {"mesh": ["154", 0], "filename_prefix": "game/assets/asset_final"}},
    })
    return wf


def build_lowpoly_modular():
    """03b - game low-poly asset textured with the optional UltraTex Modular fork (TRELLIS.2 -> low-poly -> UltraTex
    Modular 12 albedo + 6 MR views @1024 -> 2048 surface bake -> final GLB), adapted from the Kimi low-poly workflow."""
    wf = {}
    _geometry_block(wf)
    # reference image / mask are the already loaded concept nodes 100 / 102; BakeForger normal map is embedded in 129.baked_glb
    wf.update({
        # low-poly UV mesh (126) goes straight into UltraTex; BakeForger's normal image (129 slot 2) is applied in UTXApplyMaterials
        "201": {"class_type": "UTXUnwrapMeshUVV25", "inputs": {"mesh": ["126", 0], "atlas_size": 2048, "uv_mode": "keep_existing", "padding": 16}},
        "202": {"class_type": "UTXConfigureRuntime", "inputs": {"spill_directory": "", "ram_cache_mb": 256, "disk_budget_gb": 16.0,
                                                                 "system_headroom_mb": 2048, "gpu_headroom_mb": 768, "token_chunk": 4096,
                                                                 "activation_factor": 12.0, "atlas_tile": 512, "decode_tile": 64,
                                                                 "performance_mode": "adaptive", "max_vram_mb": 0, "adaptive_diagnostics": False}},
        "203": {"class_type": "UTXPrepareTextureV25", "inputs": {"mesh": ["201", 0], "reference": ["100", 0], "mask": ["102", 0],
                                                                  "runtime": ["202", 0], "alignment": "front", "mask_polarity": "foreground",
                                                                  "normal_mode": "auto_smooth", "normal_view_resolution": 1024,
                                                                  "camera_fit": "native_mesh_fit", "image_margin_percent": 0.0,
                                                                  "image_padding_pixels": 0, "reference_zoom": 1.0}},
        "204": {"class_type": "UNETLoader", "inputs": {"unet_name": "flux-2-klein-base-9b_int8_convrot.safetensors", "weight_dtype": "default"}},
        "205": {"class_type": "VAELoader", "inputs": {"vae_name": "ultratex_flux2_vae_fp32.safetensors"}},
        "206": {"class_type": "UTXApplyForegroundDecoder", "inputs": {"vae": ["205", 0], "decoder_name": "ultratex_flux2_decoder.pt"}},
        "207": {"class_type": "ConditioningLoader", "inputs": {"conditioning_name": "flux-2-klein-9b_empty_prompt.safetensors"}},
        "208": {"class_type": "UTXGenerateTextureViewsV23", "inputs": {"source": ["203", 0], "model": ["204", 0], "vae": ["206", 0],
                                                                        "positive": ["207", 0], "lora_name": "ultratex_flux2.safetensors",
                                                                        "lora_strength": 1.0, "decoder_name": "ultratex_flux2_decoder.pt",
                                                                        "task": "albedo", "view_resolution": 1024, "view_count": 12,
                                                                        "seed": 0, "steps": 4, "guidance": 4.0, "denoise": 1.0,
                                                                        "sparse_retention": 0.2, "extra_angle_mode": "guided",
                                                                        "extra_denoise": 0.55, "extra_steps": 4, "tiled_decode": True,
                                                                        "refine_denoise": 0.0, "refine_steps": 4, "fast_decode": True}},
        "209": {"class_type": "UTXGenerateTextureViewsV23", "inputs": {"source": ["203", 0], "model": ["204", 0], "vae": ["206", 0],
                                                                        "positive": ["207", 0], "lora_name": "ultratex_flux2_mr.safetensors",
                                                                        "lora_strength": 1.0, "decoder_name": "ultratex_flux2_decoder.pt",
                                                                        "task": "mr", "view_resolution": 1024, "view_count": 6,
                                                                        "seed": 0, "steps": 4, "guidance": 4.0, "denoise": 1.0,
                                                                        "sparse_retention": 0.2, "extra_angle_mode": "independent",
                                                                        "extra_denoise": 0.55, "extra_steps": 4, "tiled_decode": True,
                                                                        "refine_denoise": 0.0, "refine_steps": 4, "fast_decode": True}},
        "210": {"class_type": "UTXFastSurfaceTextureBaker", "inputs": {"albedo_setup": ["208", 3], "albedo_views": ["208", 0],
                                                                        "mr_setup": ["209", 3], "mr_views": ["209", 0],
                                                                        "texture_size": GAME_TEXTURE_SIZE, "upscale_mode": "Fast", "device": "auto"}},
        "211": {"class_type": "UTXApplyMaterials", "inputs": {"mesh": ["126", 0], "normal_convention": "OpenGL", "alpha_mode": "inherit",
                                                               "alpha_cutoff": 0.5, "uv_convention": "v_down", "base_color": ["210", 2],
                                                               "roughness": ["210", 3], "metallic": ["210", 4], "normal": ["129", 2]}},
        "212": {"class_type": "UTXCreate3DFile", "inputs": {"mesh": ["211", 0]}},
        "213": {"class_type": "UTXCacheCleaner", "inputs": {"passthrough": ["212", 0], "mode": "delete_when_executed", "confirm_delete_on_run": True}},
        "214": {"class_type": "SaveGLB", "inputs": {"mesh": ["213", 0], "filename_prefix": "game/assets/asset_final"}},
        "215": {"class_type": "SaveGLB", "inputs": {"mesh": ["210", 1], "filename_prefix": "game/assets/asset_ultratex_only"}},
        "216": {"class_type": "SaveImageAdvanced", "inputs": {"images": ["210", 2], "filename_prefix": "game/texture/basecolor", "format": "png",
                                                               "format.bit_depth": "8-bit", "format.input_color_space": "sRGB", "format.channels": "auto"}},
        "217": {"class_type": "SaveImageAdvanced", "inputs": {"images": ["210", 3], "filename_prefix": "game/texture/roughness", "format": "png",
                                                               "format.bit_depth": "8-bit", "format.input_color_space": "sRGB", "format.channels": "grayscale (1 channel)"}},
        "218": {"class_type": "SaveImageAdvanced", "inputs": {"images": ["210", 4], "filename_prefix": "game/texture/metallic", "format": "png",
                                                               "format.bit_depth": "8-bit", "format.input_color_space": "sRGB", "format.channels": "grayscale (1 channel)"}},
        "219": {"class_type": "SaveImageAdvanced", "inputs": {"images": ["208", 2], "filename_prefix": "game/texture/views_albedo", "format": "png",
                                                               "format.bit_depth": "8-bit", "format.input_color_space": "sRGB", "format.channels": "auto"}},
        "220": {"class_type": "SaveImageAdvanced", "inputs": {"images": ["129", 2], "filename_prefix": "game/texture/normal", "format": "png",
                                                               "format.bit_depth": "8-bit", "format.input_color_space": "sRGB", "format.channels": "auto"}},
    })
    return wf


def build_all() -> dict:
    return {
        API / "01_concept_qwen_image21.json": build_concept(),
        API / "02_hero_tpose_qwen_edit2511.json": build_hero_tpose(),
        API / "03_lowpoly_asset_trellis2_core.json": build_lowpoly_core(),
        API / "03b_lowpoly_asset_trellis2_modular.json": build_lowpoly_modular(),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    bad = 0
    for path, wf in build_all().items():
        text = json.dumps(wf, indent=1, ensure_ascii=False) + "\n"
        if a.check:
            cur = path.read_text(encoding="utf-8") if path.is_file() else ""
            if not cur or json.loads(cur) != json.loads(text):
                print("OUT OF DATE:", path.relative_to(ROOT)); bad += 1
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            print(f"wrote {path.relative_to(ROOT)}: {len(wf)} nodes")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
