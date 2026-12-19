"""Shared configuration and path helpers for the 3DFlow-AMD scripts.

Every path is either relative to the repository root or comes from config.local.json / environment
variables - nothing in this repository is tied to one machine's directory layout.
"""
from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STAGE_DIRS = ["01_concept", "02_turnaround", "03_image_to_3d", "04_cleanup", "05_retopo",
              "06_uv", "07_texture", "08_bake", "09_rig", "10_animation"]


def _deep_merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config(path: str | os.PathLike | None = None) -> dict:
    """config.example.json <- config.local.json (or --config path) <- THREEDFLOW_* environment variables."""
    example = ROOT / "config.example.json"
    cfg = json.loads(example.read_text(encoding="utf-8")) if example.is_file() else {}
    local = Path(path) if path else ROOT / "config.local.json"
    if local.is_file():
        cfg = _deep_merge(cfg, json.loads(local.read_text(encoding="utf-8")))
    env = os.environ
    for key, var in (("comfyui_dir", "THREEDFLOW_COMFYUI_DIR"), ("venv_dir", "THREEDFLOW_VENV_DIR"),
                     ("models_dir", "THREEDFLOW_MODELS_DIR"), ("blender_path", "THREEDFLOW_BLENDER_PATH")):
        if env.get(var):
            cfg[key] = env[var]
    if env.get("THREEDFLOW_PORT"):
        cfg["port"] = int(env["THREEDFLOW_PORT"])
    for key in ("comfyui_dir", "venv_dir", "models_dir"):
        p = Path(cfg.get(key) or ".")
        cfg[key] = str(p if p.is_absolute() else (ROOT / p).resolve())
    return cfg


def venv_python(cfg: dict) -> Path:
    base = Path(cfg["venv_dir"])
    return base / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def repo_python() -> str:
    """The interpreter running this script."""
    return sys.executable


def blender_exe(cfg: dict) -> str:
    """Blender executable: config value, or 'blender' on PATH."""
    b = (cfg.get("blender_path") or "blender").strip()
    if os.path.isabs(b) or os.sep in b or "/" in b:
        return b
    return shutil.which(b) or b


def run(cmd, cwd=None, check=True, capture=False, env=None, log_path=None):
    """Run a command; optionally capture output or append combined output to a log file."""
    cmd = [str(c) for c in cmd]
    print("$", " ".join(cmd)[:400], flush=True)
    e = os.environ.copy()
    if env:
        e.update(env)
    if capture:
        p = subprocess.run(cmd, cwd=str(cwd) if cwd else None, env=e, text=True,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
        out = p.stdout or ""
        if log_path:
            Path(log_path).parent.mkdir(parents=True, exist_ok=True)
            Path(log_path).write_text(out, encoding="utf-8")
        if p.returncode != 0 and check:
            print(out[-4000:])
            raise SystemExit(f"command failed ({p.returncode}): {cmd[0]}")
        return p.returncode, out
    if log_path:
        Path(log_path).parent.mkdir(parents=True, exist_ok=True)
        with open(log_path, "a", encoding="utf-8", errors="replace") as fh:
            p = subprocess.run(cmd, cwd=str(cwd) if cwd else None, env=e, stdout=fh, stderr=subprocess.STDOUT)
    else:
        p = subprocess.run(cmd, cwd=str(cwd) if cwd else None, env=e)
    if p.returncode != 0 and check:
        raise SystemExit(f"command failed ({p.returncode}): {cmd[0]} {cmd[1] if len(cmd) > 1 else ''}")
    return p.returncode, None


def comfy_input(cfg: dict) -> Path:
    return Path(cfg["comfyui_dir"]) / "input"


def comfy_output(cfg: dict) -> Path:
    return Path(cfg["comfyui_dir"]) / "output"


def stage_dir(name: str) -> Path:
    """Repository stage folder by short name (e.g. '05_retopo') or alias ('retopo')."""
    for d in STAGE_DIRS:
        if name == d or d.split("_", 1)[1] == name:
            return ROOT / d
    raise KeyError(name)


def server_up(port: int) -> bool:
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/system_stats", timeout=2) as r:
            return r.status == 200
    except Exception:
        return False
