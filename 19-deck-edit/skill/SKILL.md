---
name: academic-deck-edit
description: Build and edit an editable academic slide deck from a paper plus a template, and apply instruction-driven slide edits (set title, rewrite bullets, rewrite speaker notes, replace text, replace a figure, add/delete/duplicate/move slides, roll back to an earlier version) while keeping the template's masters, layouts, theme and fonts intact. Every edit is snapshotted in versions/ with a per-version slide-level diff and a history of what changed and why; verification audits the template (masters/layouts/theme/slide size unchanged), checks placeholders, text overflow risk, fonts, page-level evidence (quotes, figure/table labels), numbers against the paper, speaker notes and slide count, and exports PDF/PNG when LibreOffice is installed. Use when a case provides a paper or source material plus a template and/or starting deck and asks for academic slides, PPT 生成/编辑/迭代, or a revised presentation.
---

# Academic deck: generation, editing, versions

Start from a paper and a template (or a starting deck), produce an editable deck that keeps
the template's masters/layouts/theme, then apply the case's edit instructions as explicit
operations. Every state is versioned with a diff, so a slide can be compared across versions
and the deck rolled back. Finally the deck is verified against the paper, the template and
the renderer.

## Run it

```bash
python3 /skills/weekly-skill/scripts/run_case.py --input /input --out /app/output
```

The skill discovers the inputs and runs the right chain:

| input found in `--input` | chain |
|---|---|
| paper + template + `slide_plan.json` | extract → build deck in template → verify |
| starting deck + `edit_plan.json` | extract (if paper) → apply edits with versions/diff → verify |
| starting deck only | snapshot v0 → verify (no edits; says so) |
| paper only | extract → write `slide_plan.template.json` (fill it, then rerun or call `build_deck.py`) |

Scripts (also usable one by one):

```bash
python3 scripts/extract_paper.py <paper.pdf> <out>
python3 scripts/build_deck.py slide_plan.json <out>/paper.json template.pptx <out>
python3 scripts/deck_edit.py <deck.pptx> edit_plan.json <out> [--template template.pptx]
python3 scripts/verify_deck.py <out>/deck.pptx <out>/paper.json slide_plan.json <out> [--template template.pptx]
```

## Edit operations (`edit_plan.json`)

```json
{"deck": {"file_name": "deck.pptx", "version": "v2", "note": "compress for 10-min talk"},
 "operations": [
   {"op": "set_title", "slide": 2, "text": "..."},
   {"op": "set_bullets", "slide": 2, "bullets": ["...", {"text": "...", "level": 1}]},
   {"op": "set_notes", "slide": 2, "notes": "..."},
   {"op": "replace_text", "slide": "all", "old": "old", "new": "new"},
   {"op": "set_figure", "slide": 3, "path": "figures/fig1.png", "crop": [0, 0, 1, 1]},
   {"op": "add_slide", "after": 4, "layout": "Title and Content", "title": "...",
    "bullets": ["..."], "notes": "...", "figure": {"path": "figures/fig2.png"}},
   {"op": "delete_slide", "slide": 6},
   {"op": "duplicate_slide", "slide": 2, "after": 2},
   {"op": "move_slide", "slide": 5, "to": 2},
   {"op": "rollback", "version": "v1"}
 ]}
```

Content edits (title, bullets, notes, text, figure) address slides by their **current 1-based
index**. The operations run in order; the first failing operation stops the list, the deck
stays at its previous version and the error is recorded — no half-applied state is saved.

## Versions, diff and rollback

- `versions/v0.pptx` is the deck as received; after a successful operation list the new deck
  is saved to `<out>/<file_name>` and copied to `versions/<version>.pptx`;
- `history.json` appends `{version, file, sha256, slides, timestamp, note, operations, diff}`;
- `diff_<version>.json` and `diff_<version>.md` list per slide what changed (title / body /
  notes / pictures, before and after);
- `{"op": "rollback", "version": "v1"}` copies that snapshot back as the working deck, then
  continues with later operations; `versions/` keeps every snapshot, so any version can be
  restored by copying the file.

## Verification (`verify_deck.py`)

- **template audit**: slide masters, every slide layout and the theme XML parts of the deck
  are byte-identical to the template; slide size matches; every slide layout used exists in
  the template; theme fonts (major/minor latin) are reported and flagged if missing on this
  machine; explicit run fonts are listed (the scripts themselves never set a font name);
- **per slide**: title text present, notes present (≥20 chars, not a copy of the slide text),
  pictures and placeholder/text-box counts, content placeholder use;
