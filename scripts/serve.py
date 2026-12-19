"""Start / stop / check the local ComfyUI server (repo-local clone, venv Python, ROCm environment).

Usage: python scripts/serve.py start|stop|restart|status [--port 8188] [--wait 300]

Launches the same command the project was proven with from the ComfyUI folder:
    <venv python> -u main.py --listen 127.0.0.1 --port <port> --cache-none
Environment: PYTHONUNBUFFERED=1, TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL=1.
Never sets PYTORCH_HIP_ALLOC_CONF / PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True: that balloons host RAM
and hangs on ROCm/Windows PyTorch.
"""
from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from flowlib import ROOT, load_config, server_up, venv_python  # noqa: E402

LOGS = ROOT / "logs"
PID_FILE = LOGS / "comfy_server.pid"


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except Exception:
        if os.name == "nt":
            out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True, text=True).stdout
            return str(pid) in out
        return False


def stop() -> int:
    if not PID_FILE.is_file():
        print("no pid file")
        return 0
    try:
        pid = int(PID_FILE.read_text().strip())
    except Exception:
        PID_FILE.unlink(missing_ok=True)
        return 0
    if _pid_alive(pid):
        try:
            os.kill(pid, signal.SIGTERM)
        except Exception:
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
        for _ in range(20):
            if not _pid_alive(pid):
                break
            time.sleep(0.5)
    PID_FILE.unlink(missing_ok=True)
    print(f"stopped pid {pid}")
    return 0


def start(port: int, wait: int) -> int:
    cfg = load_config()
    py = venv_python(cfg)
    comfy = Path(cfg["comfyui_dir"])
    if not py.is_file():
        print(f"venv python not found: {py} - run: python setup.py")
        return 2
    if not (comfy / "main.py").is_file():
        print(f"ComfyUI not found in {comfy} - run: python setup.py")
        return 2
    if server_up(port):
        print(f"ComfyUI already up on port {port}")
        return 0
    LOGS.mkdir(exist_ok=True)
    out_log, err_log = LOGS / "comfy_server.log", LOGS / "comfy_server.err.log"
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    env["TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL"] = "1"
    for k in ("PYTORCH_HIP_ALLOC_CONF", "PYTORCH_CUDA_ALLOC_CONF"):
        if "expandable_segments:True" in env.get(k, ""):
            print(f"WARNING: dropping {k}=expandable_segments:True (unsupported on ROCm/Windows here)")
            env.pop(k, None)
    cmd = [str(py), "-u", "main.py", "--listen", "127.0.0.1", "--port", str(port), "--cache-none"]
    flags = 0
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    with open(out_log, "wb") as fo, open(err_log, "wb") as fe:
        p = subprocess.Popen(cmd, cwd=str(comfy), env=env, stdin=subprocess.DEVNULL, stdout=fo, stderr=fe,
                             creationflags=flags, close_fds=True)
    PID_FILE.write_text(str(p.pid))
    deadline = time.time() + wait
    while time.time() < deadline:
        if p.poll() is not None:
            print(f"server exited rc={p.returncode}; tail of {err_log}:")
            print("\n".join(err_log.read_text(errors="replace").splitlines()[-20:]))
            return 1
        if server_up(port):
            print(f"ComfyUI up on port {port} (pid {p.pid})")
            return 0
        time.sleep(2)
    print(f"timeout waiting for server; see {out_log} / {err_log}")
    return 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["start", "stop", "restart", "status"])
    ap.add_argument("--port", type=int, default=None)
    ap.add_argument("--wait", type=int, default=None)
    a = ap.parse_args()
    cfg = load_config()
    port = a.port or int(cfg.get("port", 8188))
    wait = a.wait or int(cfg.get("server_start_timeout_s", 300))
    if a.action == "start":
        return start(port, wait)
    if a.action == "stop":
        return stop()
    if a.action == "restart":
        stop()
        time.sleep(2)
        return start(port, wait)
    print("up" if server_up(port) else "down")
    return 0


if __name__ == "__main__":
    sys.exit(main())
