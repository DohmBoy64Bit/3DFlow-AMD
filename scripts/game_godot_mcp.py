"""Minimal MCP stdio client for Godot MCP Pro (helper for scripts and proofs; AI clients use the MCP tools directly).

Usage:
  python scripts/game_godot_mcp.py --project <project_dir> list-tools [--filter godot]
  python scripts/game_godot_mcp.py --project <project_dir> describe <tool_name>
  python scripts/game_godot_mcp.py --project <project_dir> call <tool_name> [--args-json '{"k": "v"}']

The helper starts the Godot MCP Pro server (tools/godot-mcp-pro/server/build/index.js) over stdio with
GODOT_MCP_PROJECT set to the Godot project folder and performs the MCP initialize/list/call handshake. The Godot editor
must be open on the project with the godot_mcp plugin enabled for tools that touch the editor.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def find_server() -> Path:
    tools = Path(os.environ.get("GAMEFLOW_TOOLS_DIR") or (ROOT / "tools")).resolve()
    p = tools / "godot-mcp-pro" / "server" / "build" / "index.js"
    if not p.is_file():
        raise SystemExit(f"Godot MCP Pro server not found at {p}; run: python setup.py --only game")
    return p


def find_node() -> str:
    tools = Path(os.environ.get("GAMEFLOW_TOOLS_DIR") or (ROOT / "tools")).resolve()
    bundled = tools / "godot-mcp-pro" / "runtime" / "win-x64" / "node.exe"
    import shutil
    return shutil.which("node") or (str(bundled) if bundled.is_file() else "node")


class GodotMCP:
    def __init__(self, project: Path, timeout: float = 120.0):
        self.project = project
        self.timeout = timeout
        env = os.environ.copy()
        env["GODOT_MCP_PROJECT"] = str(project)
        env.setdefault("GODOT_MCP_CONNECT_WAIT_MS", "15000")
        self.proc = subprocess.Popen([find_node(), str(find_server())], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", env=env, bufsize=1)
        self._id = 0
        self._init()

    def _send(self, obj: dict):
        self.proc.stdin.write(json.dumps(obj) + "\n"); self.proc.stdin.flush()

    def _read_response(self, req_id: int, timeout: float | None = None) -> dict:
        timeout = timeout or self.timeout
        deadline = time.time() + timeout
        while time.time() < deadline:
            line = self.proc.stdout.readline()
            if not line:
                if self.proc.poll() is not None:
                    err = self.proc.stderr.read() if self.proc.stderr else ""
                    raise RuntimeError(f"MCP server exited ({self.proc.returncode}): {err[-2000:]}")
                time.sleep(0.05); continue
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                msg = json.loads(line)
            except Exception:
                continue
            if msg.get("id") == req_id:
                if "error" in msg:
                    raise RuntimeError(f"MCP error {req_id}: {msg['error']}")
                return msg.get("result", {})
        raise TimeoutError(f"no MCP response for request {req_id} within {timeout}s")

    def request(self, method: str, params: dict | None = None, timeout: float | None = None) -> dict:
        self._id += 1
        rid = self._id
        self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}})
        return self._read_response(rid, timeout)

    def notify(self, method: str, params: dict | None = None):
        self._send({"jsonrpc": "2.0", "method": method, "params": params or {}})

    def _init(self):
        r = self.request("initialize", {"protocolVersion": "2024-11-05", "capabilities": {},
                                        "clientInfo": {"name": "GodotGamePipeline-helper", "version": "1.0"}})
        self.notify("notifications/initialized", {})
        self.server_info = r.get("serverInfo", {})

    def list_tools(self) -> list[dict]:
        tools = []
        cursor = None
        while True:
            params = {"cursor": cursor} if cursor else {}
            r = self.request("tools/list", params)
            tools += r.get("tools", [])
            cursor = r.get("nextCursor")
            if not cursor:
                break
        return tools

    def call(self, name: str, arguments: dict | None = None, timeout: float | None = None) -> dict:
        return self.request("tools/call", {"name": name, "arguments": arguments or {}}, timeout=timeout)

    def close(self):
        try:
            self.proc.stdin.close()
        except Exception:
            pass
        try:
            self.proc.wait(timeout=5)
        except Exception:
            self.proc.kill()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", default=".")
    ap.add_argument("--timeout", type=float, default=120.0)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("list-tools"); p.add_argument("--filter", default="")
    p = sub.add_parser("describe"); p.add_argument("tool")
    p = sub.add_parser("call"); p.add_argument("tool"); p.add_argument("--args-json", default="{}"); p.add_argument("--timeout", type=float, default=None)
    a = ap.parse_args()
    m = GodotMCP(Path(a.project).resolve(), timeout=(a.timeout or 120.0))
    try:
        if a.cmd == "list-tools":
            tools = m.list_tools()
            flt = a.filter.lower()
            for t in tools:
                if flt and flt not in t.get("name", "").lower() and flt not in t.get("description", "").lower():
                    continue
                print(f"{t['name']}: {t.get('description', '').splitlines()[0][:140]}")
            print(f"# {len(tools)} tools on server {m.server_info}", file=sys.stderr)
        elif a.cmd == "describe":
            for t in m.list_tools():
                if t["name"] == a.tool:
                    print(json.dumps(t, indent=1)); break
            else:
                raise SystemExit(f"tool not found: {a.tool}")
        elif a.cmd == "call":
            r = m.call(a.tool, json.loads(a.args_json), timeout=a.timeout)
            print(json.dumps(r, indent=1, ensure_ascii=False))
    finally:
        m.close()


if __name__ == "__main__":
    main()
