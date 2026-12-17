"""Put plan-check redlines on the PDF as editable markups (Bluebeam-style).

Usage: python3 markup_pdf.py <plan.pdf> <findings.json> <out.pdf> [--author NAME]

Reads findings["redlines"]. Each redline that has positions becomes a red
callout box (FreeText annotation with a leader line) and, optionally, a red
cloud rectangle around the problem area:

  {"sheet": "2", "note": "Provide WDID & QSP.",
   "target": [0.62, 0.41],          # point the leader arrow touches
   "box":    [0.70, 0.30],          # top-left corner of the text box
   "width":  0.16,                  # optional, box width as fraction of sheet width
   "cloud":  [0.58, 0.37, 0.66, 0.45]}   # optional area to outline

Positions are fractions of the sheet AS DISPLAYED (0,0 = top-left, 1,1 =
bottom-right), the same orientation as the prep_plan.py images. A tile
sheet-N-rRcC.png from the 4x4 grid covers x in [(C-1)/4, C/4] and y in
[(R-1)/4, R/4], so a spot seen in a tile converts directly.

"sheet" may be "All" (repeated on every sheet) or "2, 3". Redlines without
"target" and "box" are skipped and listed so you can position them.

The markups are real annotations: they show in any PDF viewer and can be
moved, edited or deleted in Bluebeam. Check the result by rendering:
  pdftoppm -f 2 -l 2 -r 40 -png out.pdf check
"""
import json
import sys
import textwrap

import pypdf
from pypdf.generic import (ArrayObject, DecodedStreamObject, DictionaryObject, FloatObject,
                           NameObject, NumberObject, TextStringObject)

RED = (1, 0, 0)
FONT_PT = 14          # text size on a 24x36 sheet; reads well at full size
LEAD = 1.25
PAD = 6


class Sheet:
    """Maps displayed-sheet coordinates (points, origin top-left) to PDF user space."""

    def __init__(self, page):
        box = page.cropbox
        self.x0, self.y0 = float(box.left), float(box.bottom)
        self.w, self.h = float(box.width), float(box.height)
        self.rot = int(page.get("/Rotate", 0)) % 360
        self.dw, self.dh = (self.h, self.w) if self.rot in (90, 270) else (self.w, self.h)

    def pdf(self, xd, yd):
        if self.rot == 0:
            x, y = xd, self.h - yd
        elif self.rot == 90:
            x, y = yd, xd
        elif self.rot == 180:
            x, y = self.w - xd, yd
        else:  # 270
            x, y = self.w - yd, self.h - xd
        return x + self.x0, y + self.y0

    def frac(self, fx, fy):
        return fx * self.dw, fy * self.dh

    def text_matrix(self, xd, yd):
        """Tm so text reads left-to-right on the displayed sheet."""
        ox, oy = self.pdf(xd, yd)
        rx, ry = self.pdf(xd + 1, yd)
        ux, uy = self.pdf(xd, yd - 1)
        return [rx - ox, ry - oy, ux - ox, uy - oy, ox, oy]


def fmt(v):
    return f"{v:.2f}"


def wrap(note, width_pt):
    chars = max(12, int(width_pt / (FONT_PT * 0.52)))
    return textwrap.wrap(note, chars) or [""]


