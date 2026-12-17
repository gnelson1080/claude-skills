"""Build the plan-check workbook from a findings JSON.

Usage: python3 build_report.py <findings.json> <out.xlsx>

findings.json:
{
  "project": {"site": "APN 123-456-789", "pc_log": "BGR24XXXXX PC1",
              "reviewer": "", "phone": "", "email": "", "date": "1/15/2026",
              "plan_type": "Rough", "sheets_reviewed": 4},
  "items": [
    {"id": "R-33", "dept": "B&S" | "Transportation",
     "section": "MINIMUM ELEMENTS", "item": "Drawing legend, bar scale, north arrow",
     "status": "Fail" | "Needs info" | "Pass" | "N/A",
     "sheets": "1", "evidence": "what was seen on the plan",
     "comment": "correction text for the letter (Fail / Needs info only)",
     "group": "R-9",          # optional: bullet this comment under that preface item
     "letter": true}           # optional: false = redline only, keep out of the letter
  ],
  "redlines": [{"sheet": "2", "location": "NE corner near driveway", "note": "..."}],
  "followup": [                # resubmittals only: one row per prior comment
    {"prior": "G11", "topic": "WDID / QSP", "status": "Not addressed" | "Partially addressed" | "Addressed",
     "evidence": "what the new set shows", "carried_to": "G10"}
  ]
}

Start from scripts/checklist_template.py so every library item is present.
Items left as "TODO" stop the build.

Sheet 1 "Correction Sheet" mirrors the County letter (G01, G02...). Fail and
Needs info items become comments; B&S first, then Transportation. Items with
"group" are bulleted under one comment that starts with the preface text of
the item they name (e.g. all minimum-element bullets under R-9).
Sheet 2 "Review Matrix" lists every item with status and evidence.
Sheet 3 "Redlines" lists sheet-specific markups to place on the PDF.
Sheet 4 "PC Follow-up" (resubmittals) tracks each prior comment's status.
"""
import json
import re
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

LIB = Path(__file__).resolve().parent.parent / "references" / "comment-library.md"
STATUS_FILL = {
    "Fail": "F8D7DA",
    "Needs info": "FFF3CD",
    "Pass": "D4EDDA",
    "N/A": "E9ECEF",
}
WRAP = Alignment(wrap_text=True, vertical="top")
THIN = Border(bottom=Side(style="thin", color="BBBBBB"))


VALID = set(STATUS_FILL)
HEADER_ROWS = {"P-3", "P-4", "P-5", "P-15", "P-44", "R-37", "R-39", "R-41"}


def standard_text():
    """Header, first and last boilerplate items from the comment library."""
    out = {}
    for line in LIB.read_text().splitlines():
        for key, tag in (("header", "**Header:** "), ("first", "**First item:** "), ("last", "**Last item:** ")):
            if line.startswith(f"- {tag}"):
                out[key] = line[len(tag) + 2:]
    return out


