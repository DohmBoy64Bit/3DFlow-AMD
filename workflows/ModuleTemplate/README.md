# ModuleTemplate — skeleton for a new pipeline

Copy this folder to `workflows/<YourPipeline>/` and edit:

1. `manifest.json` — pipeline name, description, workflows (id, title, api, ui, layout, inputs, outputs).
2. `api/example_text_to_image.json` — replace with your own API-format ComfyUI graph(s). No absolute paths; inputs
   are ComfyUI-relative filenames in `comfyui/input/`.
3. `layout/example_text_to_image.json` — coloured groups (title, colour, member API node ids), the `rows` arrangement
   and optional display `titles`.
4. Run with the server up: `python scripts/layout_ui.py --pipeline <YourPipeline>` — writes `ui/`, a preview render and
   registers the workflows in ComfyUI's sidebar (`comfyui/user/default/workflows/<YourPipeline>/`).
5. Validate: `python scripts/check.py --live`.

The example workflow is a real, working Qwen Image 2.1 text-to-image graph (the same node stack as
`CharacterPipeline/01_concept`): output goes to `comfyui/output/module_example/prop_*.png`.

See `docs/MODULES.md` for the full guide (runner steps, model manifest additions, rules of thumb).