def add_markup(writer, page_index, sheet, r, author):
    tx, ty = sheet.frac(*r["target"])
    bx, by = sheet.frac(*r["box"])
    bw = sheet.dw * r.get("width", 0.16)
    lines = wrap(r["note"], bw - 2 * PAD)
    bh = len(lines) * FONT_PT * LEAD + 2 * PAD

    # leader from nearest box edge midpoint to target
    cx = min(max(tx, bx), bx + bw)
    cy = min(max(ty, by), by + bh)
    if bx <= tx <= bx + bw and by <= ty <= by + bh:
        cx, cy = bx, by + bh / 2

    pts_d = [(bx, by), (bx + bw, by), (bx + bw, by + bh), (bx, by + bh), (tx, ty), (cx, cy)]
    pts = [sheet.pdf(*p) for p in pts_d]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    rect = [min(xs) - 6, min(ys) - 6, max(xs) + 6, max(ys) + 6]

    ops = ["q", "1 1 1 rg", "1 0 0 RG", "1.5 w"]
    corners = pts[:4]
    ops.append(f"{fmt(corners[0][0])} {fmt(corners[0][1])} m " +
               " ".join(f"{fmt(x)} {fmt(y)} l" for x, y in corners[1:]) + " h B")
    # leader + arrowhead
    (lx, ly), (ex, ey) = sheet.pdf(cx, cy), sheet.pdf(tx, ty)
    ops.append(f"{fmt(lx)} {fmt(ly)} m {fmt(ex)} {fmt(ey)} l S")
    vx, vy = lx - ex, ly - ey
    n = max((vx ** 2 + vy ** 2) ** 0.5, 1e-6)
    vx, vy = vx / n * 12, vy / n * 12
    a1 = (ex + vx - vy * 0.4, ey + vy + vx * 0.4)
    a2 = (ex + vx + vy * 0.4, ey + vy - vx * 0.4)
    ops.append(f"1 0 0 rg {fmt(ex)} {fmt(ey)} m {fmt(a1[0])} {fmt(a1[1])} l {fmt(a2[0])} {fmt(a2[1])} l h f")
    # text
    ops.append("BT /Helv %d Tf 1 0 0 rg" % FONT_PT)
    for i, line in enumerate(lines):
        tm = sheet.text_matrix(bx + PAD, by + PAD + FONT_PT * (i + 1) * LEAD - FONT_PT * 0.25)
        safe = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        ops.append(" ".join(fmt(v) for v in tm) + f" Tm ({safe}) Tj")
    ops += ["ET", "Q"]

    ap = DecodedStreamObject()
    ap.set_data("\n".join(ops).encode("latin-1", "replace"))
    ap.update({
        NameObject("/Type"): NameObject("/XObject"),
        NameObject("/Subtype"): NameObject("/Form"),
        NameObject("/BBox"): ArrayObject([FloatObject(v) for v in rect]),
        NameObject("/Resources"): DictionaryObject({NameObject("/Font"): DictionaryObject({
            NameObject("/Helv"): DictionaryObject({
                NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
                NameObject("/Encoding"): NameObject("/WinAnsiEncoding")})})}),
    })
    box_pdf = [sheet.pdf(bx, by), sheet.pdf(bx + bw, by + bh)]
    annot = DictionaryObject({
        NameObject("/Type"): NameObject("/Annot"),
        NameObject("/Subtype"): NameObject("/FreeText"),
        NameObject("/IT"): NameObject("/FreeTextCallout"),
        NameObject("/Rect"): ArrayObject([FloatObject(v) for v in rect]),
        NameObject("/RD"): ArrayObject([FloatObject(0)] * 4),
        NameObject("/CL"): ArrayObject([FloatObject(v) for v in (ex, ey, lx, ly)]),
        NameObject("/LE"): NameObject("/OpenArrow"),
        NameObject("/Contents"): TextStringObject(r["note"]),
        NameObject("/T"): TextStringObject(author),
        NameObject("/Subj"): TextStringObject("Plan Check Redline"),
        NameObject("/DA"): TextStringObject(f"1 0 0 rg /Helv {FONT_PT} Tf"),
        NameObject("/C"): ArrayObject([FloatObject(c) for c in RED]),
        NameObject("/F"): NumberObject(4),
        NameObject("/AP"): DictionaryObject({NameObject("/N"): writer._add_object(ap)}),
    })
    _ = box_pdf
    writer.add_annotation(page_index, annot)

    if r.get("cloud"):
        x0, y0 = sheet.frac(*r["cloud"][:2])
        x1, y1 = sheet.frac(*r["cloud"][2:])
        c = [sheet.pdf(x0, y0), sheet.pdf(x1, y1)]
        crect = [min(c[0][0], c[1][0]), min(c[0][1], c[1][1]), max(c[0][0], c[1][0]), max(c[0][1], c[1][1])]
        cap = DecodedStreamObject()
        cap.set_data(("q 1 0 0 RG 2.5 w %s %s %s %s re S Q" % (
            fmt(crect[0] + 2), fmt(crect[1] + 2), fmt(crect[2] - crect[0] - 4), fmt(crect[3] - crect[1] - 4))).encode())
        cap.update({NameObject("/Type"): NameObject("/XObject"), NameObject("/Subtype"): NameObject("/Form"),
                    NameObject("/BBox"): ArrayObject([FloatObject(v) for v in crect])})
        writer.add_annotation(page_index, DictionaryObject({
            NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject("/Square"),
            NameObject("/Rect"): ArrayObject([FloatObject(v) for v in crect]),
            NameObject("/C"): ArrayObject([FloatObject(c) for c in RED]),
            NameObject("/BS"): DictionaryObject({NameObject("/W"): FloatObject(2.5)}),
            NameObject("/BE"): DictionaryObject({NameObject("/S"): NameObject("/C"), NameObject("/I"): FloatObject(1)}),
            NameObject("/T"): TextStringObject(author),
            NameObject("/Contents"): TextStringObject(r["note"]),
            NameObject("/F"): NumberObject(4),
            NameObject("/AP"): DictionaryObject({NameObject("/N"): writer._add_object(cap)}),
        }))


def sheets_for(value, count):
    v = str(value).strip()
    if v.lower() == "all":
        return list(range(1, count + 1))
    return [int(s) for s in v.replace(" ", "").split(",") if s.isdigit()]


def main(src, findings, out, author="Plan Check"):
    writer = pypdf.PdfWriter(clone_from=pypdf.PdfReader(src))
    redlines = json.load(open(findings)).get("redlines", [])
    placed, skipped = 0, []
    n = len(writer.pages)
    for r in redlines:
        if "target" not in r or "box" not in r:
            skipped.append(f"Sheet {r.get('sheet')}: {r.get('note', '')[:60]}")
            continue
        for s in sheets_for(r["sheet"], n):
            if 1 <= s <= n:
                add_markup(writer, s - 1, Sheet(writer.pages[s - 1]), r, author)
                placed += 1
    writer.write(out)
    print(f"Wrote {out}: {placed} markups placed")
    if skipped:
        print(f"{len(skipped)} redlines have no position and were skipped:")
        print("\n".join("  " + s for s in skipped))


if __name__ == "__main__":
    args = sys.argv[1:]
    author = "Plan Check"
    if "--author" in args:
        i = args.index("--author")
        author = args[i + 1]
        del args[i:i + 2]
    main(*args[:3], author=author)
