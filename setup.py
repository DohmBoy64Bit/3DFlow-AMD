#!/usr/bin/env python3
"""One-shot, self-contained setup for 3DFlow-AMD (Windows or Linux, AMD ROCm GPU, Python 3.10+ to launch).

    python setup.py                          # full setup: venv + ROCm PyTorch, ComfyUI v0.49.0, custom nodes, models, LATO.2
    python setup.py --reuse-models DIR ...   # link model files already downloaded elsewhere (hardlinks), then fetch what is missing
    python setup.py --only venv,nodes        # run selected steps only (venv, comfyui, nodes, models, lato2, config)
    python setup.py --gfx gfx1101            # force the ROCm GPU architecture extra (auto-detected from the GPU name)
    python setup.py --no-sage                # skip the optional SageAttention-ROCm / triton-windows packages
    python setup.py --only trellis2          # optional CharacterPipeline-Trellis2 models (Comfy-Org/TRELLIS.2, ~8.5 GB; core 0.49 nodes)
    python setup.py --only game              # optional GodotGamePipeline tools into ./tools (Godot 4.8 standard + mono; Godot MCP Pro via --godot-mcp-pro)
    python setup.py --only mr_mak            # optional Mr. Mak Workspace CLI-agent harness into ./tools + our godot-game-pipeline skill

Everything is installed INSIDE this folder:
    venv/            Python 3.12 virtual environment with ROCm PyTorch (torch 2.15.0+rocm10.2.0, torchvision 0.29.2+rocm10.2.0)
    comfyui/         ComfyUI at tag v0.49.0 (git clone) + its requirements in the venv
    comfyui/custom_nodes/  custom nodes (public forks + upstream) cloned from GitHub
    comfyui/models/  model weights
    config.local.json  machine-local paths (git-ignored); Blender is detected and can be overridden there

Downloads are strictly sequential (one file at a time). Nothing outside this folder (except Blender, which is used
from its existing install) is required afterwards. Run with a system Python; the script only needs the standard
library and drives the venv's Python for all package/model work.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
IS_WIN = os.name == "nt"
PY_EXE = "Scripts/python.exe" if IS_WIN else "bin/python"

COMFY_REPO = "https://github.com/comfyanonymous/ComfyUI.git"
COMFY_TAG = "v0.49.0"
TORCH_INDEX = "https://stable.repo.amd.com/rocm/whl-next/"
TORCH_VERSION = "2.15.0+rocm10.2.0"
TORCHVISION_VERSION = "0.29.2+rocm10.2.0"

# folder name in comfyui/custom_nodes -> git url
NODES = [
    ("ComfyUI-VecShape", "https://github.com/DohmBoy64Bit/VecShape-ComfyUI-nodes-AMD.git"),
    ("ComfyUI-Direct3D-V3", "https://github.com/DohmBoy64Bit/Direct3D-V3_Comfyui_Nodes_AMD.git"),
    ("ComfyUI-WTiVo-WatertightVoxel-AMD", "https://github.com/DohmBoy64Bit/ComfyUI-WTiVo-WatertightVoxel-AMD.git"),
    ("ComfyUI-Mesh-Quad-Reconstruct-AMD", "https://github.com/DohmBoy64Bit/ComfyUI-Mesh-Quad-Reconstruct.git"),
    ("LODTailor-The-Mesh-Trimmer-ComfyuiNode", "https://github.com/DohmBoy64Bit/LODTailor-The-Mesh-Trimmer-ComfyuiNode.git"),
    ("LODTailor-Bake-Forger", "https://github.com/DohmBoy64Bit/LODTailor-Bake-Forger.git"),
    ("ComfyUI-SkinTokens", "https://github.com/Aero-Ex/ComfyUI-SkinTokens.git"),
    ("ComfyUI-LATO2", "https://github.com/ZGltYQ/ComfyUI-LATO2.git"),   # upstream; AMD/ROCm supported natively
]

# Optional high-fidelity texture path (`python setup.py --only ultratex_modular`): AMD fork of the UltraTex-ComfyUI-nodes
# pack (10 views @2048, Real-ESRGAN view enhancement, 8192 Quality bake) + the released UltraTex PEFT adapters and the
# foreground-aware decoder. The core 07_texture workflow does NOT need any of this.
MODULAR_NODE = ("UltraTex-ComfyUI-nodes", "https://github.com/DohmBoy64Bit/UltraTex-ComfyUI-nodes.git")
MODULAR_FILES = [
    # (hf repo, file in repo, destination relative to the models dir, sha256 or None)
    ("rekuen/Ultratex-Flux2-Klein", "flux2/lora/dit_lora.safetensors", "loras/ultratex_flux2.safetensors",
     "3b1915177a81bc2ab43f501355bf39113df0128e6cbc6fedf8b8621d5e06a01c"),
    ("rekuen/Ultratex-Flux2-Klein", "flux2_mr/lora/dit_lora.safetensors", "loras/ultratex_flux2_mr.safetensors",
     "13e94f5a30a789b1e3e76d8c96cbba5f52fb2f68411e56377f382e145da23fc1"),
    ("rekuen/Ultratex-Flux2-Klein", "flux2/decoder.pt", "ultratex/ultratex_flux2_decoder.pt", None),
]
MODULAR_URLS = [
    ("realesr-general-x4v3.pth", "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesr-general-x4v3.pth",
     "upscale_models/realesr-general-x4v3.pth"),
]

# Optional CharacterPipeline-Trellis2 module (`python setup.py --only trellis2`): native ComfyUI 0.49 TRELLIS.2 weights
# from Comfy-Org/TRELLIS.2 (INT8-convrot UNet + DINOv3 ViT-L vision encoder + shape/texture VAEs, ~8.5 GB total). The
# TRELLIS.2 nodes themselves are core ComfyUI 0.49 - no custom node pack, no custom wheels, no pip installs.
TRELLIS2_FILES = [
    ("Comfy-Org/TRELLIS.2", "diffusion_models/trellis_2_int8_convrot.safetensors", "diffusion_models/trellis_2_int8_convrot.safetensors"),
    ("Comfy-Org/TRELLIS.2", "clip_vision/dino_v3_vit_l.safetensors", "clip_vision/dino_v3_vit_l.safetensors"),
    ("Comfy-Org/TRELLIS.2", "vae/trellis_2_shape_vae_bf16.safetensors", "vae/trellis_2_shape_vae_bf16.safetensors"),
    ("Comfy-Org/TRELLIS.2", "vae/trellis_2_texture_vae_bf16.safetensors", "vae/trellis_2_texture_vae_bf16.safetensors"),
]

# Optional GodotGamePipeline module (`python setup.py --only game`): everything lives in one organised tools folder inside
# this repository: tools/godot/4.8-standard, tools/godot/4.8-mono and tools/godot-mcp-pro (Godot MCP Pro is a paid package
# you provide with --godot-mcp-pro PATH or copy into tools/godot-mcp-pro; it is not redistributed here).
GODOT_VERSION = "4.8"
GODOT_RELEASE = f"{GODOT_VERSION}-stable"
GODOT_STD_URL = f"https://github.com/godotengine/godot/releases/download/{GODOT_RELEASE}/Godot_v{GODOT_RELEASE}_win64.exe.zip"
GODOT_MONO_URL = f"https://github.com/godotengine/godot/releases/download/{GODOT_RELEASE}/Godot_v{GODOT_RELEASE}_mono_win64.zip"

# (repo_id, file path in repo, destination relative to the models dir)
SINGLE_FILES = [
    ("Comfy-Org/Qwen-Image-2.1", "text_encoders/qwen3vl_8b_int8_convrot.safetensors", "text_encoders/qwen3vl_8b_int8_convrot.safetensors"),
    ("Comfy-Org/Qwen-Image-2.1", "diffusion_models/qwen_image_2.1_int8_convrot.safetensors", "diffusion_models/qwen_image_2.1_int8_convrot.safetensors"),
    ("Comfy-Org/Qwen-Image-2.1", "vae/qwen_image_2.1_vae_bf16.safetensors", "vae/qwen_image_2.1_vae_bf16.safetensors"),
    ("Comfy-Org/Qwen-Image_ComfyUI", "split_files/vae/qwen_image_vae.safetensors", "vae/qwen_image_vae.safetensors"),
    ("Comfy-Org/Qwen-Image_ComfyUI", "split_files/text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors", "text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors"),
    ("fal/Qwen-Image-Edit-2511-Multiple-Angles-LoRA", "qwen-image-edit-2511-multiple-angles-lora.safetensors", "loras/qwen-image-edit-2511-multiple-angles-lora.safetensors"),
    ("lightx2v/Qwen-Image-Edit-2511-Lightning", "Qwen-Image-Edit-2511-Lightning-4steps-V1.0-bf16.safetensors", "loras/Qwen-Image-Edit-2511-Lightning-4steps-V1.0-bf16.safetensors"),
    ("Comfy-Org/Qwen-Image-Edit_ComfyUI", "split_files/diffusion_models/qwen_image_edit_2511_int8_convrot.safetensors", "diffusion_models/qwen_image_edit_2511_int8_convrot.safetensors"),
    ("Comfy-Org/UltraTex", "vae/ultratex_flux2_vae_fp32.safetensors", "vae/ultratex_flux2_vae_fp32.safetensors"),
    ("Comfy-Org/UltraTex", "embeddings/flux-2-klein-9b_empty_prompt.safetensors", "embeddings/flux-2-klein-9b_empty_prompt.safetensors"),
    ("Comfy-Org/UltraTex", "loras/flux-2-klein-9b_distill_lora_avg_rank_345_bf16.safetensors", "loras/flux-2-klein-9b_distill_lora_avg_rank_345_bf16.safetensors"),
    ("Comfy-Org/UltraTex", "loras/ultratex_flux2_klein_9b_albedo_lora_bf16.safetensors", "loras/ultratex_flux2_klein_9b_albedo_lora_bf16.safetensors"),
    ("Comfy-Org/UltraTex", "loras/ultratex_flux2_klein_9b_metallic_roughness_lora_bf16.safetensors", "loras/ultratex_flux2_klein_9b_metallic_roughness_lora_bf16.safetensors"),
    ("Comfy-Org/UltraTex", "diffusion_models/flux-2-klein-base-9b_int8_convrot.safetensors", "diffusion_models/flux-2-klein-base-9b_int8_convrot.safetensors"),
    ("Aero-Ex/ComfyUI-SkinToken", "checkpoints/skintokens_int8_convrot.safetensors", "checkpoints/skintokens_int8_convrot.safetensors"),
    ("Comfy-Org/BiRefNet", "background_removal/birefnet.safetensors", "background_removal/birefnet.safetensors"),
]

# (repo_id, destination relative to models dir, allow_patterns)
SNAPSHOTS = [
    ("facebook/dinov2-large", "facebook/dinov2-large", ["config.json", "preprocessor_config.json", "model.safetensors"]),
    ("MostAadTech/VecShape_int8", "VecShape_int8", ["config.json", "model_index.json", "quantization.json", "dit/*", "vea/*"]),
]

GFX_BY_NAME = [
    (r"RX\s*79(00|10)", "gfx1100"), (r"RX\s*78(00)|RX\s*77(00)", "gfx1101"), (r"RX\s*76(00)|RX\s*75(00)", "gfx1102"),
    (r"RX\s*9(07|06)0", "gfx1201"), (r"R9700|AI\s*PRO\s*R9700", "gfx1201"),
    (r"W7900|W7800", "gfx1100"), (r"W7700", "gfx1102"), (r"W6800|W6900", "gfx1030"),
    (r"RX\s*6950|RX\s*6900|RX\s*6800|RX\s*6750|RX\s*6700|RX\s*6650|RX\s*6600", "gfx1030"),
]

LOG_FILE = None


def log(msg: str) -> None:
    line = f"[setup {time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    if LOG_FILE:
        with open(LOG_FILE, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")


def run(cmd, cwd=None, check=True, timeout=None):
    cmd = [str(c) for c in cmd]
    log("$ " + " ".join(cmd)[:260])
    p = subprocess.run(cmd, cwd=str(cwd) if cwd else None, timeout=timeout)
    if p.returncode != 0 and check:
        raise SystemExit(f"command failed ({p.returncode}): {' '.join(cmd[:3])}")
    return p.returncode


def vpy() -> Path:
    return ROOT / "venv" / PY_EXE


def comfy() -> Path:
    return ROOT / "comfyui"


def models() -> Path:
    return comfy() / "models"


def pip_install(packages, constraints=None, extra_args=()):
    cmd = [str(vpy()), "-m", "pip", "install", *extra_args]
    if constraints:
        cmd += ["-c", str(constraints)]
    cmd += list(packages)
    run(cmd)


def detect_gpu_names() -> list[str]:
    names = []
    try:
        if IS_WIN:
            out = subprocess.run(["powershell", "-NoProfile", "-Command",
                                  "(Get-CimInstance Win32_VideoController).Name"], capture_output=True, text=True, timeout=30).stdout
        else:
            out = subprocess.run(["sh", "-c", "lspci 2>/dev/null | grep -i -E 'vga|display'"], capture_output=True, text=True, timeout=30).stdout
        names = [x.strip() for x in out.splitlines() if x.strip()]
    except Exception:
        pass
    return names


def detect_gfx(explicit=None) -> str | None:
    if explicit:
        return explicit if explicit.startswith("gfx") else "gfx" + explicit
    if os.environ.get("THREEDFLOW_GFX"):
        return os.environ["THREEDFLOW_GFX"]
    for name in detect_gpu_names():
        for pat, gfx in GFX_BY_NAME:
            if re.search(pat, name, re.I):
                return gfx
    return None


def detect_blender(explicit=None) -> str:
    if explicit:
        return explicit
    env = os.environ.get("THREEDFLOW_BLENDER_PATH") or os.environ.get("BLENDER_PATH")
    if env:
        return env
    w = shutil.which("blender")
    if w:
        return w
    candidates = []
    if IS_WIN:
        bases = [os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", ""), os.environ.get("LOCALAPPDATA", "")]
        for base in bases:
            if not base:
                continue
            root = Path(base) / "Blender Foundation"
            if root.is_dir():
                candidates += sorted(root.glob("Blender */blender.exe"), reverse=True)
    else:
        candidates += [Path("/usr/bin/blender"), Path("/usr/local/bin/blender"), Path("/snap/bin/blender")]
        if Path("/opt").is_dir():
            candidates += sorted(Path("/opt").glob("blender*/blender"), reverse=True)
    for c in candidates:
        if Path(c).is_file():
            return str(c)
    return "blender"


def step_venv(a):
    install_root = detect_gfx(a.gfx)
    if not vpy().is_file():
        base = None
        if sys.version_info[:2] == (3, 12):
            base = [sys.executable]
        elif IS_WIN:
            r = subprocess.run(["py", "-3.12", "-c", "import sys;print(sys.executable)"], capture_output=True, text=True, timeout=30)
            if r.returncode == 0 and r.stdout.strip():
                base = [r.stdout.strip()]
        else:
            w = shutil.which("python3.12")
            if w:
                base = [w]
        if base is None:
            base = [sys.executable]
            log(f"WARNING: Python 3.12 not found, using {sys.version.split()[0]} (the proven ROCm wheels are cp312)")
        log(f"creating venv with {base[0]}")
        run(base + ["-m", "venv", str(ROOT / "venv")])
    else:
        log("venv already exists")
    run([str(vpy()), "-m", "pip", "install", "--upgrade", "pip"])
    dev = f"torch[device-{install_root}]=={TORCH_VERSION}" if install_root else f"torch=={TORCH_VERSION}"
    devv = f"torchvision[device-{install_root}]=={TORCHVISION_VERSION}" if install_root else f"torchvision=={TORCHVISION_VERSION}"
    if not install_root:
        log("WARNING: AMD GPU architecture not recognised; installing generic ROCm wheels (pass --gfx gfxXXXX if needed)")
    log(f"installing ROCm PyTorch ({dev}) from {TORCH_INDEX}")
    pip_install([dev, devv], extra_args=["--index-url", TORCH_INDEX, "--extra-index-url", "https://pypi.org/simple"])
    code = ("import torch\nprint('torch', torch.__version__, 'hip', torch.version.hip, 'gpu', torch.cuda.is_available(), "
            "torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'none')")
    rc = run([str(vpy()), "-c", code], check=False)
    if rc != 0:
        log("WARNING: could not import torch in the new venv")


def step_comfyui(a):
    if not (comfy() / "main.py").is_file():
        if not (comfy() / ".git").is_dir():
            log(f"cloning ComfyUI {COMFY_TAG}")
            run(["git", "clone", "--branch", COMFY_TAG, "--depth", "1", COMFY_REPO, str(comfy())])
    else:
        log("ComfyUI already present")
    ver = "unknown"
    try:
        ver = subprocess.run([str(vpy()), "-c", "import torch,torchvision;print(torch.__version__);print(torchvision.__version__)"],
                             capture_output=True, text=True, timeout=120).stdout.split()
        lines = [x.strip() for x in ver if x.strip()]
        constraints = comfy() / ".flow-constraints.txt"
        constraints.write_text("\n".join(f"{n}=={v}" for n, v in zip(("torch", "torchvision"), lines[:2])) + "\n", encoding="utf-8")
    except Exception:
        constraints = None
    extras = ["trimesh", "easydict", "psutil", "tqdm", "safetensors", "huggingface_hub", "hf-xet", "scipy", "numpy<2.3",
              "einops", "timm", "kornia", "scikit-image", "pillow", "transformers"]
    pip_install(["-r", str(comfy() / "requirements.txt")], constraints=constraints)
    pip_install(extras, constraints=constraints)
    log("ComfyUI requirements + pipeline extras installed")


def step_nodes(a):
    cn = comfy() / "custom_nodes"
    cn.mkdir(parents=True, exist_ok=True)
    for folder, url in NODES:
        d = cn / folder
        if folder == "ComfyUI-Direct3D-V3":
            # this fork is a distribution repo: the node itself lives in its ComfyUI-Direct3D-V3/ subfolder
            if not (d / "__init__.py").is_file() or (d / "ComfyUI-Direct3D-V3").is_dir():
                tmp = ROOT / "downloads" / "_git_Direct3D-V3"
                if tmp.exists():
                    shutil.rmtree(tmp)
                log(f"fetching {folder} <- {url} (sparse: ComfyUI-Direct3D-V3/)")
                run(["git", "clone", "--depth", "1", "--filter=blob:none", "--sparse", url, str(tmp)])
                run(["git", "-C", str(tmp), "sparse-checkout", "set", "ComfyUI-Direct3D-V3"])
                if d.exists():
                    shutil.rmtree(d)
                shutil.copytree(tmp / "ComfyUI-Direct3D-V3", d)
                shutil.rmtree(tmp, ignore_errors=True)
            else:
                log(f"node present: {folder}")
            continue
        if d.is_dir():
            log(f"node present: {folder}")
        else:
            log(f"cloning {folder} <- {url}")
            run(["git", "clone", "--depth", "1", url, str(d)])
    torch_vers = subprocess.run([str(vpy()), "-c", "import torch,torchvision;print(torch.__version__);print(torchvision.__version__)"],
                                capture_output=True, text=True, timeout=120).stdout.split()
    constraints = comfy() / ".flow-constraints.txt"
    if len([x for x in torch_vers if x.strip()]) >= 2:
        lines = [x.strip() for x in torch_vers if x.strip()]
        constraints.write_text("\n".join(f"{n}=={v}" for n, v in zip(("torch", "torchvision"), lines[:2])) + "\n", encoding="utf-8")
    for folder, _ in NODES:
        if folder == "ComfyUI-LATO2":
            continue   # installed by its own installer in the lato2 step (AMD/ROCm uses the ComfyUI venv)
        req = cn / folder / "requirements.txt"
        if req.is_file():
            pip_install(["-r", str(req)], constraints=constraints)
    sage = cn / "ComfyUI-VecShape" / "requirements-amd-sage.txt"
    if sage.is_file() and IS_WIN and not a.no_sage:
        rc = run([str(vpy()), "-m", "pip", "install", "-c", str(constraints), "-r", str(sage)], check=False)
        if rc != 0:
            log("WARNING: optional SageAttention-ROCm packages failed to install; VecShape falls back to SDPA (auto)")
    elif sage.is_file():
        log("SageAttention extra skipped (non-Windows or --no-sage); VecShape uses SDPA fallback")


def _link(src: Path, dst: Path):
    if not src.is_file():
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        return True
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)
    return True


def _link_tree(src_dir: Path, dst_dir: Path):
    count = 0
    if not src_dir.is_dir():
        return 0
    for p in src_dir.rglob("*"):
        if p.is_file():
            if _link(p, dst_dir / p.relative_to(src_dir)):
                count += 1
    return count


def reuse_models(sources):
    """Link model files that already exist under one of the given directories."""
    if not sources:
        return
    for root in [Path(s) for s in sources]:
        if not root.is_dir():
            log(f"reuse path not found: {root}")
            continue
        n = 0
        for _, _, dest in SINGLE_FILES:
            n += int(_link(root / dest, models() / dest))
        for _, dest, _ in SNAPSHOTS:
            n += _link_tree(root / dest, models() / dest)
        n += _link_tree(root / "Direct3D-V3", comfy() / "custom_nodes" / "ComfyUI-Direct3D-V3" / "models" / "Direct3D-V3")
        for cand in (root / "repos" / "LATO.2-AMD", root):
            if (cand / "ckpt").is_dir() and (cand / "ckpt" / "tflow.pt").is_file():
                n += _link_tree(cand / "ckpt", models() / "lato2")
                for p in (cand / "dino_hub" / "checkpoints").glob("*.pth") if (cand / "dino_hub" / "checkpoints").is_dir() else []:
                    n += int(_link(p, models() / "lato2" / "dinov2" / "checkpoints" / p.name))
                n += _link_tree(cand / "dino_hub" / "facebookresearch_dinov2_main",
                                models() / "lato2" / "dinov2" / "facebookresearch_dinov2_main")
                break
        if n:
            log(f"reused {n} files from {root}")


def _hf_fetch(a):
    py = str(vpy())
    code = "import sys\nfrom huggingface_hub import hf_hub_download\nhf_hub_download(repo_id=sys.argv[1], filename=sys.argv[2], local_dir=sys.argv[3])\n"
    for repo, fname, dest in SINGLE_FILES:
        dst = models() / dest
        if dst.is_file() and dst.stat().st_size > 0:
            log(f"model present: {dest} ({dst.stat().st_size/1e9:.2f} GB)")
            continue
        log(f"downloading {dest}  ({repo} :: {fname})")
        t0 = time.time()
        run([py, "-c", code, repo, fname, str(dst.parent)])
        if dst.is_file():
            log(f"  done {dst.stat().st_size/1e9:.2f} GB in {time.time()-t0:.0f}s ({dst.stat().st_size/1e6/max(time.time()-t0,1):.1f} MB/s)")
    snap_code = ("import sys\nfrom huggingface_hub import snapshot_download\n"
                 "snapshot_download(sys.argv[1], local_dir=sys.argv[2], allow_patterns=sys.argv[3].split(','))\n")
    for repo, dest, allow in SNAPSHOTS:
        target = models() / dest
        if target.is_dir() and any(target.rglob("*.safetensors")):
            log(f"model present: {dest}")
            continue
        log(f"downloading snapshot {dest}  ({repo})")
        run([py, "-c", snap_code, repo, str(target), ",".join(allow)])


def step_models(a):
    for d in ("diffusion_models", "text_encoders", "vae", "loras", "embeddings", "checkpoints",
              "background_removal", "facebook", "lato2"):
        (models() / d).mkdir(parents=True, exist_ok=True)
    reuse_models(a.reuse_models or [])
    if a.skip_models:
        log("model download skipped (--skip-models)")
        return
    _hf_fetch(a)
    # Direct3D-V3 checkpoints via the node's own AMD downloader (MostAadTech/Direct3D-V3-INT8 + DINOv3 encoder)
    d3 = comfy() / "custom_nodes" / "ComfyUI-Direct3D-V3"
    dd_dir = d3 / "models" / "Direct3D-V3"
    need = [dd_dir / "image_encoder" / "model.safetensors", dd_dir / "shape_transformers_1536" / "model.safetensors"]
    if all(p.is_file() for p in need):
        log("Direct3D-V3 models present")
    else:
        log("downloading Direct3D-V3 INT8 models (1536 stage + DINOv3 encoder, ~4.8 GB)")
        run([str(vpy()), str(d3 / "setup_amd.py"), "--stages", "1536"], cwd=d3)


def step_lato2(a):
    node = comfy() / "custom_nodes" / "ComfyUI-LATO2"
    inst = node / "install_lato2.py"
    if not inst.is_file():
        raise SystemExit("ComfyUI-LATO2 is missing; run the nodes step first")
    lato_models = models() / "lato2"
    have_weights = (lato_models / "tflow.pt").is_file()
    have_dino = any((lato_models / "dinov2").glob("checkpoints/*.pth")) if (lato_models / "dinov2").exists() else False
    # the installer detects ROCm PyTorch in this venv Python and uses the venv itself as the LATO.2 runtime (no CUDA env)
    if a.reuse_models and have_weights and have_dino:
        steps = "repo,env,config"
        log("LATO.2 weights reused from --reuse-models; installing code/config only (image-to-mesh helper models not fetched)")
    else:
        steps = "repo,env,models,config"
        log("installing LATO.2 (code + weights 3.4 GB + DINOv2 1.1 GB + image helper models 1.7 GB)")
    run([str(vpy()), str(inst), "--models-dir", str(lato_models), "--only", steps], cwd=node)


def step_ultratex_modular(a):
    """Optional high-fidelity texture pass (see workflows/CharacterPipeline/api/07b_texture_ultratex_modular.json)."""
    cn = comfy() / "custom_nodes"
    folder, url = MODULAR_NODE
    node = cn / folder
    if node.is_dir():
        log(f"node present: {folder}")
    else:
        log(f"cloning {folder} <- {url} (AMD fork)")
        cn.mkdir(parents=True, exist_ok=True)
        run(["git", "clone", "--depth", "1", url, str(node)])
    torch_vers = subprocess.run([str(vpy()), "-c", "import torch,torchvision;print(torch.__version__);print(torchvision.__version__)"],
                                capture_output=True, text=True, timeout=120).stdout.split()
    lines = [x.strip() for x in torch_vers if x.strip()]
    constraints = comfy() / ".flow-constraints.txt"
    if len(lines) >= 2:
        constraints.write_text("\n".join(f"{n}=={v}" for n, v in zip(("torch", "torchvision"), lines[:2])) + "\n", encoding="utf-8")
    req = node / "requirements.txt"
    if req.is_file():
        pip_install(["-r", str(req)], constraints=constraints)
    # small extra model files, one at a time: UltraTex PEFT adapters, foreground decoder, Real-ESRGAN upscaler
    stage_root = ROOT / "downloads" / "ultratex_modular"
    fetch_code = (
        "import hashlib, shutil, sys\n"
        "from pathlib import Path\n"
        "from huggingface_hub import hf_hub_download\n"
        "repo, fname, dest, sha, stage_root = sys.argv[1], sys.argv[2], Path(sys.argv[3]), sys.argv[4], Path(sys.argv[5])\n"
        "dest.parent.mkdir(parents=True, exist_ok=True)\n"
        "if not dest.is_file():\n"
        "    stage = stage_root / dest.parent.name\n"
        "    stage.mkdir(parents=True, exist_ok=True)\n"
        "    p = hf_hub_download(repo_id=repo, filename=fname, local_dir=str(stage))\n"
        "    shutil.move(p, dest)\n"
        "if sha:\n"
        "    h = hashlib.sha256()\n"
        "    with open(dest, 'rb') as f:\n"
        "        for b in iter(lambda: f.read(8 << 20), b''): h.update(b)\n"
        "    got = h.hexdigest()\n"
        "    if got != sha: raise SystemExit(f'SHA256 mismatch for {dest.name}: {got} != {sha}')\n"
        "print(f'OK {dest.name} ({dest.stat().st_size/1e6:.1f} MB)' + (f' sha256 {sha[:12]}...' if sha else ''))\n")
    for repo, fname, dest, sha in MODULAR_FILES:
        target = models() / dest
        if target.is_file() and target.stat().st_size > 1_000_000:
            log(f"model present: {dest} ({target.stat().st_size/1e9:.2f} GB)")
            continue
        log(f"downloading {dest}  ({repo} :: {fname})")
        run([str(vpy()), "-c", fetch_code, repo, fname, str(target), sha or "", str(stage_root)])
    url_code = "import sys, urllib.request\nfrom pathlib import Path\np = Path(sys.argv[1]); p.parent.mkdir(parents=True, exist_ok=True)\nif not p.is_file(): urllib.request.urlretrieve(sys.argv[2], p)\nprint('OK', p.name, f'{p.stat().st_size/1e6:.1f} MB')\n"
    for name, url, dest in MODULAR_URLS:
        target = models() / dest
        if target.is_file() and target.stat().st_size > 100_000:
            log(f"model present: {dest} ({target.stat().st_size/1e6:.1f} MB)")
        else:
            log(f"downloading {dest}  ({url})")
            run([str(vpy()), "-c", url_code, str(target), url])
    log("UltraTex Modular (optional) installed. Restart ComfyUI and run 07b_texture_ultratex_modular "
        "(env UTX_ATTENTION_BACKEND=auto|sparse|dense|sage selects the attention fallback)")


def step_trellis2(a):
    """Optional CharacterPipeline-Trellis2 models (native ComfyUI 0.49 TRELLIS.2 nodes; no node clone, no pip install)."""
    if a.skip_models:
        log("TRELLIS.2 model download skipped (--skip-models)")
        return
    py = str(vpy())
    code = "import sys\nfrom huggingface_hub import hf_hub_download\nhf_hub_download(repo_id=sys.argv[1], filename=sys.argv[2], local_dir=sys.argv[3])\n"
    for repo, fname, dest in TRELLIS2_FILES:
        dst = models() / dest
        if dst.is_file() and dst.stat().st_size > 0:
            log(f"model present: {dest} ({dst.stat().st_size/1e9:.2f} GB)")
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        log(f"downloading {dest}  ({repo} :: {fname})")
        t0 = time.time()
        run([py, "-c", code, repo, fname, str(dst.parent)])
        if dst.is_file():
            log(f"  done {dst.stat().st_size/1e9:.2f} GB in {time.time()-t0:.0f}s ({dst.stat().st_size/1e6/max(time.time()-t0,1):.1f} MB/s)")
    log("TRELLIS.2 models ready (ComfyUI 0.49 core nodes). Next: python scripts/check.py --no-models -> "
        "python scripts/run_pipeline_trellis2.py --help")


def _unzip(zip_path: Path, dest: Path):
    import zipfile
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(dest)


def step_game(a):
    """Optional GodotGamePipeline tools: Godot 4.8 (standard + mono) and Godot MCP Pro, all under <repo>/tools/."""
    tools = ROOT / "tools"
    gdir = tools / "godot"
    downloads = ROOT / "downloads" / "game"
    downloads.mkdir(parents=True, exist_ok=True)
    # standard (GDScript) build
    std_dir = gdir / f"{GODOT_VERSION}-standard"
    std_exe = std_dir / f"Godot_v{GODOT_RELEASE}_win64_console.exe"
    if std_exe.is_file():
        log(f"Godot {GODOT_VERSION} standard present: {std_exe.relative_to(ROOT)}")
    else:
        z = downloads / f"Godot_v{GODOT_RELEASE}_win64.exe.zip"
        if not (z.is_file() and z.stat().st_size > 1_000_000):
            log(f"downloading Godot {GODOT_VERSION} standard  ({GODOT_STD_URL})")
            run([str(vpy()), "-c", "import sys,urllib.request; urllib.request.urlretrieve(sys.argv[1], sys.argv[2])", GODOT_STD_URL, str(z)])
        _unzip(z, std_dir)
        log(f"extracted Godot {GODOT_VERSION} standard -> {std_dir.relative_to(ROOT)}")
    # mono (C#) build: copy a local folder if given, else download the official mono zip
    mono_dir = gdir / f"{GODOT_VERSION}-mono"
    mono_exe = mono_dir / f"Godot_v{GODOT_RELEASE}_mono_win64_console.exe"
    if mono_exe.is_file():
        log(f"Godot {GODOT_VERSION} mono present: {mono_exe.relative_to(ROOT)}")
    elif getattr(a, "godot_mono_dir", None):
        src = Path(a.godot_mono_dir).resolve()
        if not (src / mono_exe.name).is_file():
            raise SystemExit(f"--godot-mono-dir has no {mono_exe.name}: {src}")
        if mono_dir.exists():
            shutil.rmtree(mono_dir)
        shutil.copytree(src, mono_dir)
        log(f"copied Godot {GODOT_VERSION} mono from {src} -> {mono_dir.relative_to(ROOT)}")
    else:
        z = downloads / f"Godot_v{GODOT_RELEASE}_mono_win64.zip"
        if not (z.is_file() and z.stat().st_size > 1_000_000):
            log(f"downloading Godot {GODOT_VERSION} mono  ({GODOT_MONO_URL})")
            run([str(vpy()), "-c", "import sys,urllib.request; urllib.request.urlretrieve(sys.argv[1], sys.argv[2])", GODOT_MONO_URL, str(z)])
        tmp = downloads / "_godot_mono_extract"
        if tmp.exists():
            shutil.rmtree(tmp)
        _unzip(z, tmp)
        inner = [p for p in tmp.iterdir() if p.is_dir()]
        src = inner[0] if len(inner) == 1 else tmp
        if mono_dir.exists():
            shutil.rmtree(mono_dir)
        shutil.move(str(src), str(mono_dir))
        log(f"extracted Godot {GODOT_VERSION} mono -> {mono_dir.relative_to(ROOT)}")
    # Godot MCP Pro (paid package supplied by the user)
    mcp_dir = tools / "godot-mcp-pro"
    mcp_ok = (mcp_dir / "server" / "build" / "setup.js").is_file()
    if mcp_ok:
        log(f"Godot MCP Pro present: {mcp_dir.relative_to(ROOT)}")
    elif getattr(a, "godot_mcp_pro", None):
        src = Path(a.godot_mcp_pro).resolve()
        if not (src / "server" / "build" / "setup.js").is_file():
            raise SystemExit(f"--godot-mcp-pro does not look like the Godot MCP Pro package: {src}")
        if mcp_dir.exists():
            shutil.rmtree(mcp_dir)
        shutil.copytree(src, mcp_dir)
        mcp_ok = True
        log(f"copied Godot MCP Pro from {src} -> {mcp_dir.relative_to(ROOT)}")
    else:
        log("Godot MCP Pro not found: copy/purchase the package and pass --godot-mcp-pro PATH (or extract it to tools/godot-mcp-pro)")
    # convenience copy of the schema template + prompts is already in workflows/GodotGamePipeline/
    log("GodotGamePipeline tools ready. Next: copy a preset from workflows/GodotGamePipeline/templates/presets/ to your project "
        "as game_template.json, then: python scripts/game_godot_project.py --project <dir> scaffold, then install-mcp "
        "(or set it up through your AI client's MCP config) and reload/restart the client so the godot-mcp-pro tools appear.")


MR_MAK_URL = "https://github.com/witnesstodark/mr-mak-workspace.git"


def step_mr_mak(a):
    """Optional Mr. Mak Workspace harness (https://github.com/witnesstodark/mr-mak-workspace) with our Godot skill installed."""
    dst = (ROOT / "tools" / "mr-mak-workspace").resolve()
    src_local = getattr(a, "mr_mak_dir", None)
    if dst.is_dir() and (dst / "AGENTS.md").is_file():
        log(f"Mr. Mak Workspace present: {dst.relative_to(ROOT)}")
    elif src_local:
        src = Path(src_local).resolve()
        if not (src / "AGENTS.md").is_file():
            raise SystemExit(f"--mr-mak-dir does not look like the Mr. Mak Workspace repository: {src}")
        if dst.exists():
            shutil.rmtree(dst)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns(".git", "node_modules", "target", "dist"))
        log(f"copied Mr. Mak Workspace from {src} -> {dst.relative_to(ROOT)}")
    else:
        dst.parent.mkdir(parents=True, exist_ok=True)
        log(f"cloning Mr. Mak Workspace <- {MR_MAK_URL}")
        run(["git", "clone", "--depth", "1", MR_MAK_URL, str(dst)])
    skill_src = ROOT / "workflows" / "GodotGamePipeline" / "mr_mak_skill"
    proc_src = skill_src / "godot-game-pipeline-process.md"
    skill_txt = (skill_src / "godot-game-pipeline" / "SKILL.md").read_text(encoding="utf-8")
    for folder in (".agents/skills", ".claude/skills"):
        d = dst / folder / "godot-game-pipeline"
        d.mkdir(parents=True, exist_ok=True)
        (d / "SKILL.md").write_text(skill_txt, encoding="utf-8")
    if proc_src.is_file():
        (dst / "processes").mkdir(exist_ok=True)
        shutil.copy2(proc_src, dst / "processes" / "godot-game-pipeline.md")
    log("GodotGamePipeline skill installed into Mr. Mak Workspace (.agents/skills + .claude/skills + processes/). "
        "Launch Mr. Mak from its folder (installer or Setup.ps1 -Mode Desktop / Start Mr. Mak.cmd); open your game "
        "project, pick your CLI agent, keep Godot MCP Pro configured via scripts/game_godot_project.py install-mcp (or the "
        "global user config), reload/restart the client if needed, and ask it to use the godot-game-pipeline skill.")


