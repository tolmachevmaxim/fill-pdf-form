#!/usr/bin/env python3
"""Overlay text onto a flat (non-AcroForm) PDF using anchor-based coordinates.

Usage:
  fill.py <source.pdf> <config.json> <output.pdf>

Config schema (JSON):
{
  "font_path": "/Library/Fonts/Arial Unicode.ttf",   // optional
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
      "xy": [120, 200],           // absolute coords (text baseline)
      "value": "SW1A 1AA"
    },
    {
      "page": 1,
      "checkbox": "Я даю согласие", // find ☐ near this label, center ✓ in it
      "value": "✓"                  // default if omitted
    },
    {
      "page": 2,
      "anchor": "Signature:",       // OR xy
      "image": "/path/to/sig.png",  // raster overlay (PNG with alpha works)
      "width": 80,                  // points; height auto-scaled (or set "height")
      "y_offset": -25               // PNG paste origin is top-left of the box,
                                    // so usually negative to lift above baseline
    }
  ]
}

Three ways to position a text field — anchor / xy / checkbox.
For raster overlays (signatures, stamps): add an `image` key (alongside any
positioning method) and the overlay becomes the PNG/JPG, not text.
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


CHECKBOX_GLYPHS = set("☐❐□▢❑❒❏☑☒◻◼")


def find_checkbox_near(page, label: str, max_dx: float = 80.0):
    """Find the checkbox glyph (☐ / private-use box) closest to `label`.

    PDFs render checkboxes either as Unicode box chars (☐ U+2610) or as
    private-use glyphs (often U+0001 in scanned-then-rebuilt forms). They are
    real characters with a bbox — we just need to identify them. The bbox of
    such a glyph has aspect ratio ~1 (height ≈ width) and width 5-15pt.

    Returns the rect of the checkbox, or None if not found.
    """
    label_rects = page.search_for(label)
    if not label_rects:
        return None
    lr = label_rects[0]
    label_cy = (lr.y0 + lr.y1) / 2

    best = None
    d = page.get_text("rawdict")
    for block in d.get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                for ch in span.get("chars", []):
                    c = ch["c"]
                    bb = ch["bbox"]
                    w = bb[2] - bb[0]
                    h = bb[3] - bb[1]
                    # Either a known box-ish glyph, OR a small square glyph
                    # whose code point looks like a private-use placeholder.
                    is_box = c in CHECKBOX_GLYPHS or (
                        ord(c) < 0x20
                        and 5 <= w <= 15
                        and 5 <= h <= 15
                        and 0.7 <= (w / h) <= 1.4
                    )
                    if not is_box:
                        continue
                    # must be vertically aligned with the label and to its left
                    cy = (bb[1] + bb[3]) / 2
                    if abs(cy - label_cy) > max(h, 6):
                        continue
                    if bb[2] > lr.x0 + 4:  # box must be left of (or barely overlap) label
                        continue
                    dx = lr.x0 - bb[2]
                    if dx > max_dx:
                        continue
                    score = dx  # closer to label wins
                    if best is None or score < best[0]:
                        best = (score, fitz.Rect(*bb))
    return best[1] if best else None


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
        value = str(field.get("value", "") or ("✓" if "checkbox" in field else ""))
        if not value and "image" not in field:
            continue

        local_size = field.get("font_size", font_size)

        if "checkbox" in field:
            box = find_checkbox_near(page, field["checkbox"])
            if box is None:
                misses.append(f"page {pno + 1}: checkbox near {field['checkbox']!r} not found")
                continue
            # Visually center the glyph inside the box. The tick's actual
            # painted bbox is roughly half the font size wide and ~0.7×fs tall
            # sitting above the baseline. We pick the font size to match the
            # box height, then position so the glyph's optical center lands on
            # the box center.
            box_w = box.x1 - box.x0
            box_h = box.y1 - box.y0
            local_size = field.get("font_size", min(box_w, box_h) * 1.4)
            x = box.x0 + (box_w - local_size * 0.55) / 2
            y = box.y1 - (box_h - local_size * 0.7) / 2
            x += float(field.get("x_offset", 0))
            y += float(field.get("y_offset", 0))
        elif "xy" in field:
            x, y = field["xy"]
            x += float(field.get("x_offset", 0))
            y += float(field.get("y_offset", 0))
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

        if "image" in field:
            img_path = field["image"]
            try:
                # We need to know the source image aspect ratio to compute
                # the placement rect. Open via fitz to avoid an extra Pillow dep.
                pix = fitz.Pixmap(img_path)
                aspect = pix.height / pix.width if pix.width else 1.0
                pix = None
            except Exception:
                aspect = 0.3  # sensible default for a signature
            w = float(field.get("width", 80))
            h = float(field.get("height", w * aspect))
            # `x, y` is the text baseline; paste the image with its bottom-left
            # at that point so signatures sit on the form's signature line.
            rect = fitz.Rect(x, y - h, x + w, y)
            page.insert_image(rect, filename=img_path, keep_proportion=True)
        else:
            page.insert_text(
                (x, y),
                value,
                fontname="overlay",
                fontfile=font_path,
                fontsize=local_size,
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