- **overflow risk**: estimated wrapped-line height from font metrics against the frame height
  per text frame (flagged slides listed);
- **evidence**: when a slide plan has evidence, page quotes are resolved against the paper
  text and figure/table labels against the extracted captions;
- **numbers**: numbers on a slide must occur in the paper;
- **render**: `soffice --headless --convert-to pdf` then per-slide PNG when LibreOffice is
  installed; otherwise the report states that no preview was produced.

## Outputs

`deck.pptx` (editable; template masters/layouts/theme preserved) · `versions/` · `history.json`
· `diff_<version>.json|md` · `evidence_map.json` · `validation.json` · `report.md` ·
`speaker_notes.md` (when built) · `edit_report.json` (operation results) · `paper.json/md` ·
`starting_deck.pptx` · `render/` (when a renderer exists) · `result.json` (`case_id`,
`output_contract` mapping, deck, versions, limits).

## Rules

1. Never set a font name, colour, slide size or master: the template stays the template.
   Title/bullet frames get auto-fit; only titles over 80 characters get a 24 pt size.
2. Claims come from the paper's own results; numbers, units and method names are copied
   verbatim (the verifier checks every slide number against the paper).
3. Each slide's notes are for the presenter (transition, emphasis, backup evidence), not a
   copy of the bullets.
4. Only the languages/versions the case asks for are produced; you rewrite text yourself —
   the skill never translates.
5. Figures are inserted as pictures inside the content area with aspect ratio kept and
   optional crop; a schematic must not be presented as measured data.
6. Record why a version changed (`deck.note`); `diff_*.md` is the audit trail.

## Failure handling

| situation | behaviour |
|---|---|
| no paper found | evidence/numbers checks are skipped and stated; deck still built/edited |
| no plan and no deck | extraction only; `slide_plan.template.json` written; status partial |
| unknown op / missing slide / missing figure | that operation fails, list stops, previous version is kept, error in `edit_report.json` |
| template differs (masters/layouts/theme) | validation failure naming the changed part |
| theme font not installed | validation failure lists the missing font |
| overflow risk | validation failure names the slide and the frame |
| evidence quote/图/表 not found | validation failure |
| number on a slide not in the paper | validation failure lists it |
| notes missing/copied | validation failure |
| LibreOffice absent | deck valid, `limits` states no render |
| slide count above `max_slides` | validation failure; edits can delete slides to fix |

## Limits

- `duplicate_slide` copies title/body/notes but not pictures (recorded per operation);
- `set_bullets`/`set_notes` need the matching placeholder; slides without one are not
  editable this way (the operation errors and reports it);
- overflow is a font-metric **estimate** (word-wrapping approximation), not a pixel render;
- evidence checks need `paper.json`; a case with only a starting deck gets structure/template
  checks but no evidence check;
- scanned PDFs without a text layer need OCR before extraction; figures are not auto-cropped
  from the PDF (provide image paths in the plan);
- rendering and font availability depend on the environment.

## Minimal example

`examples/demo-input/` is **synthetic** (EXAMPLE ONLY): the 2-page paper, the default
template, a 4-slide starting deck, a 5-slide final `slide_plan.json` and an `edit_plan.json`
that retitles slide 2, rewrites its bullets and notes, replaces the title-slide subtitle,
replaces the figure on slide 3 and adds a take-home slide. Run:

```bash
python3 ../submission/scripts/run_case.py --input examples/demo-input --out examples/demo-output
```

It saves the starting deck as v0, applies 6 operations as v2, records `diff_v2.md` (slides
4 → 5, slide 1 body, slide 2 title/body/notes, new slide 5), and `validation.json` reports
`ok: true` with the template audit passing (masters/layouts/theme/slide size unchanged, theme
font Calibri present), no overflow risk, all evidence resolved, all numbers in the paper,
notes present, 5 ≤ 10 slides. Rendering is not available here (no LibreOffice) and is listed
in `limits`.

## Files

```
SKILL.md
scripts/run_case.py    discovery + the right chain → result.json
scripts/extract_paper.py  pages/sections/figure-table captions → paper.json, paper.md
scripts/build_deck.py  slide_plan.json + template → deck.pptx (placeholders, notes)
scripts/deck_edit.py   operations + versions + diffs + rollback
scripts/verify_deck.py template audit, overflow, fonts, evidence, numbers, notes, render
references/edit-operations.md, versioning.md, template-and-render.md, failure-modes.md
templates/edit_plan.schema.json, edit_plan.example.json, slide_plan.schema.json,
          slide_plan.example.json
examples/demo-input, examples/demo-output (text only)
```
