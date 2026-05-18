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

PDFs commonly render `☐` as a graphic primitive that's invisible to text extraction — so anchoring on the checkbox itself doesn't work. The reliable approach: anchor on the *label text* next to the box, then nudge a Unicode tick into the box with `xy` (absolute) or a negative `x_offset`.

```json
{ "page": 1, "xy": [51, 559], "value": "✓", "font_size": 10 }
```

How to find the right `xy`:
1. Render the page once with `preview.py --dpi 300`.
2. Crop tight to the checkbox area in `fill.py`'s probe mode (or just guess from the page coordinates — `probe.py` shows you the label's box, the checkbox is usually 8-15pt to its left).
3. Iterate one or two times. `font_size` around `10-12` fills a standard 8-10pt square.

Glyphs that work cleanly in Arial Unicode: `✓` (U+2713), `✗` (U+2717), `☑` (U+2611), `X`.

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
