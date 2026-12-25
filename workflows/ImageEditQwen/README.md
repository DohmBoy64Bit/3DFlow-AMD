# ImageEditQwen — quick image editing with Qwen-Image-Edit-2511 (+ optional transparent cutout)

A small companion module for editing an existing image with the local ComfyUI 0.49 stack (same node/model
stack as CharacterPipeline stage 2b and GodotGamePipeline `02_hero_tpose_qwen_edit2511`):

- `qwen_image_edit_2511_int8_convrot.safetensors` + `Qwen-Image-Edit-2511-Lightning-4steps-V1.0-bf16.safetensors`
- `qwen_2.5_vl_7b_fp8_scaled.safetensors` text encoder + `qwen_image_vae.safetensors`
- 4 steps, cfg 1.0, euler/simple, `FluxKontextImageScale`, `TextEncodeQwenImageEditPlus`,
  `FluxKontextMultiReferenceLatentMethod`
- optional transparent PNG: core `LoadBackgroundRemovalModel` (`birefnet.safetensors`) → `RemoveBackground` (mask) →
  `InvertMask` (Comfy mask convention is 1 = selected; `JoinImageWithAlpha` writes `alpha = 1 - mask`) →
  `JoinImageWithAlpha` → `SaveImage` RGBA

## Files

- `graph/qwen_image_edit2511.json` — API graph template with `__INPUT_IMAGE__`, `<EDIT INSTRUCTION>`, seed/progress
  placeholders and the raw `SaveImage`. (`graph/` instead of `api/` because the CLI fills the prompt per run and
  appends the optional matte nodes, so there is no fixed UI/layout graph for this one.)
- `scripts/qwen_image_edit.py` — uploads the source with `/upload/image`, queues the graph on 127.0.0.1:8188, polls
  `/history`, downloads the raw PNG through `/view`, optionally adds the BiRefNet matte nodes, resizes the final output
  back to the input size (Lanczos) and writes a `.json` metadata sidecar.
- `examples/logo_edit/` — worked example (Cinder Rabbit logo): prompt, raw edit, transparent result, previews over
  checkerboard/white/dark backgrounds and the exact API workflow JSON submitted.

## Usage

```powershell
# ComfyUI 0.49 must be running on port 8188 (python main.py --listen 127.0.0.1 --port 8188 --cache-none)
C:\Users\SeanS\vecshape\.venv\Scripts\python.exe scripts\qwen_image_edit.py `
  --input C:\Users\SeanS\Downloads\CinderRabbit.png `
  --prompt-file examples\logo_edit\edit_prompt.txt `
  --output examples\logo_edit\cinder_rabbit_edited_transparent.png `
  --raw-output examples\logo_edit\cinder_rabbit_edited_rgb.png `
  --transparent --seed 2026122501 --port 8188
```

Options: `--prompt` (or `--prompt-file`), `--negative`, `--steps` (default 4), `--cfg` (1.0), `--seed`,
`--transparent` (BiRefNet matte), `--bg-model`, `--bg-resolution`, `--no-resize`, `--save-workflow PATH`,
`--workflow-template PATH`.

## Worked example — Cinder Rabbit logo edit

Prompt: `examples/logo_edit/edit_prompt.txt` (remove the outward orange circuit traces on both sides of the circle;
replace the spaced subtitle `AI AGENT HARNESS` with the tagline `AI AGENT WORKSPACE` in a bold italic display style
matching the `Cinder Rabbit` title; keep the rabbit/circle/wordmark). Seed `2026122501`, 4 steps, 174.3 s on
RX 7800 XT. Qwen output is 1248×832, resized to the source 1536×1024. The transparent PNG has 75.4 % fully
transparent pixels, 21.8 % opaque and 2.8 % soft matte; previews over checkerboard, white and dark backgrounds were
inspected. Note: the tagline wording is chosen in the prompt — change `AI AGENT WORKSPACE` in a custom prompt to
render any other tagline (QwenEdit spelling is probabilistic: inspect the result).
