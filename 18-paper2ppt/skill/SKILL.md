---
name: paper-to-academic-ppt
description: Turn a paper (PDF/DOCX/MD/TXT) into an editable academic slide deck (PPTX) that follows a given template, carries one claim per slide with bullets, keeps speaker notes separate from slide text, and maps every slide to its source (page quote, figure or table caption). Extracts pages/sections/figure and table captions from the paper, builds the deck inside the template's layouts and placeholders, verifies evidence resolution and numbers against the paper text, and exports PDF/PNG previews when a renderer is installed. Use when a case provides a paper plus (optionally) a template and asks for a presentation, slide deck, PPT, 汇报 slides or 论文转 PPT.
---

# Paper to academic slides

One command chain from a paper to a deck you can present and defend: extract the paper's
pages/sections/figure and table captions, write one claim per slide with speaker notes,
build the PPTX inside the template, then verify that every slide's evidence resolves to the
paper and that every number on the slides exists in the paper.

## Run it

```bash
python3 /skills/weekly-skill/scripts/run_case.py --input /input --out /app/output
```

The chain works in this order (run_case.py calls the steps for you):

```bash
python3 scripts/extract_paper.py <paper.pdf> <out_dir>
python3 scripts/extract_figures.py <paper.pdf> <out_dir>     # crop figures → figures/, figures.json
# with a plan: use slide_plan.json; without: auto-draft slide_plan.auto.json from the paper
python3 scripts/make_plan.py <out_dir>/paper.json <out_dir>
python3 scripts/build_deck.py slide_plan.json <out_dir>/paper.json <template.pptx|none> <out_dir>
python3 scripts/verify_deck.py <out_dir>/deck.pptx <out_dir>/paper.json slide_plan.json <out_dir>
```

`run_case.py` finds the paper (prefers `.pdf`, then `.docx`, then `.md`/`.txt`; a markdown
copy of a PDF is not used for figure extraction), the template (`.pptx`) and
`slide_plan.json` in `--input`.

- **Figure extraction** (`extract_figures.py`): for each Figure caption the figure region
  above it is located (an embedded raster image's bounding box when present, otherwise the
  band between the preceding text block and the caption for vector figures) and rendered at
  300 dpi to `figures/<kind>_<number>.png`; `figures.json` records label, page, bbox, method
  and path. This gives slides the paper's own figures without manual cropping. A non-PDF
  paper produces no figure crops (recorded; fake text pages are never used).
- **Auto-drafted plan** (`make_plan.py`, only when the input has no `slide_plan.json`): one
  slide per substantial section — title = the section's first sentence, bullets = the next
  sentences (verbatim prefixes, truncated), evidence = a verbatim page quote, the section's
  figure attached with its label, and notes with the section transition and backup evidence;
  a closing slide uses the paper's last concluding sentence. The result is written to
  `slide_plan.auto.json`, flagged in `result.json` (`plan.auto: true`) and in `limits`, and
  should be reviewed before presenting. Every generated slide is still checked against the
  paper by `verify_deck.py`.

## What the paper extraction gives you

`paper.json` / `paper.md`: per-page text with page numbers, detected sections, figure and
table captions with their pages. **Use this as the only source of facts** — quote it verbatim
for evidence, do not paraphrase numbers, units or method names.

## slide_plan.json schema

```json
{
  "deck": {"title": "...", "language": "en", "max_slides": 10, "file_name": "deck.pptx"},
  "slides": [
    {"id": "S1", "layout": "Title Slide", "title": "...", "subtitle": "Paper presentation",
     "notes": "why this paper, what the audience should take away",
     "evidence": [{"type": "text", "page": 1, "quote": "verbatim sentence from p.1"}]},
    {"id": "S2", "layout": "Title and Content",
     "title": "Claim of this slide (one sentence, the finding not the topic)",
     "bullets": ["point 1", {"text": "sub-point", "level": 1}],
     "figure": {"path": "figures/fig1.png", "label": "Figure 1", "crop": [0,0,1,1]},
     "notes": "transition, emphasis, what to say if asked; not a copy of the bullets",
     "evidence": [{"type": "figure", "label": "Figure 1"},
                  {"type": "text", "page": 2, "quote": "verbatim sentence"}]},
    {"id": "S3", "layout": "Title and Content", "title": "...",
     "bullets": ["..."],
     "evidence": [{"type": "table", "label": "Table 1"}]}
  ]
}
```

Rules for writing the plan:

1. **One claim per slide**, taken from the paper's own contributions (not paragraph order).
   Title = the claim; bullets = supporting facts, ≤ 5 per slide, short phrases.
2. **Evidence on every slide**: a verbatim quote with its page, or a figure/table label
   (table/figure evidence may carry `page` and `quote`). The verifier resolves each one
   against the paper extraction; unresolved evidence fails the deck.
