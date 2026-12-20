"""Build the API-format ComfyUI workflows of the CharacterPipeline and the ModuleTemplate.

Usage: python scripts/build_workflows.py [--check]

Writes:
  workflows/CharacterPipeline/api/*.json   (stage workflows, e2e_01_concept_to_04_cleanup, e2e_08_bake_to_09_rig)
  workflows/ModuleTemplate/api/example_text_to_image.json

All graphs are the exact node stacks proven on AMD (RX 7800 XT / ROCm 10.2 / ComfyUI 0.49.0).
Inputs referenced in ComfyUI/input use the portable `cp_*` names that scripts/run_pipeline.py stages;
there are no machine-specific paths anywhere in the workflows.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PIPE_API = ROOT / "workflows" / "CharacterPipeline" / "api"
TEMPLATE_API = ROOT / "workflows" / "ModuleTemplate" / "api"

# ----------------------------------------------------------------------------- shared prompts / settings
SUFFIX = (" Full-body character concept art, front view, standing in a clean A-pose: arms straight and angled 45 degrees away from the torso, "
          "hands open and empty, legs shoulder-width apart with a clear gap between the legs, feet flat on the ground, entire character visible from head to toe and centered. "
          "Square 1:1 composition, plain flat neutral mid-grey background, soft even studio lighting, no cast shadows, no text, no watermark. "
          "Stylized hand-painted game character, chunky heroic proportions, strong readable silhouette, clean painted colour blocks with soft gradients and crisp edges.")

CONCEPT_PROMPT = ("A hulking armoured brute warrior called the Cinder Warden. Soot-blackened iron plate armour with riveted edges, "
                  "a round glowing ember-orange core embedded in the centre of the breastplate casting warm orange light on the surrounding metal, "
                  "a horned iron great-helm with a narrow glowing eye slit, heavy layered pauldrons, thick gauntlets, a short tattered crimson waist cloth to mid-thigh, "
                  "iron greaves and heavy boots. Ash-grey skin visible at the upper arms, short dark beard. Palette: charcoal black, burnt iron grey, ember orange glow, crimson cloth accents." + SUFFIX)
EDIT_PROMPT = (
    "Edit this character into a clean neutral A-pose for 3D modeling: arms straight and angled 45 degrees away from the torso, "
    "hands open with fingers slightly spread and empty, legs shoulder-width apart with a clear gap between them, feet flat and facing forward, "
    "body upright and facing the camera. Keep the exact same character design, armour, colours, glowing chest core, helmet and proportions. "
    "Keep the entire character visible from head to toe, centered on a plain flat neutral grey background with soft even lighting and no cast shadows. "
    "No weapon, no text, square image."
)
VIEWS = [
    # name, prompt, seed, lane base id (stage workflow / e2e workflow)
    ("back", "<sks> back view eye-level shot medium shot", 7102, 30),
    ("right_side", "<sks> right side view eye-level shot medium shot", 7101, 40),
    ("three_quarter", "<sks> front-left quarter view eye-level shot medium shot", 7103, 50),
    ("left_side", "<sks> left side view eye-level shot medium shot", 7104, 60),
]

QWEN21 = {"dit": "qwen_image_2.1_int8_convrot.safetensors", "enc": "qwen3vl_8b_int8_convrot.safetensors", "vae": "qwen_image_2.1_vae_bf16.safetensors"}

BAKE_PARAMS = {
    "blender_path": "blender", "prefer_gpu_baking": True, "hybrid_cpu_gpu_baking": True, "bake_sample_count": 1,
    "bake_normal_detail": True, "normal_map_resolution": 4096,
    "copy_base_color_texture": True, "base_color_resolution": 4096,
    "bake_roughness_texture": True, "roughness_resolution": 2048,
    "bake_metallic_texture": True, "metallic_resolution": 2048,
    "bake_emission_texture": False, "emission_resolution": 1024,
    "bake_ao_texture": False, "ao_resolution": 1024,
    "brighter": False, "auto_bake_margin": True, "bake_margin_pixels": 16, "bake_margin_minimum_pixels": 16, "bake_margin_resolution_divisor": 256,
    "fallback_bake_mode": "ALWAYS", "coverage_probe_sample_count": 4096, "extended_ray_sample_ratio": 0.005, "fallback_minimum_recoverable_samples": 8,
    "tight_cage_extrusion_factor": 0.006, "tight_max_ray_distance_factor": 0.06, "far_cage_extrusion_factor": 0.04, "far_max_ray_distance_factor": 0.16,
    "coverage_alpha_threshold": 0.5, "normal_length_tolerance": 0.35, "neutral_normal_color": "0.5,0.5,1.0,1.0",
    "material_base_color": "0.8,0.8,0.8,1.0", "material_roughness": 0.9, "material_metallic": 0.0, "material_specular_level": 0.5,
}
TRIM_PARAMS = {
    "blender_path": "blender", "target_tris": 300000, "passes": 3, "tolerance": 1.05,
    "intermediate_ratio": 0.5, "last_ratio": 0.25, "final_ratio": 0.2, "triangulate": True, "symmetry": False,
    "voxel_rebuild": True, "relative_voxel_size": 0.0015, "minimum_voxel_size": 1e-06,
    "seal_distance": 0.0001, "seal_max_steps": 100, "seal_keep_trying": True, "timeout_seconds": 1800,
}
DIRECT3D_PARAMS = {
    "resolution": 1536, "start_from": "same as resolution", "steps": 8, "guidance": 4.0, "seed": 0,
    "speed": "lossless", "max_tokens": 150000, "fit_large_meshes": True, "sharp_edges": True,
    "save_file": True, "file_format": "glb", "filename_prefix": "3d/e2e_direct3d_refined",
    "multiview_speed": "quality", "guidance_method": "cfg", "skip_guidance_last_steps": 0,
}
SKIN_PARAMS = {"seed": 0, "num_beams": 10, "top_k": 5, "top_p": 0.95, "temperature": 1.0, "repetition_penalty": 2.0,
               "use_skeleton": False, "bone_names": "mixamo", "postprocess": False, "skeleton_style": "articulation"}


def _load(wf, nid, image):
    wf[str(nid)] = {"class_type": "LoadImage", "inputs": {"image": image}}


def _load3d(wf, nid, model_file, advanced=True):
    cls = "Load3DAdvanced" if advanced else "Load3D"
    if advanced:
        wf[str(nid)] = {"class_type": cls, "inputs": {"model_file": model_file, "viewport_state": {}, "width": 1024, "height": 1024}}
    else:
        wf[str(nid)] = {"class_type": cls, "inputs": {"model_file": model_file, "image": {"image": "example.png", "mask": "example.png", "normal": "example.png", "recording": "", "camera_info": {}, "model_3d_info": []}, "width": 1024, "height": 1024}}


def qwen21_stack(wf, base=1):
    """UNet + KV cache + CLIP + VAE at ids base..base+3."""
    wf.update({
        str(base): {"class_type": "UNETLoader", "inputs": {"unet_name": QWEN21["dit"], "weight_dtype": "default"}},
        str(base + 1): {"class_type": "QwenImage21Cache", "inputs": {"model": [str(base), 0], "device": "auto", "dtype": "default"}},
        str(base + 2): {"class_type": "CLIPLoader", "inputs": {"clip_name": QWEN21["enc"], "type": "qwen_image", "device": "default"}},
        str(base + 3): {"class_type": "VAELoader", "inputs": {"vae_name": QWEN21["vae"]}},
    })


def qwen21_t2i(wf, prompt, seed, prefix, uid=(1, 2, 3, 4, 5, 6, 7, 8, 9), width=1408, height=1408):
    unet, cache, clip, vae, enc, lat, ks, dec, save = (str(i) for i in uid)
    wf.update({
        unet: {"class_type": "UNETLoader", "inputs": {"unet_name": QWEN21["dit"], "weight_dtype": "default"}},
        cache: {"class_type": "QwenImage21Cache", "inputs": {"model": [unet, 0], "device": "auto", "dtype": "default"}},
        clip: {"class_type": "CLIPLoader", "inputs": {"clip_name": QWEN21["enc"], "type": "qwen_image", "device": "default"}},
        vae: {"class_type": "VAELoader", "inputs": {"vae_name": QWEN21["vae"]}},
        enc: {"class_type": "TextEncodeQwenImage21", "inputs": {"clip": [clip, 0], "prompt": prompt, "negative_prompt": "", "resolution": 1024}},
        lat: {"class_type": "EmptyLatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
        ks: {"class_type": "KSampler", "inputs": {"model": [cache, 0], "positive": [enc, 0], "negative": [enc, 1], "latent_image": [lat, 0], "seed": seed, "steps": 25, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
        dec: {"class_type": "VAEDecode", "inputs": {"samples": [ks, 0], "vae": [vae, 0]}},
        save: {"class_type": "SaveImage", "inputs": {"images": [dec, 0], "filename_prefix": prefix}},
    })


def build_01_concept():
    wf = {}
    qwen21_t2i(wf, CONCEPT_PROMPT, 101, "01_concept/concept")
    return wf


def build_02a_front_apose(image="cp_concept.png", prefix="02_turnaround/front_apose"):
    """2a — A-pose front edit with Qwen Image 2.1 Edit (its own graph: keeps the 2.1 model stack alone in VRAM)."""
    wf = {}
    qwen21_stack(wf, 1)
    _load(wf, 10, image)
    wf["5"] = {"class_type": "TextEncodeQwenImage21", "inputs": {"clip": ["3", 0], "prompt": EDIT_PROMPT, "negative_prompt": "", "vae": ["4", 0], "resolution": 1408, "images.image_1": ["10", 0]}}
    wf["7"] = {"class_type": "KSampler", "inputs": {"model": ["2", 0], "positive": ["5", 0], "negative": ["5", 1], "latent_image": ["5", 2], "seed": 7001, "steps": 25, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}}
    wf["8"] = {"class_type": "VAEDecode", "inputs": {"samples": ["7", 0], "vae": ["4", 0]}}
    wf["9"] = {"class_type": "SaveImage", "inputs": {"images": ["8", 0], "filename_prefix": prefix}}
    return wf


def _view_lane(wf, b, name, prompt_text, seed, model, clip, vae, image1, latent, prefix="02_turnaround"):
    b = str(b)
    wf[b] = {"class_type": "TextEncodeQwenImageEditPlus", "inputs": {"clip": [clip, 0], "vae": [vae, 0], "image1": [image1, 0], "prompt": prompt_text}}
    wf[str(int(b) + 1)] = {"class_type": "FluxKontextMultiReferenceLatentMethod", "inputs": {"conditioning": [b, 0], "reference_latents_method": "index_timestep_zero"}}
    wf[str(int(b) + 2)] = {"class_type": "TextEncodeQwenImageEditPlus", "inputs": {"clip": [clip, 0], "vae": [vae, 0], "image1": [image1, 0], "prompt": ""}}
    wf[str(int(b) + 3)] = {"class_type": "FluxKontextMultiReferenceLatentMethod", "inputs": {"conditioning": [str(int(b) + 2), 0], "reference_latents_method": "index_timestep_zero"}}
    wf[str(int(b) + 4)] = {"class_type": "KSampler", "inputs": {"model": [model, 0], "positive": [str(int(b) + 1), 0], "negative": [str(int(b) + 3), 0], "latent_image": [latent, 0], "seed": seed, "steps": 4, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}}
    wf[str(int(b) + 5)] = {"class_type": "VAEDecode", "inputs": {"samples": [str(int(b) + 4), 0], "vae": [vae, 0]}}
    wf[str(int(b) + 6)] = {"class_type": "SaveImage", "inputs": {"images": [str(int(b) + 5), 0], "filename_prefix": f"{prefix}/{name}"}}


def build_02b_turnaround_views():
    """2b — four Qwen-Image-Edit-2511 views from the A-pose front (own graph: the 19.5 GB 2511 stack offloads alone)."""
    wf = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "qwen_image_edit_2511_int8_convrot.safetensors", "weight_dtype": "default"}},
        "2": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["1", 0], "lora_name": "qwen-image-edit-2511-multiple-angles-lora.safetensors", "strength_model": 0.9}},
        "3": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["2", 0], "shift": 3.1}},
        "4": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen_2.5_vl_7b_fp8_scaled.safetensors", "type": "qwen_image", "device": "default"}},
        "5": {"class_type": "VAELoader", "inputs": {"vae_name": "qwen_image_vae.safetensors"}},
        "10": {"class_type": "LoadImage", "inputs": {"image": "cp_front_apose.png"}},
        "11": {"class_type": "FluxKontextImageScale", "inputs": {"image": ["10", 0]}},
        "12": {"class_type": "VAEEncode", "inputs": {"pixels": ["11", 0], "vae": ["5", 0]}},
        "13": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["3", 0], "lora_name": "Qwen-Image-Edit-2511-Lightning-4steps-V1.0-bf16.safetensors", "strength_model": 1.0}},
        "14": {"class_type": "CFGNorm", "inputs": {"model": ["13", 0], "strength": 1.0, "pre_cfg": False}},
    }
    for name, prompt_text, seed, b in VIEWS:
        _view_lane(wf, b, name, prompt_text, seed, model="14", clip="4", vae="5", image1="11", latent="12")
    return wf


def add_view_lane(wf, b, name, prompt_text, seed):
    _view_lane(wf, b, name, prompt_text, seed, model="24", clip="25", vae="26", image1="27", latent="28")


def build_03_image_to_3d():
    wf = {}
    _load(wf, 1, "cp_front_apose.png")
    _load(wf, 2, "cp_back.png")
    _load(wf, 3, "cp_right_side.png")
    wf["4"] = {"class_type": "LoadBackgroundRemovalModel", "inputs": {"bg_removal_name": "birefnet.safetensors"}}
    wf["5"] = {"class_type": "RemoveBackground", "inputs": {"bg_removal_model": ["4", 0], "image": ["1", 0], "resolution": 1024}}
    wf["6"] = {"class_type": "RemoveBackground", "inputs": {"bg_removal_model": ["4", 0], "image": ["2", 0], "resolution": 1024}}
    wf["7"] = {"class_type": "RemoveBackground", "inputs": {"bg_removal_model": ["4", 0], "image": ["3", 0], "resolution": 1024}}
    wf["8"] = {"class_type": "VecShapeModelLoader", "inputs": {"model": "VecShape_int8", "dit_attention": "auto", "decoder_attention": "auto", "dit_matmul": "fp16_accum", "decoder_matmul": "fp16_accum", "dinov2": "facebook/dinov2-large"}}
    wf["9"] = {"class_type": "VecShapeSampler", "inputs": {"vecshape_model": ["8", 0], "image": ["1", 0], "seed": 0, "steps": 50, "guidance_scale": 5.0, "num_latents": 4096, "mask_mode": "foreground is white (RemoveBackground)", "keep_on_gpu": False, "mask": ["5", 0]}}
    wf["10"] = {"class_type": "VecShapeDecode", "inputs": {"vecshape_model": ["8", 0], "latents": ["9", 0], "resolution": 512, "chunk_size": 32768, "band_width": 0.95, "marching_cubes": "auto", "keep_on_gpu": False}}
    wf["11"] = {"class_type": "SaveGLB", "inputs": {"mesh": ["10", 0], "filename_prefix": "03_image_to_3d/vecshape_coarse"}}
    wf["12"] = {"class_type": "Direct3DV3RefineMultiview", "inputs": {
        **DIRECT3D_PARAMS, "mesh": ["10", 0], "image": ["1", 0], "mask": ["5", 0],
        "back_image": ["2", 0], "back_mask": ["6", 0], "right_image": ["3", 0], "right_mask": ["7", 0]}}
    wf["13"] = {"class_type": "SaveGLB", "inputs": {"mesh": ["12", 0], "filename_prefix": "03_image_to_3d/direct3d_refined"}}
    return wf


def build_04_cleanup():
    wf = {}
    _load3d(wf, 1, "cp_refined.glb")
    wf["2"] = {"class_type": "Get3DComponents", "inputs": {"model_3d": ["1", 0]}}
    wf["3"] = {"class_type": "MeshReconstructWithQuad", "inputs": {"mesh": ["2", 0], "remesh_band": 1.0, "resolution": 512, "remove_floaters": True, "remove_inner_faces": False}}
    wf["4"] = {"class_type": "WTiVoNativeMeshToMesh", "inputs": {"mesh": ["3", 0], "input_res": 512, "final_res": 512, "proxy_points": 1000000, "proxy_eps_scale": 1.0, "proxy_feature_weight": 1.5, "lambda_fill": 20.0, "threads": 8, "thin_iso_vox": 0.0, "faithc_component_mode": "keep_all"}}
    wf["5"] = {"class_type": "LODTailorTheMeshTrimmer", "inputs": {"mesh": ["4", 0], **TRIM_PARAMS}}
    wf["6"] = {"class_type": "SaveGLB", "inputs": {"mesh": ["5", 0], "filename_prefix": "04_cleanup/clean_raw_300k"}}
    return wf


def build_05a_retopo_lato2():
    wf = {}
    _load3d(wf, 1, "cp_clean_300k.glb")
    wf["2"] = {"class_type": "Get3DComponents", "inputs": {"model_3d": ["1", 0]}}
    wf["3"] = {"class_type": "LATO2Remesh", "inputs": {
        "mesh": ["2", 0], "vertex_count": 5000, "seed": 42, "model_file": "none", "input_path": "",
        "filename_prefix": "lato2_character", "vflow_steps": 24, "tflow_steps": 50, "cfg": 3.0,
        "remove_inner_walls": True, "rebuild_surface": True}}
    wf["4"] = {"class_type": "SaveGLB", "inputs": {"mesh": ["3", 0], "filename_prefix": "05_retopo/lato2"}}
    return wf


def build_07_texture():
    wf = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "flux-2-klein-base-9b_int8_convrot.safetensors", "weight_dtype": "default"}},
        "2": {"class_type": "BlockSparseAttention", "inputs": {"model": ["1", 0], "selection": "sla", "selection.keep_percent": 20.0,
              "start_percent": 0.0, "end_percent": 1.0, "dense_blocks": "", "min_tokens": 12288, "extra_tokens": 256,
              "sink_conditioning": "exact_kv_and_rows", "verbose": True}},
        "3": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["2", 0], "lora_name": "flux-2-klein-9b_distill_lora_avg_rank_345_bf16.safetensors", "strength_model": 0.5}},
        "4": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["3", 0], "lora_name": "ultratex_flux2_klein_9b_albedo_lora_bf16.safetensors", "strength_model": 1.0}},
        "5": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["2", 0], "lora_name": "ultratex_flux2_klein_9b_metallic_roughness_lora_bf16.safetensors", "strength_model": 1.0}},
        "6": {"class_type": "ConditioningLoader", "inputs": {"conditioning_name": "flux-2-klein-9b_empty_prompt.safetensors"}},
        "7": {"class_type": "VAELoader", "inputs": {"vae_name": "ultratex_flux2_vae_fp32.safetensors"}},
        "10": {"class_type": "Load3DAdvanced", "inputs": {"model_file": "cp_highpoly_uv.glb", "viewport_state": {}, "width": 1024, "height": 1024}},
        "11": {"class_type": "Get3DComponents", "inputs": {"model_3d": ["10", 0]}},
        "12": {"class_type": "CreateCameraOrbit", "inputs": {"camera_info": ["11", 0], "count": 4, "yaw": 360.0, "pitch": 0.0, "poles": "top and bottom"}},
        "13": {"class_type": "RenderMesh", "inputs": {"mesh": ["11", 0], "mode": "world normal", "width": 1024, "height": 1024, "background": "#ffffff", "camera_info": ["12", 0]}},
        "14": {"class_type": "LoadImage", "inputs": {"image": "cp_front_apose.png"}},
        "15": {"class_type": "ResizeAndPadImage", "inputs": {"image": ["14", 0], "target_width": 512, "target_height": 512, "padding_color": "white", "interpolation": "area"}},
        "16": {"class_type": "LoadBackgroundRemovalModel", "inputs": {"bg_removal_name": "birefnet.safetensors"}},
        "17": {"class_type": "RemoveBackground", "inputs": {"bg_removal_model": ["16", 0], "image": ["15", 0], "resolution": 512}},
        # Albedo conditioning: extra turnaround views ON (right/back/left required).
        "20": {"class_type": "UltraTexConditioning", "inputs": {"conditioning": ["6", 0], "vae": ["7", 0], "normals": ["13", 0], "masks": ["13", 1],
               "reference": ["15", 0], "reference_mask": ["17", 0], "extra_views": "on"}},
        # MR conditioning: extra views OFF. The extra views are colour references; feeding them to the metallic/roughness
        # pass pushes metallic onto cloth/skin (crimson 0.57 / skin 0.45 instead of ~0.03 / ~0.04) and roughness up globally.
        "22": {"class_type": "UltraTexConditioning", "inputs": {"conditioning": ["6", 0], "vae": ["7", 0], "normals": ["13", 0], "masks": ["13", 1],
               "reference": ["15", 0], "reference_mask": ["17", 0], "extra_views": "off"}},
        "21": {"class_type": "EmptyFlux2LatentImage", "inputs": {"width": 1024, "height": 1024, "batch_size": 6}},
        "30": {"class_type": "KSampler", "inputs": {"model": ["4", 0], "positive": ["20", 0], "negative": ["20", 0], "latent_image": ["21", 0], "seed": 1, "steps": 4, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
        "31": {"class_type": "VAEDecode", "inputs": {"samples": ["30", 0], "vae": ["7", 0]}},
        "32": {"class_type": "BakeTextureFromViews", "inputs": {"mesh": ["11", 0], "images": ["31", 0], "camera_info": ["12", 0], "resolution": 4096, "blend_exponent": 4.0, "fill_unseen": True}},
        "40": {"class_type": "KSampler", "inputs": {"model": ["5", 0], "positive": ["22", 0], "negative": ["22", 0], "latent_image": ["21", 0], "seed": 4, "steps": 8, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
        "41": {"class_type": "VAEDecode", "inputs": {"samples": ["40", 0], "vae": ["7", 0]}},
        "42": {"class_type": "BakeTextureFromViews", "inputs": {"mesh": ["11", 0], "images": ["41", 0], "camera_info": ["12", 0], "resolution": 4096, "blend_exponent": 4.0, "fill_unseen": True}},
        "43": {"class_type": "SplitImageChannels", "inputs": {"image": ["42", 0]}},
        "50": {"class_type": "SaveImageAdvanced", "inputs": {"images": ["32", 0], "filename_prefix": "07_texture/albedo", "format": "png", "format.bit_depth": "8-bit", "format.input_color_space": "sRGB", "format.channels": "auto"}},
        "51": {"class_type": "SaveImageAdvanced", "inputs": {"images": ["43", 1], "filename_prefix": "07_texture/roughness", "format": "png", "format.bit_depth": "8-bit", "format.input_color_space": "sRGB", "format.channels": "grayscale (1 channel)"}},
        "52": {"class_type": "SaveImageAdvanced", "inputs": {"images": ["43", 2], "filename_prefix": "07_texture/metallic", "format": "png", "format.bit_depth": "8-bit", "format.input_color_space": "sRGB", "format.channels": "grayscale (1 channel)"}},
        "53": {"class_type": "SaveImageAdvanced", "inputs": {"images": ["31", 0], "filename_prefix": "07_texture/views_albedo", "format": "png", "format.bit_depth": "8-bit", "format.input_color_space": "sRGB", "format.channels": "auto"}},
        "60": {"class_type": "ApplyTextureToMesh", "inputs": {"mesh": ["11", 0], "base_color": ["50", 0], "roughness": ["51", 0], "metallic": ["52", 0]}},
        "61": {"class_type": "SaveGLB", "inputs": {"mesh": ["60", 0], "filename_prefix": "07_texture/textured"}},
    }
    # Extra-views lane: all THREE additional canonical views are required (right, back, left).
    # The reference views are wired at their native 1024x1024 (like the target view renders): downscaling them to
    # 512 first produced flat grey/white dropouts on the back tile; native-size views paint it like the baseline.
    for name, img, li in (("right", "cp_right_side.png", 70), ("back", "cp_back.png", 72), ("left", "cp_left_side.png", 74)):
        _load(wf, li, img)
        wf["20"]["inputs"][f"extra_views.{name}"] = [str(li), 0]
    return wf


def build_07b_texture_ultratex_modular():
    """Optional high-fidelity texture pass (stage 7 variant): UltraTex Modular pack (fork DohmBoy64Bit/UltraTex-ComfyUI-nodes)
    with 10 albedo views at 2048 (6 canonical + 4 guided 45-degree), Real-ESRGAN view enhancement, MR pass at 1536 and an
    8192 px Quality bake. Uses this repo's native models (flux-2-klein-base-9b_int8_convrot + ultratex_flux2_vae_fp32 +
    flux-2-klein-9b_empty_prompt embedding + the released UltraTex PEFT adapters / foreground decoder, installed by
    `python setup.py --only ultratex_modular`)."""
    sample = 2048
    return {
        "1": {"class_type": "Load3DAdvanced", "inputs": {"model_file": "cp_highpoly_uv.glb", "viewport_state": {}, "width": 1024, "height": 1024}},
        "2": {"class_type": "Get3DComponents", "inputs": {"model_3d": ["1", 0]}},
        "3": {"class_type": "LoadImage", "inputs": {"image": "cp_front_apose.png"}},
        "4": {"class_type": "LoadBackgroundRemovalModel", "inputs": {"bg_removal_name": "birefnet.safetensors"}},
        "5": {"class_type": "RemoveBackground", "inputs": {"bg_removal_model": ["4", 0], "image": ["3", 0], "resolution": 1024}},
        "6": {"class_type": "UTXConfigureRuntime", "inputs": {"spill_directory": "", "ram_cache_mb": 256, "disk_budget_gb": 16.0, "system_headroom_mb": 2048,
              "gpu_headroom_mb": 768, "token_chunk": 4096, "activation_factor": 12.0, "atlas_tile": 512, "decode_tile": 64,
              "performance_mode": "adaptive", "max_vram_mb": 0, "adaptive_diagnostics": False}},
        "7": {"class_type": "UTXPrepareTextureV25", "inputs": {"mesh": ["2", 0], "reference": ["3", 0], "mask": ["5", 0], "runtime": ["6", 0],
              "alignment": "front", "mask_polarity": "foreground", "normal_mode": "auto_smooth", "normal_view_resolution": sample,
              "camera_fit": "native_mesh_fit", "image_margin_percent": 2.0, "image_padding_pixels": 8, "reference_zoom": 1.0,
              "view_reference_strength": 0.5}},
        "8": {"class_type": "UNETLoader", "inputs": {"unet_name": "flux-2-klein-base-9b_int8_convrot.safetensors", "weight_dtype": "default"}},
        "9": {"class_type": "VAELoader", "inputs": {"vae_name": "ultratex_flux2_vae_fp32.safetensors"}},
        "10": {"class_type": "UTXApplyForegroundDecoder", "inputs": {"vae": ["9", 0], "decoder_name": "ultratex_flux2_decoder.pt"}},
        "11": {"class_type": "ConditioningLoader", "inputs": {"conditioning_name": "flux-2-klein-9b_empty_prompt.safetensors"}},
        "12": {"class_type": "UTXGenerateTextureViewsV23", "inputs": {"source": ["7", 0], "model": ["8", 0], "vae": ["10", 0], "positive": ["11", 0],
              "lora_name": "ultratex_flux2.safetensors", "lora_strength": 1.0, "decoder_name": "ultratex_flux2_decoder.pt", "task": "albedo",
              "view_resolution": sample, "view_count": 10, "seed": 0, "steps": 4, "guidance": 4.0, "denoise": 1.0, "sparse_retention": 0.2,
              "extra_angle_mode": "guided", "extra_denoise": 1.0, "extra_steps": 4, "tiled_decode": True, "refine_denoise": 0.0,
              "refine_steps": 4, "fast_decode": True}},
        "13": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": "realesr-general-x4v3.pth"}},
        "14": {"class_type": "UTXIntelligentViewEnhancer", "inputs": {"setup": ["12", 3], "views": ["12", 0], "upscale_model": ["13", 0],
              "enabled": True, "crop": True, "padding_percent": 0.0, "square_crop": False, "mask_mode": "geometry",
              "upscaler": "Comfy upscale model", "target": "Native model scale", "strength": 1.0, "vram_mode": "Adaptive",
              "seed": 0, "debug_preview": False}},
        "20": {"class_type": "UTXGenerateTextureViewsV23", "inputs": {"source": ["7", 0], "model": ["8", 0], "vae": ["10", 0], "positive": ["11", 0],
              "lora_name": "ultratex_flux2_mr.safetensors", "lora_strength": 1.0, "decoder_name": "ultratex_flux2_decoder.pt", "task": "mr",
              "view_resolution": 1536, "view_count": 6, "seed": 0, "steps": 4, "guidance": 4.0, "denoise": 1.0, "sparse_retention": 0.2,
              "extra_angle_mode": "guided", "extra_denoise": 1.0, "extra_steps": 4, "tiled_decode": True, "refine_denoise": 0.0,
              "refine_steps": 4, "fast_decode": True}},
        "21": {"class_type": "UTXFastSurfaceTextureBaker", "inputs": {"albedo_setup": ["12", 3], "albedo_views": ["14", 0],
              "mr_setup": ["20", 3], "mr_views": ["20", 0], "texture_size": 8192, "upscale_mode": "Quality", "device": "auto"}},
        "22": {"class_type": "SaveGLB", "inputs": {"mesh": ["21", 0], "filename_prefix": "07_texture/modular8k/textured_8k"}},
        "23": {"class_type": "SaveImage", "inputs": {"images": ["12", 2], "filename_prefix": "07_texture/modular8k/albedo_contact"}},
        "24": {"class_type": "SaveImage", "inputs": {"images": ["20", 2], "filename_prefix": "07_texture/modular8k/mr_contact"}},
        "26": {"class_type": "SaveImageAdvanced", "inputs": {"images": ["21", 2], "filename_prefix": "07_texture/modular8k/basecolor_8k", "format": "png",
              "format.bit_depth": "8-bit", "format.input_color_space": "sRGB", "format.channels": "auto"}},
    }


def build_08a_bake():
    wf = {}
    _load3d(wf, 1, "cp_textured.glb")
    _load3d(wf, 2, "cp_lowpoly_uv.glb")
    wf["3"] = {"class_type": "LODTailorBakeForger", "inputs": {"high_poly": ["1", 0], "low_poly": ["2", 0], **BAKE_PARAMS}}
    wf["5"] = {"class_type": "SaveImageAdvanced", "inputs": {"images": ["3", 1], "filename_prefix": "08_bake/basecolor", "format": "png", "format.bit_depth": "8-bit", "format.input_color_space": "sRGB", "format.channels": "auto"}}
    wf["6"] = {"class_type": "SaveImageAdvanced", "inputs": {"images": ["3", 2], "filename_prefix": "08_bake/normal", "format": "png", "format.bit_depth": "8-bit", "format.input_color_space": "sRGB", "format.channels": "auto"}}
    wf["7"] = {"class_type": "SaveImageAdvanced", "inputs": {"images": ["3", 3], "filename_prefix": "08_bake/roughness", "format": "png", "format.bit_depth": "8-bit", "format.input_color_space": "sRGB", "format.channels": "grayscale (1 channel)"}}
    wf["8"] = {"class_type": "SaveImageAdvanced", "inputs": {"images": ["3", 4], "filename_prefix": "08_bake/metallic", "format": "png", "format.bit_depth": "8-bit", "format.input_color_space": "sRGB", "format.channels": "grayscale (1 channel)"}}
    return wf


def build_08b_assemble():
    wf = {}
    _load3d(wf, 1, "cp_lowpoly_uv.glb")
    wf["2"] = {"class_type": "Get3DComponents", "inputs": {"model_3d": ["1", 0]}}
    for nid, name in ((10, "cp_basecolor.png"), (11, "cp_normal.png"), (12, "cp_roughness.png"), (13, "cp_metallic.png"), (14, "cp_ao.png")):
        _load(wf, nid, name)
    wf["20"] = {"class_type": "ApplyTextureToMesh", "inputs": {"mesh": ["2", 0], "base_color": ["10", 0], "normal_map": ["11", 0], "roughness": ["12", 0], "metallic": ["13", 0], "occlusion": ["14", 0]}}
    wf["21"] = {"class_type": "SaveGLB", "inputs": {"mesh": ["20", 0], "filename_prefix": "08_bake/final_lowpoly"}}
    return wf


def build_09_rig():
    wf = {}
    _load3d(wf, 1, "cp_rig_input.glb")
    wf["2"] = {"class_type": "SkinTokensModelLoader", "inputs": {"model_name": "skintokens_int8_convrot.safetensors"}}
    wf["3"] = {"class_type": "SkinTokensGenerator", "inputs": {"model": ["2", 0], "model_3d": ["1", 0], **SKIN_PARAMS}}
    wf["4"] = {"class_type": "SaveGLB", "inputs": {"mesh": ["3", 0], "filename_prefix": "09_rig/rigged"}}
    return wf


def build_e2e_concept_to_cleanup():
    """One graph: (text concept | uploaded image 1B) -> A-pose edit -> 4 turnaround views -> masks -> VecShape ->
    Direct3D-V3 multiview -> MeshQuad -> WTiVo -> Trimmer. Mirrors the proven e2e concept-to-cleanup graph plus the
    1B selector and the 4th (left side) view lane needed by UltraTex extra views."""
    wf = {}
    qwen21_t2i(wf, CONCEPT_PROMPT, 101, "e2e/01_concept", uid=(1, 2, 3, 4, 5, 6, 7, 8, 9))
    wf["9"]["inputs"]["images"] = ["76", 0]   # saved source = selected source (text concept or 1B upload)
    wf["9"]["inputs"]["filename_prefix"] = "e2e/01_concept_source"
    # selector: 74 upload, 75 boolean, 76 switch; false -> text concept (node 8), true -> image (node 74)
    _load(wf, 74, "cp_source_image.png")
    wf["75"] = {"class_type": "PrimitiveBoolean", "inputs": {"value": False}}
    wf["76"] = {"class_type": "ComfySwitchNode", "inputs": {"switch": ["75", 0], "on_false": ["8", 0], "on_true": ["74", 0]}}
    # 2a A-pose edit (reuses qwen21 stack 1-4 and node 3 CLIP / 4 VAE)
    wf.update({
        "10": {"class_type": "TextEncodeQwenImage21", "inputs": {"clip": ["3", 0], "prompt": EDIT_PROMPT, "negative_prompt": "", "vae": ["4", 0], "resolution": 1408, "images.image_1": ["76", 0]}},
        "11": {"class_type": "KSampler", "inputs": {"model": ["2", 0], "positive": ["10", 0], "negative": ["10", 1], "latent_image": ["10", 2], "seed": 7001, "steps": 25, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
        "12": {"class_type": "VAEDecode", "inputs": {"samples": ["11", 0], "vae": ["4", 0]}},
        "13": {"class_type": "SaveImage", "inputs": {"images": ["12", 0], "filename_prefix": "e2e/02_front_apose"}},
    })
    # 2b 2511 model stack
    wf.update({
        "20": {"class_type": "UNETLoader", "inputs": {"unet_name": "qwen_image_edit_2511_int8_convrot.safetensors", "weight_dtype": "default"}},
        "21": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["20", 0], "lora_name": "qwen-image-edit-2511-multiple-angles-lora.safetensors", "strength_model": 0.9}},
        "22": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["21", 0], "shift": 3.1}},
        "23": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["22", 0], "lora_name": "Qwen-Image-Edit-2511-Lightning-4steps-V1.0-bf16.safetensors", "strength_model": 1.0}},
        "24": {"class_type": "CFGNorm", "inputs": {"model": ["23", 0], "strength": 1.0, "pre_cfg": False}},
        "25": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen_2.5_vl_7b_fp8_scaled.safetensors", "type": "qwen_image", "device": "default"}},
        "26": {"class_type": "VAELoader", "inputs": {"vae_name": "qwen_image_vae.safetensors"}},
        "27": {"class_type": "FluxKontextImageScale", "inputs": {"image": ["12", 0]}},
        "28": {"class_type": "VAEEncode", "inputs": {"pixels": ["27", 0], "vae": ["26", 0]}},
    })
    lane_bases = {}
    for name, prompt_text, seed, b in VIEWS:
        b = 80 if name == "left_side" else b
        lane_bases[name] = b
        add_view_lane(wf, b, name, prompt_text, seed)
        wf[str(b + 6)]["inputs"]["filename_prefix"] = f"e2e/02_{name}"
    back_img = [str(lane_bases["back"] + 5), 0]
    right_img = [str(lane_bases["right_side"] + 5), 0]
    # 3 masks + VecShape + Direct3D
    wf.update({
        "60": {"class_type": "LoadBackgroundRemovalModel", "inputs": {"bg_removal_name": "birefnet.safetensors"}},
        "61": {"class_type": "RemoveBackground", "inputs": {"bg_removal_model": ["60", 0], "image": ["12", 0], "resolution": 1024}},
        "62": {"class_type": "RemoveBackground", "inputs": {"bg_removal_model": ["60", 0], "image": back_img, "resolution": 1024}},
        "63": {"class_type": "RemoveBackground", "inputs": {"bg_removal_model": ["60", 0], "image": right_img, "resolution": 1024}},
        "64": {"class_type": "VecShapeModelLoader", "inputs": {"model": "VecShape_int8", "dit_attention": "auto", "decoder_attention": "auto", "dit_matmul": "fp16_accum", "decoder_matmul": "fp16_accum", "dinov2": "facebook/dinov2-large"}},
        "65": {"class_type": "VecShapeSampler", "inputs": {"vecshape_model": ["64", 0], "image": ["12", 0], "seed": 0, "steps": 50, "guidance_scale": 5.0, "num_latents": 4096, "mask_mode": "foreground is white (RemoveBackground)", "keep_on_gpu": False, "mask": ["61", 0]}},
        "66": {"class_type": "VecShapeDecode", "inputs": {"vecshape_model": ["64", 0], "latents": ["65", 0], "resolution": 512, "chunk_size": 32768, "band_width": 0.95, "marching_cubes": "auto", "keep_on_gpu": False}},
        "67": {"class_type": "SaveGLB", "inputs": {"mesh": ["66", 0], "filename_prefix": "e2e/03_vecshape_coarse"}},
        "68": {"class_type": "Direct3DV3RefineMultiview", "inputs": {
            **DIRECT3D_PARAMS, "mesh": ["66", 0], "image": ["12", 0], "mask": ["61", 0],
            "back_image": back_img, "back_mask": ["62", 0], "right_image": right_img, "right_mask": ["63", 0]}},
        "70": {"class_type": "MeshReconstructWithQuad", "inputs": {"mesh": ["68", 0], "remesh_band": 1.0, "resolution": 512, "remove_floaters": True, "remove_inner_faces": False}},
        "71": {"class_type": "WTiVoNativeMeshToMesh", "inputs": {"mesh": ["70", 0], "input_res": 512, "final_res": 512, "proxy_points": 1000000, "proxy_eps_scale": 1.0, "proxy_feature_weight": 1.5, "lambda_fill": 20.0, "threads": 8, "thin_iso_vox": 0.0, "faithc_component_mode": "keep_all"}},
        "72": {"class_type": "LODTailorTheMeshTrimmer", "inputs": {"mesh": ["71", 0], **TRIM_PARAMS}},
        "73": {"class_type": "SaveGLB", "inputs": {"mesh": ["72", 0], "filename_prefix": "e2e/04_clean_300k"}},
    })
    return wf


def build_e2e_bake_to_rig():
    wf = {}
    _load3d(wf, 1, "cp_textured.glb")
    _load3d(wf, 2, "cp_lowpoly_uv.glb")
    wf["3"] = {"class_type": "LODTailorBakeForger", "inputs": {"high_poly": ["1", 0], "low_poly": ["2", 0], **BAKE_PARAMS}}
    wf["10"] = {"class_type": "Get3DComponents", "inputs": {"model_3d": ["2", 0]}}
    _load(wf, 11, "cp_ao.png")
    wf["12"] = {"class_type": "ApplyTextureToMesh", "inputs": {"mesh": ["10", 0], "base_color": ["3", 1], "normal_map": ["3", 2], "roughness": ["3", 3], "metallic": ["3", 4], "occlusion": ["11", 0]}}
    wf["13"] = {"class_type": "SkinTokensModelLoader", "inputs": {"model_name": "skintokens_int8_convrot.safetensors"}}
    wf["14"] = {"class_type": "SkinTokensGenerator", "inputs": {"model": ["13", 0], "model_3d": ["12", 0], **SKIN_PARAMS}}
    wf["15"] = {"class_type": "SaveGLB", "inputs": {"mesh": ["14", 0], "filename_prefix": "e2e/final_rigged"}}
    return wf


def build_module_example():
    """Smallest useful module workflow: text-to-image with Qwen Image 2.1 (same node stack as 01_concept)."""
    wf = {}
    qwen21_t2i(wf, "A brass steam-valve prop, game-ready concept art, plain neutral grey background, soft studio lighting, no text.", 42, "module_example/prop")
    return wf


BUILDERS = {
    PIPE_API / "01_concept.json": build_01_concept,
    PIPE_API / "02a_front_apose.json": build_02a_front_apose,
    PIPE_API / "02b_turnaround_views.json": build_02b_turnaround_views,
    PIPE_API / "03_image_to_3d.json": build_03_image_to_3d,
    PIPE_API / "04_cleanup.json": build_04_cleanup,
    PIPE_API / "05a_retopo_lato2.json": build_05a_retopo_lato2,
    PIPE_API / "07_texture.json": build_07_texture,
    PIPE_API / "07b_texture_ultratex_modular.json": build_07b_texture_ultratex_modular,
    PIPE_API / "08a_bake.json": build_08a_bake,
    PIPE_API / "08b_assemble.json": build_08b_assemble,
    PIPE_API / "09_rig.json": build_09_rig,
    PIPE_API / "e2e_01_concept_to_04_cleanup.json": build_e2e_concept_to_cleanup,
    PIPE_API / "e2e_08_bake_to_09_rig.json": build_e2e_bake_to_rig,
    TEMPLATE_API / "example_text_to_image.json": build_module_example,
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="verify checked-in files match the generator output")
    a = ap.parse_args()
    bad = 0
    for path, fn in BUILDERS.items():
        wf = fn()
        text = json.dumps(wf, indent=1, ensure_ascii=False) + "\n"
        if a.check:
            cur = path.read_text(encoding="utf-8") if path.is_file() else ""
            if json.loads(cur or "{}") != json.loads(text):
                print("OUT OF DATE:", path.relative_to(ROOT))
                bad += 1
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            print(f"wrote {path.relative_to(ROOT)}: {len(wf)} nodes")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
