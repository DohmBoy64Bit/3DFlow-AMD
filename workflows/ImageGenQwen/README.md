# ImageGenQwen — Qwen Image 2.1 generation (text or reference-guided) + optional transparent cutout

Generates a new image with the local ComfyUI 0.49 stack: `qwen_image_2.1_int8_convrot.safetensors` +
`QwenImage21Cache` + `qwen3vl_8b_int8_convrot.safetensors` + `qwen_image_2.1_vae_bf16.safetensors` (same stack as
CharacterPipeline stage 01 and the 02a A-pose edit). `--reference` can be repeated: every image is uploaded and passed
to `TextEncodeQwenImage21` as `images.image_1`, `images.image_2`, … (the first reference sets the output aspect ratio),
so Qwen Image 2.1 can generate a **new** image conditioned on one or more references (e.g. a fresh logo based on a
layout reference + a character reference). `--transparent` appends ComfyUI's core BiRefNet
`RemoveBackground` → `InvertMask` → `JoinImageWithAlpha` (RGBA PNG); `--matte-smoothstep LO HI` tightens the alpha
and unpremultiplies RGB against a black background for crisp vector-logo edges. For flat logos generated on a pure
black background, `--key-black LO HI` skips BiRefNet and derives alpha directly as smoothstep(LO,HI) of max(R,G,B),
unpremultiplying RGB (e.g. `--key-black 3 24`).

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

Without `--reference` the script does text-to-image (`--width`/`--height`, `--size native|WxH`). Multiple references:
add `--reference A --reference B ...`. Other options: `--negative`, `--cfg`, `--resolution` (0 keeps reference native
multiple of 32), `--bg-model`, `--bg-resolution`, `--key-black LO HI`, `--matte-smoothstep LO HI`, `--save-workflow`,
`--workflow-template`.

## Worked examples

1. `examples/logo_gen/cinder_rabbit_new_logo_transparent.png` — new horizontal Cinder Rabbit logo generated from one
   reference logo (25 steps, cfg 1.0, 1024 reference resolution, seed 2026122501, 452.6 s; 1248×832 native, resized to
   1536×1024; BiRefNet matte tightened with smoothstep 0.40–0.85).
2. `examples/logo_gen/cinder_rabbit_banner_logo_transparent.png` — 1536×512 transparent 3:1 README banner built with
   **two references** (the GitHub banner layout on transparent/black + the v2 rabbit character on black), prompt
   `banner_prompt.txt`, seed 2026122504, 25 steps, resolution 896 (native 1536×512), 186.3 s on RX 7800 XT. Output: v2
   rabbit on the left, bold stylized orange `Cinder Rabbit` wordmark and `Peter was never the Same` tagline on the
   right. Transparency via `--key-black`-style deterministic matte (max(RGB) smoothstep 3–24 + RGB unpremultiply):
   85.1 % transparent, 14.0 % opaque, 0.9 % soft edge; previews over checkerboard/white/dark inspected. Also saved at
   1200×400.
3. `examples/logo_gen/cinder_rabbit_logo_concept_v2.png` — vertical white-background concept generated text-to-image
   from the supplied brand brief (rabbit + tilted ear + wordmark + tagline), 1024×1280, 25 steps.
