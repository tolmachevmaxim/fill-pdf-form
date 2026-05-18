---
name: fill-pdf-form
description: Fill non-fillable (flat / scanned) PDF forms by overlaying text onto blank underscore lines. Use whenever a user asks to fill, заполнить, complete, or pre-populate a PDF form that isn't an AcroForm — government forms, insurance/medical authorizations, hospital intake, application forms. Triggers on "fill PDF", "заполни PDF за меня", "complete this form", "anchor text overlay", "non-fillable PDF".
allowed-tools: Bash(python3 *)
---

# Fill PDF Form

Overlay typed text onto blank lines of a flat PDF using anchor-based coordinates (no AcroForm needed). Cyrillic-safe via Arial Unicode.

## Quick Commands

```bash
S=~/.claude/skills/fill-pdf-form

# 1. Probe — shows occurrence count per anchor (use to pick the right N)
python3 $S/scripts/probe.py form.pdf "Name" "Date of birth" "ФИО"

# 2. Fill from a JSON config
python3 $S/scripts/fill.py form.pdf config.json form_filled.pdf

# 3. Render PNGs for visual QA
python3 $S/scripts/preview.py form_filled.pdf

# 4. Extract a signature from a photo (transparent PNG, pen-blue ink)
python3 $S/scripts/extract_signature.py photo.jpg signature.png --rotate -90
```

Example configs: `assets/example_rus.json`, `assets/example_eng.json`
Config schema, anchor-offset workflow, gotchas: README.md
