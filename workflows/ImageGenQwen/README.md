# ImageGenQwen — Qwen Image 2.1 generation (text or reference-guided) + optional transparent cutout

Generates a new image with the local ComfyUI 0.49 stack: `qwen_image_2.1_int8_convrot.safetensors` +
`QwenImage21Cache` + `qwen3vl_8b_int8_convrot.safetensors` + `qwen_image_2.1_vae_bf16.safetensors` (same stack as
CharacterPipeline stage 01 and the 02a A-pose edit). With `--reference` the image is passed to
`TextEncodeQwenImage21` as `images.image_1`, so Qwen Image 2.1 generates a **new** image conditioned on the reference
(e.g. a fresh logo based on an existing logo). `--transparent` appends ComfyUI's core BiRefNet
`RemoveBackground` → `InvertMask` → `JoinImageWithAlpha` (RGBA PNG); `--matte-smoothstep LO HI` tightens the alpha
and unpremultiplies RGB against a black background for crisp vector-logo edges.

## Files

- `graph/qwen_image21_ref.json` — API graph template (`__REFERENCE_IMAGE__`, `<PROMPT>` placeholders, 25 steps, cfg 1.0,
  euler/simple, optional reference latent via TextEncodeQwenImage21 output slot 2). Prompt, seed, resolution, optional
  no-reference EmptyLatentImage and optional matte nodes are filled by the CLI per run.
- `scripts/qwen_image_generate.py` — uploads the reference (if any), queues the graph, polls `/history`, downloads raw
  and RGBA outputs, resizes to the requested/provided size and writes metadata. Reuses `Comfy` from
  `scripts/qwen_image_edit.py`.

## Usage

```powershell
# ComfyUI 0.49 running on 127.0.0.1:8188
C:\Users\SeanS\vecshape\.venv\Scripts\python.exe scripts\qwen_image_generate.py `
  --reference C:\Users\SeanS\...\2.jpg `
  --prompt-file examples\logo_gen\prompt.txt `
  --output examples\logo_gen\cinder_rabbit_new_logo_transparent.png `
  --raw-output examples\logo_gen\cinder_rabbit_new_logo_raw.png `
  --transparent --matte-smoothstep 0.40 0.85 --size reference `
  --seed 2026122501 --steps 25 --resolution 1024
```

Without `--reference` the script does text-to-image (`--width`/`--height`, `--size native|WxH`). Other options:
`--negative`, `--cfg`, `--resolution` (0 keeps reference native multiple of 32), `--bg-model`, `--bg-resolution`,
`--save-workflow`, `--workflow-template`.

## Worked example — new Cinder Rabbit logo from the supplied reference

`examples/logo_gen/`: prompt, raw Qwen Image 2.1 output, final 1536×1024 RGBA transparent logo, checkerboard/white/dark
previews, the exact API workflow submitted, log and metadata. Qwen Image 2.1 (25 steps, cfg 1.0, 1024 reference
resolution, seed 2026122501) took 452.6 s on the RX 7800 XT and produced a 1248×832 native 3:2 design (new leaping
ember-rabbit mark in a broken ring, silver/orange `Cinder Rabbit` wordmark and the `peter was never the same` tagline
from the reference). The BiRefNet alpha was tightened with smoothstep(0.40, 0.85) + RGB unpremultiply and the image
was resized with Lanczos to 1536×1024: 79.9 % fully transparent, 18.9 % opaque, 1.2 % soft edge.
