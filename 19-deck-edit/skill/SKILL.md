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
| paper + template + `slide_plan.json` | extract → figure crops → template profile + adapt (layout/placeholders/fonts/ladder/captions/tables/**native charts / two columns / cover fit / decorations**) → verify → layout audit |
| paper only (+ template) | extract → figure crops → **auto-drafted plan** (`slide_plan.auto.json`) → adapt → verify → audit |
| starting deck + `edit_plan.json` | extract (if paper) → apply edits with versions/diff/lineage → verify (effective plan) → audit |
| starting deck only | empty edit plan: normalise layout elements (footer/slide number), snapshot, verify → audit |

Scripts (also usable one by one):

```bash
python3 scripts/extract_paper.py <paper> <out>          # pages, sections, captions
python3 scripts/extract_figures.py <paper.pdf> <out>     # crop figures → figures/, figures.json
python3 scripts/make_plan.py <out>/paper.json <out>      # auto slide plan (when none is given)
python3 scripts/template_profile.py <template.pptx> <out>
python3 scripts/adapt_template.py plan.json template.pptx profile.json <out>
python3 scripts/deck_edit.py <deck.pptx> edit_plan.json <out> [--template t.pptx] [--plan p.json]
python3 scripts/verify_deck.py <out>/deck.pptx out/paper.json plan.json <out> [--template t.pptx]
python3 scripts/audit_layout.py <out>/deck.pptx template.pptx <out> --profile out/template_profile.json
```

The paper is chosen with `.pdf` preferred over `.docx`/`.md`/`.txt`. `figures/` crops come from
the PDF (embedded image bbox, else the band above the caption); a non-PDF paper records that no
crop was made. The auto plan (only when no plan exists) takes each section's first sentence
as the slide claim, following sentences as bullets, a verbatim page quote as evidence, the
page's figure attached, and notes with the transition; it is flagged `plan.auto` in
`result.json` and in `limits`.

## Edit operations (`edit_plan.json`)

```json
{"deck": {"file_name": "deck.pptx", "version": "v2", "note": "compress for 10-min talk",
          "footer": "Group meeting", "ensure_layout_elements": true},
 "operations": [
   {"op": "set_title", "slide": 2, "text": "..."},
   {"op": "set_bullets", "slide": 2, "bullets": ["...", {"text": "...", "level": 1}]},
   {"op": "add_bullets", "slide": 2, "bullets": ["new point"]},
   {"op": "remove_bullet", "slide": 2, "text": "phrase to drop"},
   {"op": "set_notes", "slide": 2, "notes": "..."},
   {"op": "delete_notes", "slide": 2},
   {"op": "replace_text", "slide": "all", "old": "old", "new": "new"},
   {"op": "set_figure", "slide": 3, "path": "figures/fig1.png", "crop": [0, 0, 1, 1]},
   {"op": "set_footer", "slide": "all", "text": "Group meeting"},
   {"op": "add_slide", "after": 4, "layout": "Title and Content", "title": "...",
    "bullets": ["..."], "notes": "...", "figure": {"path": "figures/fig2.png"},
    "evidence": [{"type": "text", "page": 2, "quote": "verbatim sentence"}]},
   {"op": "delete_slide", "slide": 6},
   {"op": "duplicate_slide", "slide": 2, "after": 2},
   {"op": "move_slide", "slide": 5, "to": 2}
 ]}
```

Content edits address slides by their **current 1-based index**. Operations run in order; the
first failing operation stops the list, the deck stays at its previous version and the error
is recorded — no half-applied state is saved.

Round 2 additions:

- `add_bullets` appends paragraphs to the body placeholder; `remove_bullet` drops paragraphs
  containing a phrase; `delete_notes` clears the notes; `set_footer` sets footer text on one
  or all slides (footer placeholders only);
- `replace_text` now also searches **table cells and speaker notes**;
- `duplicate_slide` copies **pictures** too (blob, position, size, crop) and records the lineage;
- `add_slide` accepts `evidence` (used by the effective plan);
- after the operations, when `deck.ensure_layout_elements` is true (default) every slide that
  lacks the layout's FOOTER / SLIDE_NUMBER placeholders gets them cloned (10 pt) — the counts
  are recorded in `edit_report.json.layout_elements_added`;
- **lineage**: each operation that adds/deletes/moves/duplicates a slide updates the slide
  lineage; `edit_report.json.lineage` and `history.json[*].lineage` record where every final
  slide came from. When `--plan slide_plan.json` is given, `slide_plan.effective.json` is
  written mapping each final slide to its source plan spec (evidence included; added slides
  match a plan slide by title when they carry no evidence). Verification uses the effective
  plan, so evidence checks stay aligned after reordering/adding/deleting slides.

Round 3 additions (native charts and tables; builder synced with the template skill):

- the builder is the same template adapter: a plan can use `chart` (native PowerPoint chart:
  bar/column/bar_horizontal/line/pie/doughnut/scatter, theme accent colours, axis titles and
  data labels), `table`, `columns` (two-content layout) and `figure.fit: "cover"`; layout and
  master decorations are detected and fallback boxes stay clear of them; the audit reports
  charts, crop-aware picture aspect and decoration overlaps;
- `set_chart` replaces the first chart of a slide in place (or adds one in the content
  placeholder), rebuilding it as a native chart from the plan data with the deck's theme
  accents; `set_chart_data` updates the data of the existing chart (categories and series for
  a category chart, x + values for a scatter) while keeping its formatting;
- `set_table` replaces the first table in place; `set_table_cell` edits one cell (row/col are
  1-based and refer to the deck table, header row included);
- `add_slide` accepts `table` and `chart` as well (with bullets the side area narrows to 46 %);
- `duplicate_slide` copies title/body/notes, pictures, tables, charts (category and scatter,
  re-created from their data) **and non-placeholder text boxes such as caption boxes**
  (paragraph fonts preserved); its `after` field is the 1-based slide index to insert after
  (default: right after the source slide);
- slide-number placeholders are renumbered to the final slide index after every add / delete
  / move / duplicate (a real `<a:fld>` slide-number field is left untouched);

## Versions, diff and rollback

- `versions/v0.pptx` is the deck as received; after a successful operation list the new deck
  is saved to `<out>/<file_name>` and copied to `versions/<version>.pptx`;
- `history.json` appends `{version, file, sha256, slides, timestamp, note, operations, diff}`;
- `diff_<version>.json` and `diff_<version>.md` list per slide what changed (title / body /
  notes / pictures, before and after);
- `{"op": "rollback", "version": "v1"}` copies that snapshot back as the working deck, then
  continues with later operations; `versions/` keeps every snapshot, so any version can be
  restored by copying the file.

## Verification (`verify_deck.py`) and audits

`verify_deck.py --template` → template audit: slide masters, all layouts and theme XML parts
byte-identical to the template; slide size equal; layouts used exist in the template; theme
fonts reported; per-slide title, notes (≥20 chars, not a copy of the bullets), overflow
estimate (measured with the deck theme font), evidence resolution (page quotes / figure-table
labels against `paper.json`; quote matching normalises case, ligatures and line-break
hyphenation), numbers vs paper, render (LibreOffice → PDF → PNG) when available. Footer and
slide-number text is excluded from the slide text/numbers it checks.

`audit_layout.py` (round 2) → batch consistency: title is a template placeholder and on the
ladder; title/body size sets; title placeholder geometry identical across slides sharing a
layout; free text boxes counted; footer/slide-number placeholders present when the template
defines them and the slide number text equals the index; all shapes inside the slide; picture
aspect ratio kept; caption/table counts; theme text/background **contrast ratio (WCAG)**;
render/PDF agreement when a render exists. `result.json.layout_audit` carries the verdict.

## Outputs

`deck.pptx` (editable; template masters/layouts/theme preserved) · `versions/` ·
`history.json` · `diff_<version>.json|md` · `edit_report.json` (operations, lineage, layout
element counts) · `slide_plan.effective.json` (after edits/splits) · `template_profile.json` ·
`layout_report.json` · `layout_audit.json` · `evidence_map.json` · `validation.json` ·
`report.md` · `speaker_notes.md` · `paper.json/md` · `figures/` + `figures.json` ·
`starting_deck.pptx` · `render/` (when rendered) · `result.json` (`case_id`,
`output_contract` mapping, deck, versions, validation, layout_audit, limits).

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

- `set_bullets`/`set_notes` need the matching placeholder; slides without one error and
  report it;
- overflow is a font-metric **estimate** (wrapping approximation), not a pixel render;
  body text that does not fit at the floor is split onto a continuation slide by the adapter
  (with `slide_plan.effective.json`), a single non-fitting bullet is flagged;
- evidence checks need `paper.json`; without it, structure/template checks still run;
- scanned PDFs without a text layer need OCR before extraction; figure crops are heuristic
  (image bbox or the band above the caption) and are skipped for non-PDF papers;
- `duplicate_slide` copies text, notes, pictures, tables, charts (category and scatter) and
  non-placeholder text boxes; connectors, SmartArt and other exotic shapes are not copied;
- `set_chart` rebuilds the chart: manual formatting of the original chart (series colours,
  titles, fonts) is replaced by the theme accents and the plan-specified titles;
  `set_chart_data` keeps the chart object and formatting (category charts; scatter needs
  `x` + `values`);
- `set_table` replaces the table object (same box) and re-applies the standard look (bold
  header, fitted font); `set_table_cell` keeps cell formatting;
- slide-number placeholders are literal text clones; real `<a:fld>` slide-number fields are
  left untouched and keep their own numbering;
- the font pairing/fallback and CJK `a:ea` handling apply to decks built by
  `adapt_template.py`; edited starting decks keep their existing run fonts (only the layout
  footer/slide-number clones get 10 pt);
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
scripts/extract_figures.py  figure crops → figures/, figures.json
scripts/make_plan.py   auto slide plan from the paper (when none is supplied)
scripts/template_profile.py  layouts/placeholders/theme/roles → template_profile.json
scripts/adapt_template.py  template-faithful build: layout, fonts, ladder, split, captions, tables
scripts/deck_edit.py   operations + lineage + versions + diffs + footer/number restore
scripts/build_deck.py  legacy simple builder (used when no template exists)
scripts/verify_deck.py template audit, overflow, fonts, evidence, numbers, notes, render
scripts/audit_layout.py  batch consistency + contrast + render/PPTX agreement
references/edit-operations.md, versioning.md, template-and-render.md, failure-modes.md
templates/edit_plan.schema.json, edit_plan.example.json, slide_plan.schema.json,
          slide_plan.example.json
examples/demo-input, examples/demo-output (text only)
```