3. **Numbers, units, method names are copied from the paper** — nothing is rounded, converted
   or invented. The verifier lists any slide number that does not occur in the paper.
4. **Speaker notes** say the transition, the emphasis and the backup evidence — they are not
   the bullet text repeated (the verifier rejects missing/duplicate notes).
5. **Only the requested language** is written; the plan's `deck.language` and template text
   are kept as given.
6. Slide 1 uses the template's title layout; content slides use the title-and-content layout.
   `run_case.py` builds at most `deck.max_slides` slides (excess is reported, not silently
   dropped).

## Template behaviour

With a template PPTX the deck is built by the shared **template adapter**
(`template_profile.py` + `adapt_template.py`, the same engine as the template-adapt skill);
without a template the legacy `build_deck.py` is used. The adapter opens the template and
adds slides with its layouts, so theme fonts, colours, footers and placeholders stay the
template's, and:

- fills the title/subtitle/body placeholders; when a layout lacks one, the text goes into a
  text box inside a safe area (recorded under `fallbacks`);
- uses the theme's Latin/East-Asian fonts, replaces a missing face with an installed fallback
  and sets it explicitly on the runs (CJK runs get an `a:ea` face), and records the resolution
  in `font_resolution`;
- fits titles (40→20 pt) and bodies (28→16 pt) with a font-metric ladder over mixed CJK/Latin
  text; when the bullets still do not fit at the floor they are **split onto a continuation
  slide** (`… (cont.)`, same layout/notes/evidence); `slide_plan.effective.json` is the
  final slide sequence;
- places figures keeping their aspect ratio (optional `fit: "cover"` centre-crops), with an
  optional caption box (`label`/`caption`, `figure_numbers`); rejects unsafe paths per figure;
- optional native table (`table`), native chart (`chart`: bar/column/line/pie/doughnut/scatter
  with theme accent colours, axis titles, data labels, caption, `chart_numbers`) and
  two-column bullets (`columns` → two-content layout);
- detects layout/master decorations and keeps fallback boxes clear of full-width bands and
  side strips; footer / slide-number placeholders are cloned and the slide number follows the
  final index;
- never changes the slide size; the template's masters/layouts/theme parts are left
  byte-identical (checked by the template audit).

## Verification (`verify_deck.py`)

For each slide, `evidence_map.json` records the deck title, notes length, pictures and the
resolved evidence; `validation.json` reports: slide count ≤ max_slides, every title present,
every evidence resolved (page quote found in the page text; figure/table label found in the
extraction), every slide number found in the paper text, notes present and different from
slide text, plus the overflow estimate (measured with the deck theme font), the template
audit (masters/layouts/theme parts byte-identical to the template, slide size, layouts used
exist, theme fonts present) and the renderer result. `layout_audit.py` adds batch-consistency
checks (title placeholder geometry per layout, title/body size ladders, footer/slide-number
presence and number text, caption/table/chart counts, decoration overlaps, theme contrast,
render/PDF agreement) — the verdict is in `result.json.layout_audit` and `ok` requires it.
If LibreOffice is installed (`soffice`), the deck is exported to `render/deck.pdf` and
per-slide PNGs; if not, that is recorded in `limits` — no preview is claimed without it.

## Outputs

| file | content |
|---|---|
| `deck.pptx` | editable deck built inside the template (theme/layouts kept) |
| `paper.json`, `paper.md` | extraction: pages, sections, figure/table captions |
| `slide_plan.json` | the plan that was built (from the input, or `slide_plan.auto.json`) |
| `slide_plan.auto.json` | auto-drafted plan when the input had none (`result.json` → `plan.auto: true`) |
| `figures/`, `figures.json` | figures cropped from the PDF at 300 dpi with label, page, bbox, method |
| `evidence_map.json` | per slide: title, pictures, notes, evidence → page/quote/label resolution |
| `validation.json` | slide count, evidence, numbers, notes, renderer, failures, `ok` |
| `speaker_notes.md` | all notes per slide (for rehearsal) |
| `report.md`, `run.log`, `render/` | human report, step log, PDF/PNG previews when rendered |
| `template_profile.json` | layouts, placeholders, theme fonts/colours, role mapping (when a template is given) |
| `layout_report.json` | per-slide layout/font/ladder/fallback/figure/table/chart decisions |
| `slide_plan.effective.json` | final slide sequence after continuation splits |
| `layout_audit.json` | batch consistency: title geometry/sizes, footer & number, captions/tables/charts, decoration overlaps, contrast |
| `result.json` | `case_id`, status, `output_contract` mapping, plan, artifacts, `layout_audit`, limits |

## Failure handling

