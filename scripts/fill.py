#!/usr/bin/env python3
"""Overlay text onto a flat (non-AcroForm) PDF using anchor-based coordinates.

Usage:
  fill.py <source.pdf> <config.json> <output.pdf>

Config schema (JSON):
{
  "font_path": "/Library/Fonts/Arial Unicode.ttf",   // optional, default below
  "font_size": 10,                                    // optional
  "color":    [0, 0, 0.5],                            // optional RGB 0..1
  "fields": [
    {
      "page": 1,                  // 1-based
      "anchor": "Name, Surname",  // text to find on the page
      "value": "JOHN DOE",
      "x_offset": 10,             // px from anchor's right edge (default 5)
      "y_offset": 0,              // px from anchor's baseline (default 0)
      "occurrence": 1             // pick Nth match if anchor repeats (default 1)
    },
    {
      "page": 1,
      "xy": [120, 200],           // alternatively, absolute coords (baseline)
      "value": "SW1A 1AA"
    }
  ]
}

A field is positioned via EITHER (anchor + optional offsets) OR (xy).
Anchor matching is case-insensitive substring on the joined word stream.
"""
import json
import sys
import fitz


DEFAULT_FONT = "/Library/Fonts/Arial Unicode.ttf"
DEFAULT_SIZE = 10
DEFAULT_COLOR = (0, 0, 0.5)
DEFAULT_X_OFFSET = 5
DEFAULT_Y_OFFSET = 0


def _baseline_y(page, rect):
    """Compute the *typographic baseline* y for text inside `rect`.

    pymupdf's `search_for` returns bbox where `y1` is the bottom of the bbox
    (includes descender for the font). If we set our overlay's baseline = y1,
    our text ends up sitting ~descender pixels below the form's baseline — so
    on forms where the label has an attached underscore line, the line cuts
    through the middle of our overlay text.

    Real baseline = y_top + ascender × font_size. We pull ascender/size from
    the nearest span returned by `get_text('dict')`. If no metrics are found
    (e.g. text is drawn as a path, not glyphs), fall back to a typographic
    rule of thumb: baseline ≈ y_top + 0.81 × bbox_height.
    """
    fallback = rect.y0 + 0.81 * (rect.y1 - rect.y0)
    d = page.get_text("dict")
    cy = (rect.y0 + rect.y1) / 2
    best = None
    for block in d.get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                bb = span["bbox"]
                # span must vertically overlap our rect and horizontally too
                if bb[3] < rect.y0 - 2 or bb[1] > rect.y1 + 2:
                    continue
                if bb[2] < rect.x0 - 2 or bb[0] > rect.x1 + 2:
                    continue
                asc = span.get("ascender")
                size = span.get("size")
                if asc is None or size is None:
                    continue
                cand = bb[1] + asc * size
                # prefer span whose vertical center is closest to rect's center
                d_v = abs((bb[1] + bb[3]) / 2 - cy)
                if best is None or d_v < best[0]:
                    best = (d_v, cand)
    return best[1] if best else fallback


def find_anchor_xy(page, anchor: str, occurrence: int = 1):
    """Return (x_right, baseline_y) of the Nth anchor occurrence on the page.

    Strategy:
      1. PyMuPDF `search_for(anchor)` — exact phrase match. Preferred because
         it finds multi-word labels as one box, and ignores trailing
         underscores attached to the label word.
      2. Fallback: substring scan over `get_text('words')`.

    `baseline_y` is the typographic baseline (where our overlay's bottom-of-
    letters should sit), NOT the bbox bottom. See `_baseline_y` for why.
    """
    rects = page.search_for(anchor)
    if rects and len(rects) >= occurrence:
        r = rects[occurrence - 1]
        return r.x1, _baseline_y(page, r)

    target = anchor.lower()
    found = 0
    for w in page.get_text("words"):
        x0, y0, x1, y1, word = w[:5]
        if target in word.lower():
            found += 1
            if found == occurrence:
                r = fitz.Rect(x0, y0, x1, y1)
                return x1, _baseline_y(page, r)
    return None


def main():
    if len(sys.argv) != 4:
        print(__doc__)
        sys.exit(1)

    src, cfg_path, out = sys.argv[1:]
    with open(cfg_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    font_path = cfg.get("font_path", DEFAULT_FONT)
    font_size = cfg.get("font_size", DEFAULT_SIZE)
    color = tuple(cfg.get("color", DEFAULT_COLOR))
    fields = cfg.get("fields", [])

    doc = fitz.open(src)
    misses = []

    for field in fields:
        pno = field.get("page", 1) - 1
        if pno < 0 or pno >= doc.page_count:
            misses.append(f"page {pno + 1} out of range")
            continue
        page = doc[pno]
        value = str(field.get("value", ""))
        if not value:
            continue

        if "xy" in field:
            x, y = field["xy"]
        else:
            anchor = field.get("anchor", "")
            occurrence = int(field.get("occurrence", 1))
            xy = find_anchor_xy(page, anchor, occurrence)
            if xy is None:
                misses.append(f"page {pno + 1}: anchor {anchor!r} not found")
                continue
            ax, ay = xy
            x = ax + float(field.get("x_offset", DEFAULT_X_OFFSET))
            y = ay + float(field.get("y_offset", DEFAULT_Y_OFFSET))

        page.insert_text(
            (x, y),
            value,
            fontname="overlay",
            fontfile=font_path,
            fontsize=field.get("font_size", font_size),
            color=color,
        )

    # Subset embedded fonts so we don't ship 20MB+ of Arial Unicode glyphs we
    # never used. `garbage=4` + `deflate=True` further shrinks the result.
    try:
        doc.subset_fonts()
    except Exception:
        pass
    doc.save(out, garbage=4, deflate=True, clean=True)
    doc.close()

    if misses:
        print("Warnings:")
        for m in misses:
            print(f"  - {m}")
    print(f"Saved: {out}")


if __name__ == "__main__":
    main()
