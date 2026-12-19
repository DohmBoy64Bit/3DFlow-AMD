"""Build labelled contact sheets from images (Pillow).

Animation proof frames (default behaviour, as used by the runner):
  python scripts/contact_sheets.py <frames_dir> <out_prefix> [--cols 4] [--rows 3] [--max 36]
  -> <out_prefix>1.png, <out_prefix>2.png, ... sorted by the animation clip order (Idle, Walk, ... Death)
     and then by frame number, labels on a strip above each tile.

Generic labelled sheet (turnaround views, UltraTex views, ...):
  python scripts/contact_sheets.py <dir> <out.png> --glob "views_albedo_*.png" --order "" --sort natural \
         --cols 3 --rows 2 --max 6 --cell 512 --single --title "Title"
  --order a,b,c   clip/first sort order (empty string disables the list -> filename order)
  --sort order|name|mtime|natural   order = --order list then name/frame; name/natural = natural filename order
  --glob PATTERN  files to pick from <dir> (default *.png)
  --cell N        resize every tile to N x N pixels (default 0 = native size)
  --title TEXT    add a header band with this title
  --single        write exactly <out_prefix> as one PNG (error if the images need more than cols*rows)
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ORDER = ["Idle", "Walk", "Run", "Jump", "LightAttack", "Combo", "HeavyAttack", "Roar", "HitReact", "Death"]


def natural_key(s: str):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


def _font(size: int, bold: bool = False):
    for name in (("arialbd.ttf", "DejaVuSans-Bold.ttf") if bold else ("arial.ttf", "DejaVuSans.ttf")):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    return ImageFont.load_default()


def clip_name(stem: str) -> str:
    return stem.rsplit("_", 1)[0]


def frame_no(stem: str) -> int:
    tail = stem.rsplit("_", 1)[-1]
    return int(tail) if tail.isdigit() else 0


def make_key(order, sort):
    if sort == "mtime":
        return lambda p: p.stat().st_mtime
    if sort == "name" or sort == "natural":
        return lambda p: natural_key(p.stem)
    # sort == "order": clip order list first, then name, then frame number
    def key(p: Path):
        nm = clip_name(p.stem)
        return (order.index(nm) if nm in order else len(order), nm, frame_no(p.stem), natural_key(p.stem))
    return key


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("frames_dir")
    ap.add_argument("out_prefix")
    ap.add_argument("--cols", type=int, default=4)
    ap.add_argument("--rows", type=int, default=3)
    ap.add_argument("--max", type=int, default=36)
    ap.add_argument("--order", default=",".join(ORDER), help="comma separated clip order (default: animation clips; '' = none)")
    ap.add_argument("--sort", choices=["order", "name", "natural", "mtime"], default="order")
    ap.add_argument("--glob", default="*.png")
    ap.add_argument("--cell", type=int, default=0, help="resize each tile to N x N (0 = native)")
    ap.add_argument("--title", default="")
    ap.add_argument("--single", action="store_true", help="write <out_prefix> as one PNG instead of <out_prefix>1.png, ...")
    a = ap.parse_args()
    order = [x.strip() for x in a.order.split(",") if x.strip()]
    frames = sorted([p for p in Path(a.frames_dir).glob(a.glob) if p.is_file()], key=make_key(order, a.sort))
    if a.max and a.max > 0:
        frames = frames[: a.max]
    if not frames:
        raise SystemExit(f"no images found ({a.glob} in {a.frames_dir})")
    per = a.cols * a.rows
    if a.single and len(frames) > per:
        raise SystemExit(f"--single: {len(frames)} images do not fit in {a.cols}x{a.rows}")
    label_h = 24
    title_h = 46 if a.title else 0
    label_font = _font(15)
    title_font = _font(24, bold=True)
    for si in range(0, len(frames), per):
        chunk = frames[si:si + per]
        im0 = Image.open(chunk[0])
        cw, ch = (a.cell, a.cell) if a.cell else (im0.width, im0.height)
        nrows = a.rows if not a.single else max(1, (len(chunk) + a.cols - 1) // a.cols)
        sheet = Image.new("RGB", (a.cols * cw, title_h + nrows * (ch + label_h)), (24, 24, 28))
        draw = ImageDraw.Draw(sheet)
        if a.title:
            tb = draw.textbbox((0, 0), a.title, font=title_font)
            draw.text(((sheet.width - (tb[2] - tb[0])) // 2, (title_h - (tb[3] - tb[1])) // 2 - tb[1]), a.title,
                      fill=(240, 240, 240), font=title_font)
        for i, fp in enumerate(chunk):
            x = (i % a.cols) * cw
            y = title_h + (i // a.cols) * (ch + label_h)
            im = Image.open(fp).convert("RGB")
            if a.cell:
                im = im.resize((cw, ch), Image.Resampling.LANCZOS)
            sheet.paste(im, (x, y + label_h))
            draw.rectangle([x, y, x + cw, y + label_h], fill=(36, 36, 42))
            draw.text((x + 6, y + 4), fp.stem, fill=(230, 230, 230), font=label_font)
        if a.single:
            out = Path(a.out_prefix if a.out_prefix.lower().endswith(".png") else a.out_prefix + ".png")
        else:
            out = Path(f"{a.out_prefix}{si // per + 1}.png")
        out.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(out)
        print("wrote", out, f"{sheet.width}x{sheet.height}", f"{len(chunk)} images")


if __name__ == "__main__":
    sys.exit(main())
