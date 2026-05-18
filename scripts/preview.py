#!/usr/bin/env python3
"""Render a PDF's pages to PNG for quick visual QA after filling.

Usage:
  preview.py <pdf> [<out_dir>] [--dpi N]

Default out_dir: /tmp/pdf_preview_<stem>/
Default dpi: 150
"""
import sys
import os
import fitz


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        sys.exit(1)

    pdf_path = args[0]
    out_dir = None
    dpi = 150
    i = 1
    while i < len(args):
        if args[i] == "--dpi" and i + 1 < len(args):
            dpi = int(args[i + 1])
            i += 2
        else:
            out_dir = args[i]
            i += 1

    if out_dir is None:
        stem = os.path.splitext(os.path.basename(pdf_path))[0]
        out_dir = f"/tmp/pdf_preview_{stem}"

    os.makedirs(out_dir, exist_ok=True)

    doc = fitz.open(pdf_path)
    paths = []
    for pno in range(doc.page_count):
        pix = doc[pno].get_pixmap(dpi=dpi)
        out = os.path.join(out_dir, f"page_{pno + 1}.png")
        pix.save(out)
        paths.append(out)
    doc.close()

    for p in paths:
        print(p)


if __name__ == "__main__":
    main()
