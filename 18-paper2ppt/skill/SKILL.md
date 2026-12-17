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

The chain works in three calls (run_case.py calls them for you):

```bash
python3 scripts/extract_paper.py <paper.pdf> <out_dir>
# the agent reads paper.md / paper.json and writes slide_plan.json (schema below)
python3 scripts/build_deck.py slide_plan.json <out_dir>/paper.json <template.pptx|none> <out_dir>
python3 scripts/verify_deck.py <out_dir>/deck.pptx <out_dir>/paper.json slide_plan.json <out_dir>
```

`run_case.py` finds the paper (`.pdf/.docx/.md/.txt`), the template (`.pptx`) and
`slide_plan.json` in `--input`. If no plan exists it extracts the paper and writes a fillable
`slide_plan.template.json` (sections as slide titles, figure labels listed).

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

`build_deck.py` opens the template PPTX and adds slides with its layouts, so theme fonts,
colours, footers and placeholders stay the template's. Text is written into the title and
content placeholders (auto-fit enabled for long titles/bullets); a picture is placed into a
second content placeholder when the layout has one, otherwise the content placeholder is
narrowed and the picture put beside it (or below the title when there is no content
placeholder). Pictures keep their aspect ratio, honour `crop` (fractions), and the deck's
slide size is never changed. No font name or colour is set by the script.

## Verification (`verify_deck.py`)

For each slide, `evidence_map.json` records the deck title, notes length, pictures and the
resolved evidence; `validation.json` reports: slide count ≤ max_slides, every title present,
every evidence resolved (page quote found in the page text; figure/table label found in the
extraction), every slide number found in the paper text, notes present and different from
slide text, plus the renderer result. If LibreOffice is installed (`soffice`), the deck is
exported to `render/deck.pdf` and per-slide PNGs; if not, that is recorded in `limits` — no
preview is claimed without it.

## Outputs

| file | content |
|---|---|
| `deck.pptx` | editable deck built inside the template (theme/layouts kept) |
| `paper.json`, `paper.md` | extraction: pages, sections, figure/table captions |
| `slide_plan.json` | the plan that was built (copy it in, or find it in the input) |
| `evidence_map.json` | per slide: title, pictures, notes, evidence → page/quote/label resolution |
| `validation.json` | slide count, evidence, numbers, notes, renderer, failures, `ok` |
| `speaker_notes.md` | all notes per slide (for rehearsal) |
| `report.md`, `run.log`, `render/` | human report, step log, PDF/PNG previews when rendered |
| `result.json` | `case_id`, status, `output_contract` mapping, artifacts, limits |

## Failure handling

| situation | behaviour |
|---|---|
| no paper found | `status: failed`, limit says so |
| no slide_plan.json | extraction runs, `slide_plan.template.json` is written; build/verify are skipped (partial) |
| template missing | `build_deck.py` uses python-pptx's default presentation and reports it |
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
- figure images are not cropped out of the PDF automatically: put the image path in the plan
  (or extract it from the page render);
- no automatic translation: slide text uses the paper's own wording (or the case's given
  translation table);
- the verifier checks existence of quotes and numbers, not whether the claim is a good
  scientific summary — that remains the author's responsibility;
- equation/figure numbering in exotic papers may not be captured by the caption regex.

## Minimal example

`examples/demo-input/` is **synthetic** (EXAMPLE ONLY): a two-page paper PDF (abstract,
methods, results with 312 mAh g-1 at 2 C, 91% retention after 500 cycles, 12 nm pores,
Figure 1 and Table 1 captions), a default python-pptx template, a figure image and a
4-slide `slide_plan.json`. Run:

```bash
python3 ../submission/scripts/run_case.py --input examples/demo-input --out examples/demo-output
```

It extracts 2 pages / 7 sections / Figure 1 / Table 1, builds a 4-slide deck with notes and
one picture, and `validation.json` returns `ok: true` with no failures (evidence resolved,
numbers found, notes present, 4 ≤ 10 slides). Rendering is not available in this
environment (no LibreOffice) and is listed in `limits`.

## Files

```
SKILL.md
scripts/run_case.py     find inputs → extract → build → verify → result.json
scripts/extract_paper.py pages, sections, figure/table captions → paper.json, paper.md
scripts/build_deck.py   slide_plan.json + paper.json + template → deck.pptx, notes
scripts/verify_deck.py  evidence resolution, numbers, notes, slide limit, render
references/slide-plan.md, evidence-rules.md, template-and-render.md, failure-modes.md
templates/slide_plan.schema.json, slide_plan.example.json
examples/demo-input (paper.pdf, template.pptx, fig1.png, slide_plan.json, case.json)
examples/demo-output (text only: paper.md/json, validation, evidence map, report, result)
```
