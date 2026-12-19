#!/usr/bin/env sh
# One-command runner wrapper (Linux / macOS).
#   sh scripts/run_pipeline.sh [--only texture,bake,rig] [--from cleanup] [--to rig] ...
# Uses the repository venv Python (created by: python3 setup.py). All arguments are passed through.
set -eu
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="$ROOT/venv/bin/python"
[ -x "$PY" ] || { echo "venv Python not found ($PY). Run first: python3 setup.py" >&2; exit 2; }
exec "$PY" -I "$ROOT/scripts/run_pipeline.py" "$@"
