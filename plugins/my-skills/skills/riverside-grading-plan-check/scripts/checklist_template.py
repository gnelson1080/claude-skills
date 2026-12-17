"""Write a findings.json skeleton with every checklist item from the comment library.

Usage: python3 checklist_template.py <out.json> [--sfr-precise]

Every item gets status "TODO" plus its section, label and County comment, so
the reviewer only fills in status / sheets / evidence. build_report.py refuses
to run while any item is still "TODO", which guarantees a complete matrix.

--sfr-precise pre-marks items that never apply to a single-family precise
grading plan (tract-only, parking lot, desert AQMD, etc.) as N/A. Review those
pre-marks; they are a starting point, not a decision.
"""
import json
import re
import sys
from pathlib import Path

LIB = Path(__file__).resolve().parent.parent / "references" / "comment-library.md"
TRANSPORTATION = range(146, 179)  # R-146..R-178 sit under "Transportation review"
# section prefaces and duplicate "custom comment" rows, not checks
HEADER_ROWS = {"P-3", "P-4", "P-5", "P-15", "P-44", "R-37", "R-39", "R-41"}
SFR_NA = {
    "R-15": "No previous rough grading permit.",
    "R-25": "Not a previously graded site.",
    "R-51": "SFR; R-50 applies.",
    "R-55": "Combined with R-54.",
    "R-63": "Not a tract.", "R-65": "Not a tract.", "R-68": "SFR.",
    "R-69": "Not a tract.", "R-70": "Not a tract.",
    "R-88": "Superseded by P-38 for precise grading.", "R-89": "See P-39.",
    "R-94": "No parking lot.", "R-95": "No parking lot.", "R-96": "No parking lot.",
    "R-106": "No parking lot.", "R-114": "SFR.", "R-115": "Not a USE case.",
    "R-167": "Header row.", "P-35": "No parking lot.",
}
SFR_NA.update({f"P-{n}": "Tract precise section; N/A for SFR." for n in range(16, 29)})


def parse_library():
    items, section, cur = {}, None, None
    for line in LIB.read_text().splitlines():
        if line.startswith("### "):
            section = line[4:]
            continue
        m = re.match(r"- \*\*([RP]-\d+)(?: \(preface\))?:?\*\*:? ?(.*)", line)
        if m:
            cur = m.group(1)
            items[cur] = {"section": section, "item": m.group(2), "comment": ""}
            continue
        m = re.match(r"\s+- Comment: (.*)", line)
        if m and cur:
            items[cur]["comment"] = m.group(1)
    return items


def main(out, sfr_precise=False):
    lib = parse_library()
    rows = []
    for iid, x in lib.items():
        if iid in HEADER_ROWS:
            continue
        n = int(iid[2:])
        status, evidence = "TODO", ""
        if sfr_precise and iid in SFR_NA:
            status, evidence = "N/A", SFR_NA[iid]
        rows.append({
            "id": iid,
            "dept": "Transportation" if iid.startswith("R-") and n in TRANSPORTATION else "B&S",
            "section": x["section"], "item": x["item"], "status": status,
            "sheets": "", "evidence": evidence, "comment": x["comment"],
        })
    data = {"project": {}, "items": rows, "redlines": [], "followup": []}
    Path(out).write_text(json.dumps(data, indent=1))
    todo = sum(r["status"] == "TODO" for r in rows)
    print(f"Wrote {out}: {len(rows)} items, {todo} to review")


if __name__ == "__main__":
    main(sys.argv[1], "--sfr-precise" in sys.argv)
