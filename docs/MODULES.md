# Modules — adding new pipelines next to CharacterPipeline

The repository is organised so that each pipeline (workflow collection) lives in its own folder under `workflows/`, next to
`workflows/CharacterPipeline/`. Everything that is shared — the setup, the ComfyUI install, the models, the helpers under
`scripts/` — is at the repository root. A new pipeline is just another folder in `workflows/`.

```
workflows/
  CharacterPipeline/          <- the proven character pipeline (do not edit for a new idea; copy instead)
    manifest.json             <- stages, inputs/outputs, runner step mapping
    api/       <name>.json    <- API-format graphs (submitted with scripts/comfy_run.py or run_pipeline.py)
    ui/        <name>.json    <- UI-format graphs produced by scripts/layout_ui.py (opened in ComfyUI)
    layout/    <name>.json    <- layout spec: groups (title, colour, member API node ids), rows, titles
  ModuleTemplate/             <- ready-to-copy skeleton + one working example workflow
  <YourPipeline>/
    manifest.json
    api/ …

  <CharacterPipeline-Trellis2>/  <- second complete module: shared stages mirrored + 03a-03d TRELLIS.2 graphs,
                                  own runner scripts/run_pipeline_trellis2.py, builder build_trellis2_workflows.py /
                                  build_trellis2_layouts.py (a worked example of adding a pipeline option to the repo)
  <GodotGamePipeline>/          <- third complete module: game-asset ComfyUI graphs (concept/hero T-pose/low-poly
                                  TRELLIS.2 + core or modular UltraTex), fillable game templates + presets, ten
                                  LLM-agnostic prompts, Mr. Mak skill, scripts/game_*.py + run_game_pipeline.py
  <ImageEditQwen>/              <- lightweight companion module: free-form Qwen-Image-Edit-2511 Lightning graph
                                  (graph/qwen_image_edit2511.json) driven by scripts/qwen_image_edit.py, optional
                                  BiRefNet transparent cutout; graph/ instead of api/ because prompt/matte nodes are
                                  filled per run (worked logo example: examples/logo_edit/)
  <ImageGenQwen>/               <- companion generation module: Qwen Image 2.1 text-to-image / reference-conditioned
                                  graph (graph/qwen_image21_ref.json) + scripts/qwen_image_generate.py, optional
                                  BiRefNet RGBA cutout and matte clean-up (worked example: examples/logo_gen/)

scripts/
  layout_ui.py                <- discovers every workflows/*/layout/*.json (--list, --all, --pipeline, --workflow)
  api_to_ui.py                <- API -> UI conversion against live /object_info
  comfy_run.py                <- run any API workflow
  check.py                    <- validates every workflows/*/api + ui + layout (static) and against the server (--live)
  run_pipeline.py             <- runner for CharacterPipeline (pattern to copy for a new pipeline, or extend)
```

## Creating a new pipeline (e.g. `PropPipeline` or `ImageGen`)

1. **Copy the template**
   ```powershell
   Copy-Item -Recurse workflows\ModuleTemplate workflows\PropPipeline
   ```
2. **Edit `workflows/PropPipeline/manifest.json`**: set `name`, `description`, list every workflow with `id`, `title`,
   `api`, `ui`, `layout`, inputs, outputs and (optionally) `script` for Blender/Python steps.
3. **Create the API graph(s)** in `workflows/PropPipeline/api/<name>.json`. Two options:
   - Build the graph in ComfyUI's editor, export it with **Workflow → Export (API)** and save under `api/`, or
   - Add a small generator (see `scripts/build_workflows.py` — plain Python dicts `{node_id: {"class_type": ..., "inputs": {...}}}`).
   Rules for API graphs in this repository:
   - **No absolute paths** (the repo check enforces it). Input files live in `comfyui/input/` and are referenced by a
     ComfyUI-relative name; the runner (or a human) copies them there. Output prefixes are ComfyUI-output-relative.
   - Nodes that take Blender keep the portable `"blender_path": "blender"` default; the runner substitutes the path
     from `config.local.json` (`scripts/comfy_run.py --blender-path …` does the same for one-off runs).
   - Use only node classes that `scripts/check.py --live` sees loaded by the server (core + the 8 custom nodes).
