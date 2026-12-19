"""Build labelled contact sheets from rendered animation proof frames (Pillow).

Usage: python scripts/contact_sheets.py <frames_dir> <out_prefix> [--cols 4] [--rows 3] [--max 36]
Outputs: <out_prefix>1.png, <out_prefix>2.png, ... (e.g. previews/anim_sheet1.png)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ORDER = ["Idle", "Walk", "Run", "Jump", "LightAttack", "Combo", "HeavyAttack", "Roar", "HitReact", "Death"]


def sort_key(p: Path):
    stem = p.stem
    name = stem.rsplit("_", 1)[0]
    frame = stem.rsplit("_", 1)[-1]
    return (ORDER.index(name) if name in ORDER else 99, name, int(frame) if frame.isdigit() else 0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("frames_dir")
    ap.add_argument("out_prefix")
    ap.add_argument("--cols", type=int, default=4)
    ap.add_argument("--rows", type=int, default=3)
    ap.add_argument("--max", type=int, default=36)
    a = ap.parse_args()
    frames = sorted([p for p in Path(a.frames_dir).glob("*.png")], key=sort_key)[: a.max]
    if not frames:
        raise SystemExit("no frames found")
    per = a.cols * a.rows
    for si in range(0, len(frames), per):
        chunk = frames[si:si + per]
        im0 = Image.open(chunk[0]).convert("RGB")
        cw, ch, label_h = im0.width, im0.height, 22
        sheet = Image.new("RGB", (a.cols * cw, a.rows * (ch + label_h)), (24, 24, 28))
        draw = ImageDraw.Draw(sheet)
        for i, fp in enumerate(chunk):
            x, y = (i % a.cols) * cw, (i // a.cols) * (ch + label_h)
            sheet.paste(Image.open(fp).convert("RGB"), (x, y + label_h))
            draw.text((x + 6, y + 4), fp.stem, fill=(230, 230, 230))
        out = Path(f"{a.out_prefix}{si // per + 1}.png")
        out.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(out)
        print("wrote", out, f"{sheet.width}x{sheet.height}", f"{len(chunk)} frames")


if __name__ == "__main__":
    sys.exit(main())
