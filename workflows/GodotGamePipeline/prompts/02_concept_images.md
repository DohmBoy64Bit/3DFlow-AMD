# 02 · Concept images

Read `game-design.md` and `game_template.json`. Make one concept image per asset with Qwen Image 2.1 in ComfyUI using
the workflow `01_concept_qwen_image21.json` (module `workflows/GodotGamePipeline/`).

1. First write the full prompt for every asset into `concepts/prompts.md` and show the list. Each prompt is the template's
   `style.style_prefix` + the asset's `image_prompt` + `style.framing_text`; the negative prompt is
   `style.negative_prompt`. You can print one with
   `python scripts/game_template.py prompt game_template.json <asset_id>`. If you are filling a blank template, do not
   invent a new style that contradicts `style-reference.png`.
2. Then generate the concepts, one job at a time: 1024 × 1024, square, three-quarter front view, one isolated object,
   plain light background, no ground shadow, no text. The workflow API defaults are steps 25, cfg 1.0, euler/simple.
   Either run the workflow through the module runner (preferred, it patches the prompt/seed/prefix for you):
   ```powershell
   python scripts/run_game_pipeline.py --project . --only concepts
   ```
   or copy the image out of `comfyui/output/game/concepts/` after submitting the API JSON with `scripts/comfy_run.py`.
3. Make 2–3 takes per asset (`generation.takes_per_asset`, seeds derived from `generation.seed_base`). Look at every take
   yourself and reject those with cut-off parts, cast shadows, extra objects, very thin parts or a confusing back side.
   Image-to-3D builds exactly what the picture shows, so the shape must be clear and deep, not a flat front view.
4. Save the best take per asset as `concepts/NN_name.png` (asset id, e.g. `concepts/01_dewblob.png`), and list rejected
   takes with the reason in `concepts/review.md`. Keep the prompt that produced each accepted image next to it.

Deliver `concepts/prompts.md`, the accepted PNGs, `concepts/review.md`, and a short report of timings and rejects.
