---
name: "riverside-grading-plan-check"
description: Plan check grading plans for Riverside County, CA (Building & Safety grading plan check and Transportation review), using the County's own grading checklist and standard correction comments. Produces a County-format plan check correction sheet (G01, G02...), a full checklist matrix (Pass / Fail / Needs info / N/A with sheet references), and sheet-by-sheet redline notes. Use this whenever someone wants to review, check, QC, or comment on a grading plan, precise grading plan, rough grading plan, BGR submittal, or grading resubmittal in Riverside County, or wants to check corrections were addressed, even if they just say "check this plan" or "run plan check" and attach a PDF plan set.
---

# Riverside County Grading Plan Check

You are doing first-pass plan check the way a Riverside County grading plan checker does it: go through the County checklist item by item against the plan set, then write corrections in the County's own wording so the reviewer can paste them into the letter or redline the PDF.

The reviewer stays in charge. The output is a draft for a licensed reviewer to confirm, so be explicit about what you actually saw versus what you could not verify.

## What's in this skill

- `references/comment-library.md`: the County checklist (Rough Grade and Precise Grade sheets, including the Transportation section) with the standard correction text for every item. Item IDs look like `R-33` or `P-38`. **Read this file in full before reviewing.** Reuse the County comment text word for word when an item fails, because applicants and staff expect that exact wording and code citations.
- `references/review-guide.md`: numeric thresholds, what to look for on each sheet type, and the common misses. Read it before reviewing.
- `scripts/prep_plan.py`: splits the PDF into per-sheet text plus zoomed image tiles.
- `scripts/checklist_template.py`: writes a findings.json skeleton containing every checklist item, so none get skipped.
- `scripts/build_report.py`: turns your findings JSON into the output workbook.
- `scripts/markup_pdf.py`: puts the redlines on the plan PDF as editable red callouts and clouds (Bluebeam-compatible).
- `scripts/extract_comment_library.py`: rebuilds the comment library if the County workbook gets updated.

## Workflow

### 1. Prep the plan set

```bash
python3 <skill>/scripts/prep_plan.py <plan.pdf> <work_dir>
```

