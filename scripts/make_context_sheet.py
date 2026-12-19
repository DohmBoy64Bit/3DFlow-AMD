"""Build a labelled character context sheet (Pillow): concept + turnaround views (+ optional renders) in one PNG.

Usage:
  python scripts/make_context_sheet.py label=path [label=path ...] <out.png> [--cols 3] [--cell 512] [--title TEXT] [--allow-missing]

Example (the runner calls this at the end of the turnaround stage):
  python scripts/make_context_sheet.py "concept=01_concept/concept.png" "front A-pose=02_turnaround/front_apose.png" \
         back=02_turnaround/back.png "right side=02_turnaround/right_side.png" \
         "three-quarter=02_turnaround/three_quarter.png" "left side=02_turnaround/left_side.png" \
         02_turnaround/context_sheet.png --cols 3 --cell 512 --title "Cinder Warden - context sheet"

Layout: dark background, title band (when --title is given), a grid of square tiles (images resized to --cell),
a caption strip above every tile. --allow-missing skips tiles whose image file does not exist (e.g. a 1B
uploaded-source run where 01_concept/concept.png was not produced by the text lane).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def _font(size: int, bold: bool = False):
    for name in (("arialbd.ttf", "DejaVuSans-Bold.ttf") if bold else ("arial.ttf", "DejaVuSans.ttf")):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    return ImageFont.load_default()


def make_sheet(tiles, out: Path, cols=3, cell=512, title="", gap=14, label_h=34, title_h=58, bg=(24, 24, 28), cell_bg=(34, 34, 40)):
    if not tiles:
        raise SystemExit("no tiles to draw")
    title_h = title_h if title else 0
    label_font, title_font = _font(17), _font(30, bold=True)
    rows = (len(tiles) + cols - 1) // cols
    width = gap + cols * (cell + gap)
    height = gap + title_h + rows * (label_h + cell + gap)
    sheet = Image.new("RGB", (width, height), bg)
    draw = ImageDraw.Draw(sheet)
    if title:
        tb = draw.textbbox((0, 0), title, font=title_font)
        draw.text(((width - (tb[2] - tb[0])) // 2, gap + (title_h - (tb[3] - tb[1])) // 2 - tb[1] - 4), title,
                  fill=(242, 242, 242), font=title_font)
    for i, (label, path) in enumerate(tiles):
        r, c = divmod(i, cols)
        x = gap + c * (cell + gap)
        y = gap + title_h + r * (label_h + cell + gap)
        draw.rectangle([x, y, x + cell, y + label_h], fill=cell_bg)
        lb = draw.textbbox((0, 0), label, font=label_font)
        draw.text((x + (cell - (lb[2] - lb[0])) // 2, y + (label_h - (lb[3] - lb[1])) // 2 - lb[1]), label,
                  fill=(236, 236, 236), font=label_font)
        im = Image.open(path).convert("RGB").resize((cell, cell), Image.Resampling.LANCZOS)
        sheet.paste(im, (x, y + label_h))
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    print(f"wrote {out} {sheet.width}x{sheet.height} tiles={len(tiles)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("items", nargs="+", help="label=path pairs, then the output PNG path")
    ap.add_argument("--cols", type=int, default=3)
    ap.add_argument("--cell", type=int, default=512)
    ap.add_argument("--title", default="")
    ap.add_argument("--allow-missing", action="store_true", help="skip label=path entries whose file does not exist")
    a = ap.parse_args()
    out = Path(a.items[-1])
    tiles, missing = [], []
    for it in a.items[:-1]:
        if "=" not in it:
            raise SystemExit(f"expected label=path, got: {it}")
        label, path = it.rsplit("=", 1)   # last '=' so labels may contain '=' (e.g. "black = non-metal")
        p = Path(path)
        if not p.is_file():
            missing.append(path)
            continue
        tiles.append((label.strip(), p))
    if missing and not a.allow_missing:
        raise SystemExit("missing image(s): " + ", ".join(missing) + "  (use --allow-missing to skip them)")
    make_sheet(tiles, out, cols=a.cols, cell=a.cell, title=a.title)


if __name__ == "__main__":
    sys.exit(main())