def step_config(a):
    local = ROOT / "config.local.json"
    data = json.loads(local.read_text(encoding="utf-8")) if local.is_file() else {}
    b = detect_blender(a.blender_path) if a.blender_path or not data.get("blender_path") else data["blender_path"]
    if b and b != "blender" and not data.get("blender_path"):
        data["blender_path"] = b
    elif b == "blender":
        data.setdefault("blender_path", "blender")
    data.setdefault("comfyui_dir", "comfyui")
    data.setdefault("venv_dir", "venv")
    data.setdefault("models_dir", "comfyui/models")
    data.setdefault("port", 8188)
    local.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    log(f"wrote {local}  (blender_path = {data.get('blender_path')})")
    if not Path(data.get("blender_path") or "").is_file() and data.get("blender_path") != "blender":
        log("WARNING: Blender executable not found at blender_path; install Blender 5.2 LTS or edit config.local.json")


STEPS = {"venv": step_venv, "comfyui": step_comfyui, "nodes": step_nodes, "models": step_models, "lato2": step_lato2,
         "ultratex_modular": step_ultratex_modular, "trellis2": step_trellis2, "game": step_game, "mr_mak": step_mr_mak,
         "config": step_config}
DEFAULT_ORDER = ["venv", "comfyui", "nodes", "models", "lato2", "config"]


