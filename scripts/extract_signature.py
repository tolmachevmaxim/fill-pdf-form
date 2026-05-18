#!/usr/bin/env python3
"""Extract a signature from a photo/scan and save as a transparent PNG.

Pipeline:
  1. Convert source to luminance.
  2. Hard-threshold (ink is dark, everything else becomes transparent).
  3. Drop small connected components (kills paper-texture specks).
  4. Trim to bbox, pad, optionally rotate.
  5. Save as RGBA PNG colored to look like pen ink (default: dark navy).

Usage:
  extract_signature.py <src.png|jpg> <out.png>
        [--threshold 95] [--min-blob 80] [--rotate 0|90|180|270|-90]
        [--color "#080F5A"] [--pad 4]

Tips:
  - For a phone photo on white paper, defaults usually work as-is.
  - For dark/textured paper (passport, leather, cardboard), raise --threshold
    to 75-85 — too high keeps texture, too low erases thin strokes.
  - --rotate accepts degrees CCW; -90 turns a vertical signature horizontal.
"""
import sys
import argparse
import numpy as np
from PIL import Image, ImageFilter


def parse_color(s: str):
    s = s.lstrip("#")
    if len(s) == 6:
        return tuple(int(s[i:i+2], 16) for i in (0, 2, 4))
    raise ValueError(f"bad color {s!r} (expect #RRGGBB)")


def drop_small(mask: np.ndarray, min_size: int) -> np.ndarray:
    """Keep only connected components with at least `min_size` pixels."""
    h, w = mask.shape
    visited = np.zeros((h, w), dtype=bool)
    out = np.zeros_like(mask)
    for y0 in range(h):
        for x0 in range(w):
            if mask[y0, x0] < 30 or visited[y0, x0]:
                continue
            stack = [(y0, x0)]
            pixels = []
            while stack:
                cy, cx = stack.pop()
                if cy < 0 or cy >= h or cx < 0 or cx >= w:
                    continue
                if visited[cy, cx] or mask[cy, cx] < 30:
                    continue
                visited[cy, cx] = True
                pixels.append((cy, cx))
                stack.extend([(cy + 1, cx), (cy - 1, cx), (cy, cx + 1), (cy, cx - 1)])
            if len(pixels) >= min_size:
                for (cy, cx) in pixels:
                    out[cy, cx] = mask[cy, cx]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("--threshold", type=int, default=95)
    ap.add_argument("--min-blob", type=int, default=80)
    ap.add_argument("--rotate", type=int, default=0, help="degrees CCW")
    ap.add_argument("--color", default="#080F5A", help="ink color #RRGGBB")
    ap.add_argument("--pad", type=int, default=4)
    args = ap.parse_args()

    r, g, b = parse_color(args.color)

    im = Image.open(args.src).convert("RGB")
    arr = np.array(im)
    gray = (0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]).astype(np.uint8)

    ink = (gray < args.threshold).astype(np.uint8) * 255
    ink_im = Image.fromarray(ink, "L").filter(ImageFilter.GaussianBlur(0.7))
    mask = drop_small(np.array(ink_im), args.min_blob)

    H, W = mask.shape
    rgba = np.zeros((H, W, 4), dtype=np.uint8)
    rgba[..., 0] = r
    rgba[..., 1] = g
    rgba[..., 2] = b
    rgba[..., 3] = mask

    result = Image.fromarray(rgba, "RGBA")
    bbox = result.getbbox()
    if bbox:
        result = result.crop(bbox)

    w2, h2 = result.size
    pad = args.pad
    padded = Image.new("RGBA", (w2 + 2 * pad, h2 + 2 * pad), (0, 0, 0, 0))
    padded.paste(result, (pad, pad), result)
    if args.rotate:
        padded = padded.rotate(args.rotate, expand=True)

    padded.save(args.out)
    print(f"saved {args.out}  size={padded.size}  color={args.color}")


if __name__ == "__main__":
    main()
