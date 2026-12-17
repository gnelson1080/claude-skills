"""Prepare a grading plan PDF for review.

Usage: python3 prep_plan.py <plan.pdf> <out_dir>

Writes to out_dir:
  summary.txt          page count, sheet size, per-sheet title guess
  sheet-N.txt          text layer for each sheet (CAD text is often stored as
                       annotations, so those are included too)
  redlines.txt         reviewer markups already on the PDF (anything not
                       authored by "AutoCAD SHX Text"), if any
  sheet-N.png          whole sheet at overview resolution
  sheet-N-rRcC.png     4x4 grid of zoomed tiles (~200 dpi), readable for spot
                       elevations, slope percentages and callouts

If a detail is still too small, crop it at higher resolution:
  pdftoppm -f N -l N -r 300 -x X -y Y -W W -H H -png -singlefile plan.pdf out
"""
import os
import subprocess
import sys

import pypdf
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
CAD_AUTHORS = {"AutoCAD SHX Text"}
OVERVIEW_DPI = 40
TILE_DPI = 200
GRID = 4


def clean(s):
    return " ".join(str(s).split())


def dedupe(texts):
    """Bluebeam stores CAD text as many progressively truncated copies; keep the longest."""
    uniq = sorted(set(texts), key=len, reverse=True)
    kept = []
    for t in uniq:
        if not any(t in k for k in kept):
            kept.append(t)
    return kept


def main(pdf, out):
    os.makedirs(out, exist_ok=True)
    reader = pypdf.PdfReader(pdf)
    summary, redlines = [], []
    for n, page in enumerate(reader.pages, 1):
        text = subprocess.run(
            ["pdftotext", "-raw", "-f", str(n), "-l", str(n), pdf, "-"],
            capture_output=True, text=True,
        ).stdout
        cad = []
        for a in page.get("/Annots") or []:
            a = a.get_object()
            contents = a.get("/Contents")
            if not contents or not str(contents).strip():
                continue
            author = str(a.get("/T") or "")
            if author in CAD_AUTHORS:
                cad.append(clean(contents))
            else:
                redlines.append(f"Sheet {n} [{author} {a.get('/Subtype')}]: {clean(contents)}")
        with open(f"{out}/sheet-{n}.txt", "w") as f:
            f.write(text)
            if cad:
                f.write("\n\n=== CAD text stored as annotations ===\n")
                f.write("\n".join(dedupe(cad)))
        w, h = page.mediabox.width / 72, page.mediabox.height / 72
        first = clean(text)[:120]
        summary.append(f"Sheet {n}: {w:.0f}x{h:.0f} in, rotate={page.get('/Rotate', 0)} | {first}")

        subprocess.run(["pdftoppm", "-f", str(n), "-l", str(n), "-r", str(OVERVIEW_DPI),
                        "-png", "-singlefile", pdf, f"{out}/sheet-{n}"], check=True)
        big = f"{out}/_big-{n}"
        subprocess.run(["pdftoppm", "-f", str(n), "-l", str(n), "-r", str(TILE_DPI),
                        "-png", "-singlefile", pdf, big], check=True)
        img = Image.open(big + ".png")
        tw, th = img.width // GRID, img.height // GRID
        pad = 100  # overlap so callouts on a tile edge stay readable
        for r in range(GRID):
            for c in range(GRID):
                box = (max(c * tw - pad, 0), max(r * th - pad, 0),
                       min((c + 1) * tw + pad, img.width), min((r + 1) * th + pad, img.height))
                img.crop(box).save(f"{out}/sheet-{n}-r{r + 1}c{c + 1}.png")
        os.remove(big + ".png")

    with open(f"{out}/summary.txt", "w") as f:
        f.write(f"{pdf}\n{len(reader.pages)} sheets\n" + "\n".join(summary) + "\n")
    with open(f"{out}/redlines.txt", "w") as f:
        f.write("\n".join(redlines) if redlines else "No reviewer markups found.\n")
    print(open(f"{out}/summary.txt").read())
    print(f"{len(redlines)} existing reviewer markups -> {out}/redlines.txt")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
