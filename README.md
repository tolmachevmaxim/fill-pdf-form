# fill-pdf-form

Overlay typed text onto a flat (non-AcroForm) PDF — for forms that were scanned, exported, or just shipped without fillable fields. Anchors are found by text search, so the same config keeps working after small layout shifts (e.g. a form publisher tweaking margins between revisions).

Cyrillic, Vietnamese, Greek, accented Latin etc. work out of the box via a Unicode TTF (default: `Arial Unicode.ttf` on macOS).

## Why anchors instead of raw coordinates

Bare `(x, y)` overlays break the moment the form designer nudges a section. Anchoring to the label text on the page (`"Date of birth"`, `"ФИО"`, `"Post code"`) survives reflows and copy-paste between language variants.

The mental model: *"put this value right after this label."* Offsets fine-tune the placement, but you almost never need them larger than ±10pt.

## Workflow

1. **Probe** the form once to learn where its labels sit and how many times each appears:
   ```bash
   python3 scripts/probe.py form.pdf "Name" "Date" "Post code"
   ```
   For each anchor you get every occurrence and a hint to disambiguate via `"occurrence": N` when there's more than one match.

2. **Write a JSON config** mapping anchor → value (see schema below; ready-made examples in `assets/`).

3. **Fill**:
   ```bash
   python3 scripts/fill.py form.pdf config.json form_filled.pdf
   ```

4. **Preview** the result as PNGs:
   ```bash
   python3 scripts/preview.py form_filled.pdf
   # → /tmp/pdf_preview_form_filled/page_1.png ...
   ```

5. Tweak `x_offset` / `y_offset` for any field that's slightly off, re-run. The script is fast — iteration is cheap.

## Config schema

```json
{
  "font_path": "/Library/Fonts/Arial Unicode.ttf",
  "font_size": 10,
  "color": [0, 0, 0.5],
  "fields": [
    { "page": 1, "anchor": "Name, Surname", "value": "JANE SMITH" },
    { "page": 1, "anchor": "Date of birth", "value": "01.01.1970", "x_offset": 10 },
    { "page": 1, "anchor": "Post code",     "value": "SW1A 1AA" },
    { "page": 1, "anchor": "ФИО",           "value": "Иванова Мария Петровна" },
    { "page": 2, "xy": [370, 268],          "value": "01.01.2026" }
  ]
}
```

Top-level keys are all optional. Defaults: Arial Unicode 10pt, dark-blue `(0, 0, 0.5)` (so a filled form is visually distinct from the printed label).

A field is positioned by **either**:

- `anchor` — exact phrase, located via `page.search_for()`. Text is placed right after the rightmost edge of the match, on the same typographic baseline. Use `"occurrence": N` when the anchor repeats on the page (e.g. `"Дом"` also matches `"Домашний"`).
- `xy` — absolute coordinates in points, top-left origin. Use this for spots with no nearby label (loose signature lines, standalone checkboxes).

Optional per-field: `x_offset`, `y_offset`, `font_size`.

## How baselines are computed

The script computes the *typographic baseline* — `y_top + ascender × font_size` — by pulling ascender/size from the nearest span in `page.get_text("dict")`. This matters: `search_for()` returns a bbox whose `y1` includes the font's descender, so naively setting your overlay's baseline to `y1` would drop the new text 2-3pt below the label and make the form's underscore line slice through the middle of your text. Using the real ascender-based baseline keeps your text sitting cleanly above the line.

## Checkboxes

Use `"checkbox": "<label>"` instead of `anchor`/`xy` and the script will find the empty square (`☐` U+2610, or a private-use placeholder glyph that PDFs commonly use for boxes), then center the tick inside it. No coordinates to tune.

```json
{ "page": 1, "checkbox": "I consent to data processing", "value": "✓" }
```

How it works: PDFs draw checkboxes either as real Unicode box characters or as a tiny glyph whose code point is in the private-use area (e.g. `U+0001`) — but in both cases there's a real bounding box for the glyph, just with no extractable letter. `fill.py` scans `get_text("rawdict")` for any small (~5-15pt) near-square glyph horizontally to the left of the label and vertically aligned with it, then sizes/positions the tick to land in the middle of that box. Fallbacks are available: pass `"xy": [x, y]` if auto-detect misses (rare).

Glyphs that work cleanly in Arial Unicode: `✓` (U+2713), `✗` (U+2717), `☑` (U+2611), `X`. Default value is `✓`.

## Signatures and other raster overlays

Add an `image` key to any field — the overlay becomes the PNG/JPG instead of typed text. Positioning works exactly the same (anchor / xy / checkbox). The image's bottom-left lands on the resolved baseline, so for a signature on a `Signature: __________` line, just anchor on "Signature:" and the image sits on the line:

```json
{
  "page": 2,
  "anchor": "Signature:",
  "image": "/path/to/signature.png",
  "width": 90,
  "x_offset": 5,
  "y_offset": -2
}
```

`width` is in PDF points; height is auto-scaled from the source aspect ratio (or pass `height` to force it). Use a PNG with an alpha channel so the signature isn't sitting on a white tile.

### Preparing a signature image

If you only have a phone photo on textured paper, use the bundled extractor:

```bash
python3 scripts/extract_signature.py photo.jpg signature.png \
    --threshold 95 --min-blob 80 --rotate -90
```

It thresholds dark pixels against the background, drops paper-texture specks (small connected components), trims to the signature, optionally rotates, and saves as a transparent PNG.

`--color "#080F5A"` (default) tints the strokes a dark navy that reads like a ballpoint pen on paper — pure black looks like a print artifact in context. Use `--color "#000000"` if you actually want black, or any other `#RRGGBB`.

Hints for the parameters:
- `--threshold` — higher = more pixels treated as ink. Start at 95; if texture leaks through, lower it to 75-85; if thin strokes vanish, raise it.
- `--min-blob` — minimum connected component size in pixels. 80 kills typical paper-texture noise without eating strokes.
- `--rotate` — degrees counter-clockwise. `-90` for a signature that was photographed vertically.

## Common gotchas

- **Cyrillic / Vietnamese shows as boxes** → font lacks the script. Pass a Unicode TTF via `font_path` (Arial Unicode, DejaVu Sans, Noto Sans).
- **Text overlaps the underscore line** → you're on an older version that used bbox `y1` as baseline. Pull the latest `fill.py`.
- **Anchor not found** → run `probe.py` with the exact label string. If still nothing, use `--all` to dump every word — sometimes the form uses non-breaking spaces or attaches a colon to the label.
- **Multiple labels with same text** → use `"occurrence": 1` / `2` / `3` to pick.
- **Output is suddenly 20MB+** → make sure you're calling `doc.subset_fonts()` (fill.py does this automatically).

## Dependencies

- Python 3.9+
- `pymupdf` (`pip install pymupdf`)
- A Unicode TTF font on disk

## Install as an agent skill

The repo's layout (`SKILL.md` + `scripts/` + `assets/`) follows the [Agent Skills](https://agentskills.io) convention. Symlink the repo into your agent's skills directory:

```bash
# Claude Code
ln -sf "$(pwd)" ~/.claude/skills/fill-pdf-form
# Codex
ln -sf "$(pwd)" ~/.agents/skills/fill-pdf-form
# Cursor
ln -sf "$(pwd)" ~/.cursor/skills/fill-pdf-form
```

## License

MIT — see `LICENSE`.