def correction_sheet(ws, project, items, std):
    ws.column_dimensions["A"].width = 7
    ws.column_dimensions["B"].width = 100
    ws.column_dimensions["C"].width = 12
    rows = [
        ("TO THE APPLICANT:", True),
        (std.get("header", ""), False),
        ("", False),
        ("COUNTY OF RIVERSIDE, DEPARTMENT OF BUILDING AND SAFETY", True),
        (">>   PLAN CHECK CORRECTIONS   <<", True),
        (f"SITE: {project.get('site', '')}    PHONE: {project.get('phone', '')}    "
         f"P/C Log #: {project.get('pc_log', '')}", False),
        (f"BY: {project.get('reviewer', '')}    EMAIL: {project.get('email', '')}    "
         f"DATE: {project.get('date', '')}", False),
        ("", False),
    ]
    r = 1
    for text, bold in rows:
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=3)
        c = ws.cell(r, 1, text)
        c.font = Font(bold=bold, size=12 if bold else 10)
        c.alignment = Alignment(wrap_text=True, vertical="top",
                                horizontal="center" if bold and r > 1 else "left")
        if r == 2:
            ws.row_dimensions[r].height = 75
        r += 1

    ws.cell(r, 1, "No.").font = Font(bold=True)
    ws.cell(r, 2, "Correction").font = Font(bold=True)
    ws.cell(r, 3, "Sheet(s)").font = Font(bold=True)
    r += 1

    n = 0

    def add(comment, sheets=""):
        nonlocal r, n
        n += 1
        ws.cell(r, 1, f"G{n:02d}").alignment = WRAP
        ws.cell(r, 2, comment).alignment = WRAP
        ws.cell(r, 3, sheets or "").alignment = WRAP
        for col in (1, 2, 3):
            ws.cell(r, col).border = THIN
        ws.row_dimensions[r].height = max(15, 15 * (len(comment) // 95 + 1 + comment.count("\n")))
        r += 1

    def heading(text):
        nonlocal r
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=3)
        ws.cell(r, 1, text).font = Font(bold=True, underline="single")
        r += 1

    add(std.get("first", ""))
    open_items = [i for i in items if i.get("status") in ("Fail", "Needs info")
                  and i.get("comment") and i.get("letter", True)]
    by_id = {i.get("id"): i for i in items}
    members = {}
    for i in open_items:
        if i.get("group"):
            members.setdefault(i["group"], []).append(i)
    for dept in ("B&S", "Transportation"):
        dept_items = [i for i in open_items if i.get("dept", "B&S") == dept and not i.get("group")]
        dept_groups = [g for g, ms in members.items() if ms[0].get("dept", "B&S") == dept]
        if not dept_items and not dept_groups:
            continue
        if dept == "Transportation":
            heading("TRANSPORTATION REVIEW OF GRADING PLANS")
        for g in dept_groups:
            preface = (by_id.get(g) or {}).get("comment", "")
            bullets = "\n".join(m["comment"] for m in members[g])
            sheets = ", ".join(dict.fromkeys(
                part.strip() for m in members[g] for part in m.get("sheets", "").split(",") if part.strip()))
            add(f"{preface}\n{bullets}".strip(), sheets)
        for i in dept_items:
            if i.get("id") in members:
                continue  # preface item, already written with its bullets
            add(i["comment"], i.get("sheets", ""))
    add(std.get("last", ""))
    return n


def matrix_sheet(ws, items):
    headers = ["ID", "Dept", "Section", "Checklist item", "Status", "Sheet(s)", "Evidence on plan", "Comment"]
    widths = [8, 13, 24, 45, 11, 9, 55, 60]
    for col, (h, w) in enumerate(zip(headers, widths), 1):
        c = ws.cell(1, col, h)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="34495E")
        ws.column_dimensions[c.column_letter].width = w
    ws.freeze_panes = "A2"
    for r, i in enumerate(items, 2):
        vals = [i.get("id", ""), i.get("dept", "B&S"), i.get("section", ""), i.get("item", ""),
                i.get("status", ""), i.get("sheets", ""), i.get("evidence", ""), i.get("comment", "")]
        for col, v in enumerate(vals, 1):
            c = ws.cell(r, col, v)
            c.alignment = WRAP
        fill = STATUS_FILL.get(i.get("status"))
        if fill:
            ws.cell(r, 5).fill = PatternFill("solid", fgColor=fill)
    ws.auto_filter.ref = f"A1:H{len(items) + 1}"


def redline_sheet(ws, redlines):
    for col, (h, w) in enumerate(zip(["Sheet", "Location on sheet", "Redline note"], [8, 40, 90]), 1):
        c = ws.cell(1, col, h)
        c.font = Font(bold=True)
        ws.column_dimensions[c.column_letter].width = w
    for r, x in enumerate(redlines, 2):
        for col, k in enumerate(("sheet", "location", "note"), 1):
            ws.cell(r, col, str(x.get(k, ""))).alignment = WRAP


def followup_sheet(ws, rows):
    headers = ["Prior comment", "Topic", "Status", "Evidence in this submittal", "Carried to"]
    for col, (h, w) in enumerate(zip(headers, [12, 30, 18, 80, 12]), 1):
        c = ws.cell(1, col, h)
        c.font = Font(bold=True)
        ws.column_dimensions[c.column_letter].width = w
    fills = {"Not addressed": "F8D7DA", "Partially addressed": "FFF3CD", "Addressed": "D4EDDA"}
    for r, x in enumerate(rows, 2):
        for col, k in enumerate(("prior", "topic", "status", "evidence", "carried_to"), 1):
            ws.cell(r, col, str(x.get(k, ""))).alignment = WRAP
        if x.get("status") in fills:
            ws.cell(r, 3).fill = PatternFill("solid", fgColor=fills[x["status"]])


def main(src, out):
    data = json.loads(Path(src).read_text())
    items = data.get("items", [])
    bad = [f"{i.get('id')}: {i.get('status')!r}" for i in items if i.get("status") not in VALID]
    if bad:
        sys.exit(f"{len(bad)} items have an invalid status (use {sorted(VALID)}): "
                 + "; ".join(bad[:15]) + (" ..." if len(bad) > 15 else ""))
    lib_ids = set(re.findall(r"\*\*([RP]-\d+)", LIB.read_text()))
    missing = sorted(lib_ids - {i.get("id") for i in items} - HEADER_ROWS,
                     key=lambda x: (x[0], int(x[2:])))
    if missing:
        print(f"Note: {len(missing)} library items not in the matrix: {', '.join(missing[:20])}"
              f"{' ...' if len(missing) > 20 else ''}")
    wb = Workbook()
    n = correction_sheet(wb.active, data.get("project", {}), items, standard_text())
    wb.active.title = "Correction Sheet"
    matrix_sheet(wb.create_sheet("Review Matrix"), items)
    redline_sheet(wb.create_sheet("Redlines"), data.get("redlines", []))
    if data.get("followup"):
        followup_sheet(wb.create_sheet("PC Follow-up"), data["followup"])
    wb.save(out)
    counts = {s: sum(1 for i in items if i.get("status") == s) for s in STATUS_FILL}
    print(f"Wrote {out}: {n} letter comments, {len(data.get('redlines', []))} redlines, status counts {counts}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
