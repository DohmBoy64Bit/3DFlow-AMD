# One-command runner wrapper (Windows PowerShell).
#   pwsh -NoProfile -File scripts\run_pipeline.ps1 [--only texture,bake,rig] [--from cleanup] [--to rig] ...
# Uses the repository venv Python (created by: python setup.py). All arguments are passed through.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root 'venv\Scripts\python.exe'
if (-not (Test-Path $py)) { Write-Error "venv Python not found ($py). Run first: python setup.py"; exit 2 }
& $py -I (Join-Path $PSScriptRoot 'run_pipeline.py') @args
exit $LASTEXITCODE