| situation | behaviour |
|---|---|
| no paper found | `status: failed`, limit says so |
| template has no title/body placeholder | text goes to a fallback text box in the safe area (recorded in `layout_report.fallbacks`) |
| bullet text does not fit at the floor | bullets split onto a continuation slide; a single non-fitting bullet is flagged `overflow` |
| template layout has a decoration band | the safe area is shrunk away from it; the audit reports any remaining overlap |
| layout audit finds a problem (e.g. slide-number text ≠ index) | `layout: …` limits and `result.json.layout_audit`; result becomes `partial` |
| no slide_plan.json | an auto-drafted plan (`slide_plan.auto.json`) is built from the paper's own sentences and flagged in `limits`; if even that cannot be drafted, `slide_plan.template.json` is written and build/verify are skipped (partial) |
| non-PDF paper (md/txt) | figure extraction records `no PDF available` and returns no crops (fake text pages are not used) |
| caption at page top / no region above it | that figure is recorded with `path: null` and a note |
| quote not found on the cited page | evidence unresolved → validation failure, listed |
| number on a slide not in the paper | `numbers_unknown` in evidence_map, validation failure |
| notes missing or equal to the slide text | validation failure |
| more slides than `max_slides` | extra slides are not built; `truncated` reported |
| figure image missing | slide is built without the picture; build record shows `figure: false` |
| LibreOffice absent | deck still built; `limits` says render not produced |
| PDF encrypted / unreadable | extraction raises; recorded in `run.log`, status partial |

## Limits

- extraction is regex-based on the paper text; a PDF without a text layer (scanned) yields
  no text — run OCR first (the environment's OCR tool) and pass the text/MD instead;
- figure crops are heuristic: embedded images use their bbox; vector figures use the band
  between the previous text block and the caption (a figure placed above its caption and
  under body text is found; figures below captions or in multi-column layouts may need a
  manual crop);
- the auto-drafted plan is a skeleton: its titles are the sections' first sentences, not
  edited claims; review it (and its `plan.auto: true` flag) before presenting;
- quote matching normalises case, ligatures and line-break hyphenation; an edited quote will
  still fail the check;
- no automatic translation: slide text uses the paper's own wording (or the case's given
  translation table);
- the verifier checks existence of quotes and numbers, not whether the claim is a good
  scientific summary — that remains the author's responsibility;
- equation/figure numbering in exotic papers may not be captured by the caption regex;
- the template adapter's fitting/automation is the same as the template-adapt skill: a
  font-metric estimate, automatic split adds slides (counted against `max_slides`), captions
  only when the plan gives `label`/`caption`, chart data is taken from the plan as given,
  `fit: "cover"` crops, and decoration avoidance covers wide bands/strips (other floating
  decorations are only reported by the audit).

## Minimal example

`examples/demo-input/` is **synthetic** (EXAMPLE ONLY): a two-page paper PDF (abstract,
methods, results with 312 mAh g-1 at 2 C, 91% retention after 500 cycles, 12 nm pores,
Figure 1 and Table 1 captions), a default python-pptx template, a figure image and a
4-slide `slide_plan.json`. Run:

```bash
python3 ../submission/scripts/run_case.py --input examples/demo-input --out examples/demo-output
```

It extracts 2 pages / 7 sections / Figure 1 / Table 1, crops Figure 1 from the PDF
(`figures/figure_1.png` at 300 dpi) and builds a 4-slide deck with notes and one picture;
`validation.json` returns `ok: true` with no failures (evidence resolved, numbers found,
notes present, 4 ≤ 10 slides). Without a `slide_plan.json` the same input yields a 7-slide
auto-drafted plan (`slide_plan.auto.json`, `plan.auto: true`) with the figure attached and
validation `ok: true`. Rendering is not available in this environment (no LibreOffice) and is
listed in `limits`.

## Files

```
SKILL.md
scripts/run_case.py     find inputs → extract → figures → auto-plan if needed → build → verify
scripts/extract_paper.py pages, sections, figure/table captions → paper.json, paper.md
scripts/extract_figures.py figure crops from the PDF → figures/, figures.json
scripts/make_plan.py    auto-draft slide_plan.auto.json from paper.json (+ figures)
scripts/build_deck_adapted.py  template_profile + adapt_template → deck (legacy output names)
scripts/template_profile.py  layouts/placeholders/theme fonts+colours → template_profile.json
scripts/adapt_template.py  template-faithful build: placeholders, fonts, ladder, split,
                           captions, tables, charts, two columns, cover, decorations
scripts/build_deck.py   legacy builder used when no template is present
scripts/verify_deck.py  evidence resolution, numbers, notes, slide limit, template audit, render
scripts/audit_layout.py  batch consistency: title geometry/sizes, numbers, captions/tables/
                        charts, decoration overlaps, contrast
references/slide-plan.md, evidence-rules.md, template-and-render.md, failure-modes.md
templates/slide_plan.schema.json, slide_plan.example.json
examples/demo-input (paper.pdf, template.pptx, fig1.png, slide_plan.json, case.json)
examples/demo-output (text only: paper.md/json, figures.json, validation, evidence map, report, result)
```
