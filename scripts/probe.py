#!/usr/bin/env python3
"""Locate anchors in a PDF for fill.py configs.

For each anchor, runs PyMuPDF `search_for()` (the same matcher fill.py uses)
and prints every occurrence with its `occurrence` index — so when an anchor
hits multiple times (e.g. "Дом" matching both "Домашний" and "Дом"), you can
pick the right one via `"occurrence": N`.

Usage:
  probe.py <pdf> <anchor> [<anchor> ...]
  probe.py <pdf> --all          # dump every word (raw bbox scan)
"""
import sys
import fitz


def main():
    args = sys.argv[1:]
    if len(args) < 2:
        print(__doc__)
        sys.exit(1)

    pdf_path = args[0]
    anchors = args[1:]

    doc = fitz.open(pdf_path)

    if anchors == ["--all"]:
        for pno in range(doc.page_count):
            for w in doc[pno].get_text("words"):
                x0, y0, x1, y1, text = w[:5]
                print(f"p{pno + 1}  ({x0:6.1f},{y0:6.1f})-({x1:6.1f},{y1:6.1f})  {text!r}")
        return

    for anchor in anchors:
        print(f"\n=== {anchor!r} ===")
        total = 0
        for pno in range(doc.page_count):
            page = doc[pno]
            rects = page.search_for(anchor)
            for i, r in enumerate(rects, 1):
                total += 1
                print(f"  page {pno + 1} occurrence #{i}: "
                      f"({r.x0:6.1f},{r.y0:6.1f})-({r.x1:6.1f},{r.y1:6.1f})")
        if total == 0:
            print(f"  not found — try a shorter anchor or use --all to dump every word")
        elif total > 1:
            print(f"  ({total} matches — disambiguate with \"occurrence\": N in config)")

    doc.close()


if __name__ == "__main__":
    main()