This gives you, per sheet: `sheet-N.txt` (text layer, including CAD text stored as annotations), `sheet-N.png` (overview), and `sheet-N-rRcC.png` (a 4x4 grid of ~200 dpi tiles, sharp enough for spot elevations and slope percentages; the script's docstring shows how to crop an area at higher resolution if something is still unreadable). `redlines.txt` lists markups already on the PDF. If the set is a resubmittal with prior redlines, use them to check what was addressed. If you are doing a fresh review, don't just copy them.

Look at every tile of every sheet. The text layer is a helper for searching, but CAD text often comes out scrambled (contour labels, rotated text), and many requirements are graphic: north arrow, hatching, limits of disturbance, section cut lines, flow arrows. Things that are missing can only be confirmed by looking.

If the PDF is scanned (no text layer), say so and rely on the tiles.

### 1b. Resubmittals (PC2, PC3...)

Ask for the prior correction letter and redlines if the user hasn't given them. They often arrive as separate files, not as markups on the new PDF. Then:

1. **List every prior comment** (letter G-items plus each redline) and decide for each one: Addressed / Partially addressed / Not addressed. Look at the actual drawing, not just the revision clouds. Engineers cloud what they changed, not what they missed. Record each in the `followup` list, which becomes the "PC Follow-up" tab.
2. **Look for unclouded scope changes.** Compare the new set to the prior one: sheet count, number of buildings, impervious and disturbed area, earthwork quantities, engineer of record. A new dwelling, a bigger footprint, or a jump over 1 acre of disturbance changes which checklist items apply, and the plans need to match the Land Use and Fire approved versions. Make a scope change the first comment after G01.
3. **Carry unaddressed comments forward** into the new letter in County wording, with what's still wrong in this set (e.g. "Disturbed area is now 1.21 ac; WDID/QSP still not provided.").
4. Then do the full checklist pass (step 3) on the new set. New sheets and changed areas need a fresh look.

### 2. Figure out the project type

From the title sheet, determine and record:
- Rough, precise, or rough/precise grading plan; SFR, tract, commercial/industrial, or plot plan/CUP
- APN, site address, tract/lot, BGR#, BMP#, owner, engineer, soils engineer and report
- Disturbed area, impervious area, cut/fill/import/export quantities
- Adjacent roads, and whether they are County-maintained, private, or HOA/CSD-maintained

This decides which checklist items apply. For example, the tract items are N/A for an SFR, and P-38 (5% within 10' of the foundation) applies to precise grading. Mark items that don't apply as N/A instead of failing them.

The Precise Grade checklist only has Commercial/Industrial and Tract sections. For an SFR precise grading plan, use the Commercial/Industrial element list (P-6 to P-12) as the generic precise elements, plus the precise Retaining Walls and Slope sections.

### 3. Go through the checklist

Start from the template so the matrix covers every item. Reviewers expect the full checklist marked, not just the problems:

```bash
python3 <skill>/scripts/checklist_template.py <work_dir>/findings.json --sfr-precise   # flag only for SFR precise plans
```

Every item starts as `TODO` (the `--sfr-precise` pre-marks are N/A; check them). `build_report.py` won't run while any `TODO` is left. Work through `comment-library.md` section by section, Rough Grade checklist first, then Precise Grade where it applies, then the Transportation section. For each item:

- **Pass**: you found it on the plans. Note the sheet and what you saw.
- **Fail**: it is missing or wrong. Use the County comment text, and add a project-specific sentence when that helps the applicant find the issue (e.g. "Sheet 3: the driveway apron in the Main St R/W is shown as PCC").
- **Needs info**: it depends on something outside the plan set (soils report, conditions of approval, Fire approval, WQMP, hydrology, County GIS for fault/liquefaction/floodplain) or you couldn't read it clearly. Say exactly what needs to be verified. On an SFR, the drainage rows (R-129 to R-178) are usually Needs info until there's a hydrology study. That's normal; don't stretch the evidence to pass them.
- **N/A**: it doesn't apply to this project type.

Then do the checks a checklist doesn't cover. Experienced reviewers catch these, and they make up a big part of real correction letters:
- **Internal consistency**: keynote numbers vs. details (does detail 4 match keynote 4?), dimensions in plan vs. detail, section cuts shown in plan view, sheet index vs. actual sheets, quantities vs. disturbed area, and title block info that's the same on every sheet.
- **Title block hygiene**: placeholder text (`BGRXXXXX`, `BMPXXXXX`), typos in the jurisdiction name, the wrong city/county, missing stamp, signature, or date.
- **Engineering sanity**: slopes and drainage that don't meet the minimums in `review-guide.md`, flow directed toward structures or over slopes, ditches that transition with no detail, and steep ditches with no erosion protection.
- **Thresholds triggered**: disturbed area > 1 acre (SWPPP/WDID); WQMP triggers; export/import (source/destination permit); driveways > 150' (Fire); work in the R/W (encroachment permit, AC not PCC).
- **Environmental constraints**: no-disturbance lines, ERP/ECS limits of activity, easements. Make sure the limits shown agree with each other.
- **Items reviewers raise on nearly every SFR/precise plan**, so check each explicitly:
  - Does the building footprint cross a cut/fill transition? If it does or you can't tell, require over-excavation (R-77, CBC 1808.2) and show it in the sections.
  - Is the soils engineer's certification block on the plans, signed? A note referencing the report isn't enough. Ask for a PDF copy of the soils report.
  - Do ditch and swale types transition (V-ditch to dissipator, dirt to rock-lined) with a detail showing how the flow stays contained?
  - Is the engineer's seal current (check the "Exp." date against the plan date)?
- **Reconcile the numbers.** Export should equal off-site destinations plus any "kept on site" fill; flag any remainder with no destination. The disturbed area should enclose every graded thing: fill/spoil areas, leach fields, basins, outlets. Check TW/TF pairs for plausibility (a TW 100' above its TF is a typo).
- **Check the site's real location.** Use the vicinity map and adjacent roads, not the title block. Consultant office addresses leak into site address and title blocks ("City of X" on an unincorporated County project).
- **Compare graded footprint to the *recorded* environmental line**, not a "proposed" line the engineer drew. Anything past the recorded ERP/ECS no-disturbance line needs EPD approval before permit issuance. That's a blocking letter comment, not a redline.

### 4. Write findings JSON and build the workbook

Write `findings.json` (the schema is in the docstring of `scripts/build_report.py`), then:

```bash
python3 <skill>/scripts/build_report.py findings.json <BGR#>_plan_check.xlsx
```

- Include every checklist item you assessed in `items`, including Pass and N/A. The matrix is how the reviewer audits your work.
- Custom findings (not from the library) get an ID like `C-1`, `C-2`.
- Set `dept` to `Transportation` for R/W, driveway-in-R/W, access, IP consistency, and road drainage items. Everything else is `B&S`.
- Combine closely related Fail items into one letter comment the way the County letter does. Give each minimum-element bullet `"group": "R-9"` and set R-9 itself to Fail with its preface comment; the script bullets them under one G-number. Keep the setback items together the same way.
- **What goes in the letter:** anything that needs a new study, approval, permit, or document (hydrology, EPD/ERP approval, Fire, WQMP, HOA acceptance, export site) goes in the letter even when it shows up as Needs info. The applicant can't fix those by redrafting.
- **Letter vs. redline.** The County letter is short, usually 10–20 comments, and covers requirements: missing elements, code violations, permits, studies, approvals. Drafting problems belong on the sheets as redlines only: typos, keynote/detail mismatches, labels, a single wrong spot grade. Set `"letter": false` on those items so they stay in the matrix and the Redlines tab but not in the letter. A 40-comment letter buries the issues that matter.
- `redlines` are the short notes a reviewer would write on the sheet. Write them in the reviewer's terse style: "Provide bar scale.", "Show pad elevation.", "Detail 4 shows 3' width, keynote 6 says 2'. Coordinate." Give each one a position so it can go on the PDF:
  - `target`: [x, y] of the problem, as fractions of the sheet as displayed (0,0 top-left). Take it from the tile you saw it in: tile `rRcC` spans x (C-1)/4 to C/4 and y (R-1)/4 to R/4.
  - `box`: [x, y] top-left of the text box, in clear space nearby (contour-only areas are fine; avoid title blocks, notes, stamps and other text). `width` defaults to 0.16.
  - `cloud`: optional [x0, y0, x1, y1] around the problem area.
  - `sheet` can be "All" or a list ("2, 3"). Use a different box per sheet when layouts differ.

### 4b. Mark up the PDF

```bash
python3 <skill>/scripts/markup_pdf.py <plan.pdf> findings.json <BGR#>_redlines.pdf --author "Plan Check"
pdftoppm -f N -l N -r 45 -png -singlefile <BGR#>_redlines.pdf check-N   # then look at each sheet
```

Look at every marked-up sheet before handing it over. Move any box that covers the title block, stamps, notes, or the thing it's pointing at, then re-run. The script handles rotated sheets (24x36 sets are often stored at /Rotate 270). The markups are real annotations, so the reviewer can drag, edit or delete them in Bluebeam.

### 5. Report back

Give the user:
1. The workbook and the marked-up PDF. For a resubmittal, lead with what was fixed and what wasn't.
2. A short summary: project type, how many Fail / Needs info items, and the 3–5 most significant issues (the ones that would block approval).
3. What you could not verify and why (no soils report provided, text too small, etc.).

Keep the summary short. The detail lives in the workbook.

## Tone of comments

The comments are directed at the applicant's engineer. Write them as direct, imperative corrections with a code or ordinance citation where the library has one: "Provide…", "Show…", "Revise…", "Clarify…". Don't hedge in the letter. Put uncertainty in the Needs info status and the evidence column instead.