4. **Write the layout spec** `workflows/PropPipeline/layout/<name>.json`:
   ```json
   {
     "workflow": "prop_concept",
     "rows": [["g1"], ["g2", "g3"]],
     "groups": {
       "g1": {"title": "1 · CONCEPT — Qwen Image 2.1", "color": "#31679e", "nodes": ["1", "2", "3", "4", "5", "6", "7", "8", "9"]},
       "g2": {"title": "2 · TRELLIS / LATO.2 image-to-mesh", "color": "#1c8a8a", "nodes": ["10", "11", "12"]},
       "g3": {"title": "3 · SAVE", "color": "#a04a2f", "nodes": ["13"]}
     },
     "titles": {"1": "Qwen 2.1 UNet · int8_convrot", "9": "SAVE · prop_concept/prop"}
   }
   ```
   - Every API node must appear in exactly one group; groups are listed in `rows` top-to-bottom, left-to-right.
   - Inside a group the layout tool finds the flow lanes automatically (connected components of the group's links,
     left-to-right by longest path, parallel lanes stacked vertically), measures real node sizes in the live ComfyUI
     frontend and verifies no overlaps / nothing outside its group / titles fit.
   - Keep group titles short enough to fit their group's width (the tool reports `titleOverflow`).
5. **Generate the UI workflow**
   ```powershell
   python scripts\serve.py start
   python scripts\layout_ui.py --pipeline PropPipeline
   ```
   This writes `workflows/PropPipeline/ui/<name>.json`, a screenshot `previews/ui/<name>.png`, and copies the UI file
   to `comfyui/user/default/workflows/PropPipeline/<name>.json` so it appears in ComfyUI's workflow sidebar.
   It requires the `playwright` Python package on the Python that runs `layout_ui.py` (any Python with the `msedge`
   browser or bundled Chromium); the workflows themselves only need ComfyUI. If you cannot install Playwright, write the
   UI JSON by hand or convert with `scripts/api_to_ui.py` and rearrange positions in the ComfyUI editor, then export
   the workflow from the editor into `ui/`.
6. **Share models/models additions**: if the pipeline needs extra models, add lines to the `SINGLE_FILES` or
   `SNAPSHOTS` manifests in `setup.py` (one line per repository file or snapshot) so `python setup.py --only models`
   installs them sequentially into `comfyui/models/`.
7. **Add a runner step (optional)**: copy `scripts/run_pipeline.py` to `scripts/run_<pipeline>.py` (or add a branch),
   stage inputs into `comfyui/input/`, call `comfy_run.run_workflow(...)`, copy results to stage folders of your module
   (for CharacterPipeline those are `01_concept` … `10_animation`; a new pipeline may use its own output folder such as
   `props/`), and write a small log JSON.
8. **Validate**
   ```powershell
   python scripts\check.py --live
   ```
   It checks all `workflows/*` folders: JSON validity, API links, no absolute paths, UI overlaps/group containment,
   presence of `ui/` and `layout/` for every API workflow, live node classes/input names, and the model manifest.

## Rules of thumb

- One workflow per stage, plus end-to-end graph(s) when it helps. Keep stage graphs small, named `NN_stage` or
  descriptive (`prop_concept`).
- Put reusable Python in `scripts/` with a docstring header (`Usage:` line) and CLI arguments — no machine-specific
  paths, resolve everything from the repo root (`scripts/flowlib.py` has `ROOT`, `load_config()`, `run()` helpers).
- Blender scripts run as `blender --background --factory-startup --python scripts\<script>.py -- <args>`.
- Anything a fresh clone must not need at runtime is git-ignored; small proof artefacts (previews, JSON stats, logs)
  belong in `examples/<run>/`.
- AMD notes: avoid `expandable_segments`; one heavy GPU job at a time; launch the server through `scripts/serve.py`;
  prefer SDPA fallbacks when a CUDA-only kernel is replaced — record deviations in the pipeline's proof document.
