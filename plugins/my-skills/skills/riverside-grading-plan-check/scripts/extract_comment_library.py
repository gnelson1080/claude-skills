"""Rebuild references/comment-library.md from the County's grading plan-check workbook.

Usage: python3 extract_comment_library.py <workbook.xlsx> <output.md>

Each checklist row has a label in column B and the standard correction text
in formulas like =IF(H10<>"","<text>","") spread across columns J..S.
"""
import re
import sys
import warnings

import openpyxl

warnings.filterwarnings("ignore")

SHEETS = {"Rough Grade Cklist": "R", "Precise Grade Cklist": "P"}
FIRST_ROW = {"Rough Grade Cklist": 8, "Precise Grade Cklist": 3}  # rows above are reviewer/header fields
TEXT_COLS = "JKLMNOPQRS"
LITERAL = re.compile(r'^=IF\(H\d+<>"","(.*)",""\)$', re.S)
CELL_REF = re.compile(r'^=IF\(H\d+<>"",([A-Z]+\d+),""\)$')


def cell_text(ws, value):
    if value is None:
        return ""
    s = str(value)
    m = LITERAL.match(s)
    if m:
        return m.group(1).replace('""', '"')
    m = CELL_REF.match(s)
    if m:
        return str(ws[m.group(1)].value or "")
    return "" if s.startswith("=") else s


def main(src, out):
    wb = openpyxl.load_workbook(src)
    lines = [
        "# Riverside County Grading Plan Check: Comment Library",
        "",
        f"Extracted from `{src.split('/')[-1]}`. IDs are `<sheet>-<row>`: "
        "R = Rough Grade Cklist, P = Precise Grade Cklist.",
        "Section headers come from the workbook. 'Comment' is the County's standard "
        "correction text; reuse it verbatim when the item fails.",
        "",
    ]
    cs = wb["Correction Sheet"]
    lines += [
        "## Standard letter text (always included)",
        "",
        f"- **Header:** {' '.join(str(cs['A3'].value).split())}",
        f"- **First item:** {' '.join(str(cs['C13'].value).split())}",
        f"- **Last item:** {' '.join(str(cs['X199'].value).split())}",
        "",
    ]
    for name, prefix in SHEETS.items():
        ws = wb[name]
        lines += [f"## {name}", ""]
        prev = None
        for row in range(FIRST_ROW[name], ws.max_row + 1):
            label = ws[f"B{row}"].value
            add = ws[f"H{row}"].value
            text = "".join(cell_text(ws, ws[f"{c}{row}"].value) for c in TEXT_COLS).strip()
            a = ws[f"A{row}"].value
            if a and str(a).strip() not in ("Ck'd",) and not label:
                lines += [f"### {str(a).strip()}", ""]
            if not label:
                continue
            label = " ".join(str(label).split())
            if label == prev:  # paired row that only feeds a custom comment
                continue
            prev = label
            if add == "Add Comment" or (a == "Ck'd" and not text):
                lines += [f"### {label}", ""]
                if text:
                    lines += [f"- **{prefix}-{row} (preface):** {' '.join(text.split())}", ""]
                continue
            lines.append(f"- **{prefix}-{row}** {label}")
            if text:
                lines.append(f"  - Comment: {' '.join(text.split())}")
        lines.append("")
    open(out, "w").write("\n".join(lines))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