def main():
    global LOG_FILE
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", default=None,
                    help="comma separated steps: " + ",".join(DEFAULT_ORDER) + ",ultratex_modular (optional high-fidelity texture pack),"
                         "trellis2 (optional CharacterPipeline-Trellis2 models, ~8.5 GB),"
                         "game (optional GodotGamePipeline tools: Godot 4.8 standard+mono + Godot MCP Pro),"
                         "mr_mak (optional Mr. Mak Workspace harness + our godot-game-pipeline skill)")
    ap.add_argument("--godot-mono-dir", default=None, help="local Godot 4.8 mono folder to copy into tools/godot/4.8-mono (otherwise downloaded)")
    ap.add_argument("--godot-mcp-pro", default=None, help="folder of your Godot MCP Pro package to copy into tools/godot-mcp-pro")
    ap.add_argument("--mr-mak-dir", default=None, help="local Mr. Mak Workspace folder to copy into tools/mr-mak-workspace (otherwise git clone)")
    ap.add_argument("--reuse-models", action="append", default=[], metavar="DIR",
                    help="directory with already-downloaded models to hardlink from (repeatable)")
    ap.add_argument("--gfx", default=None, help="ROCm GPU architecture for the torch extra (e.g. gfx1101)")
    ap.add_argument("--torch-index-url", default=TORCH_INDEX)
    ap.add_argument("--no-sage", action="store_true", help="skip optional SageAttention-ROCm/triton packages")
    ap.add_argument("--skip-models", action="store_true", help="do not download models (reuse links only)")
    ap.add_argument("--blender-path", default=None, help="Blender executable or folder to record in config.local.json")
    a = ap.parse_args()
    if a.torch_index_url != TORCH_INDEX:
        globals()["TORCH_INDEX"] = a.torch_index_url
    (ROOT / "logs").mkdir(exist_ok=True)
    LOG_FILE = ROOT / "logs" / "setup.log"
    steps = [s.strip() for s in (a.only.split(",") if a.only else DEFAULT_ORDER) if s.strip()]
    unknown = [s for s in steps if s not in STEPS]
    if unknown:
        raise SystemExit(f"unknown steps: {unknown}; valid: {list(STEPS)}")
    log(f"3DFlow-AMD setup  (steps: {', '.join(steps)})")
    names = detect_gpu_names()
    log("GPUs: " + ("; ".join(names) if names else "not detected") + f" -> ROCm extra: {detect_gfx(a.gfx) or 'auto'}")
    for s in steps:
        log(f"=== step: {s}")
        STEPS[s](a)
    log("setup finished. Next: python scripts/check.py  ->  python scripts/run_pipeline.py")


if __name__ == "__main__":
    main()
