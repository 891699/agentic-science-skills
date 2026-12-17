---
name: label-fix-bilingual-layout
description: Correct text labels on scientific figures and typeset the requested language version (Chinese, English, or Chinese-English bilingual). Fixes spelling, units and scientific symbols from the replacement text supplied by the case, reflows long or bilingual labels (wrapping, automatic font-size fitting, alignment) so they do not overlap or cover the figure, edits only the target label areas, and proves the rest of the figure is untouched. Works on raster figures (PNG/JPG) and SVG. Use when a case gives a figure plus target labels with their positions, the accurate replacement text or a zh-en glossary, a font requirement and a target language version.
---

# Figure labels: correction and Chinese-English typesetting

Fix what the case says is wrong, in the language the case asks for, inside the space the
label already occupies: rewrite the label text, wrap it or stack the Chinese and English
lines, shrink the font only as far as needed, and leave every other pixel (or SVG node)
exactly as it was. The label check lists each label with old text, new text, language, lines,
font size, fit and status.

## Run it

```bash
python3 /skills/weekly-skill/scripts/run_case.py --input /input --out /app/output
# optional overrides:
python3 /skills/weekly-skill/scripts/run_case.py --input /input --out /app/output --language bilingual
```

The case supplies the accurate text and the target language; the skill does not translate,
does not invent units and does not shorten a label by dropping scientific qualifiers.

## What it reads

| input | where | used for |
|---|---|---|
| figure(s) | any `.png/.jpg/.jpeg/.tif/.tiff/.svg` | the figure to correct |
| label table | `labels.json` / `label_edits.json` / `*.csv` / `case.json.labels` | old text, new text, zh/en, bbox, anchor, object |
| glossary / 对照表 | `glossary.json` / `terms.csv` / `*.md` | bilingual pairing when only one language is given |
| font requirement | `case.json.font` / `font_family` / style file | which font to use |
| language version | `case.json.language` / `target_language` / task text | `zh`, `en` or `bilingual` |

Label table fields: `id`, `old`, `new` (or `zh` + `en`), `bbox` (pixels `[x,y,w,h]` or
fractions), `anchor` (`left/center/right`), optional `font_size`, `object` (object
description), `note`. See `templates/labels.schema.json`.

## Rules

1. **Text accuracy** — the new text comes verbatim from the case's replacement text or
   glossary; scientific symbols and units are used exactly as given (`mg/mL`, `μL`, `°C`,
   `cm²`, `p < 0.05`); no unit is invented or dropped; no qualifier is deleted to make it fit.
2. **Language version** — only the requested version is produced: `en` → English only,
   `zh` → Chinese only, `bilingual` → Chinese line above the English line. A Chinese request
   prompt does **not** turn an English figure into Chinese.
3. **Layout** — each label is laid out inside its box: greedy wrapping (break at CJK
   characters and Latin words), the largest font size from a ladder (down to 8 px) whose
   wrapped text fits, same alignment as before, same text colour; the bilingual pair is two
   lines with 1.15 line spacing.
4. **Preserve everything else** — raster: only the pixels inside the label boxes change, and
   the diff is checked (`changed_outside_boxes` must be 0); SVG: only the target `<text>`
   nodes change, element counts and all other text are compared.
5. **No silent failure** — a label without a bbox, without replacement text, or without the
   second language (and no glossary entry) is marked `unresolved` with a reason, and the
   result is `partial` instead of presenting it as done.

## Processing

1. `case_io.py` reads the case, labels, glossary, language and font requirement.
2. Resolve each label's text: `new`, or `zh`/`en` filled from the glossary — anything missing
   is recorded as unresolved, never translated by the skill.
3. Raster path (`edit_image.py`): estimate the background and text colour around the label
   box, erase **all** target boxes first (so overlapping boxes cannot clip a neighbour), then
   draw the new text with the fitted font size and wrapped lines.
4. SVG path (`edit_svg.py`): find the `<text>` node by its exact old text (or id), replace
   its content; a bilingual pair becomes `<tspan>` lines inside the same `<text>`.
5. Verify and report: `label_check.json`, `validation.json`, `report.md`, `result.json`.

## Using the image-generation model

If the harness offers an image-generation tool, it is for **illustrations**, not for text:
models misspell scientific labels and units. Text is always drawn by this skill from the
given replacement text. Never ask a generative model to "write the corrected label" on the
figure; if it must generate a region, keep text as vector text on top and list the
generated region in `limits`.

## When the case describes labels in prose

Read the task text and the case materials, then write `labels.json` in the case root
(or pass `--labels` after creating it) using the fields in `templates/labels.schema.json`:
copy the old text and the replacement text **verbatim** from the case (do not
paraphrase), take the bbox either from the given position description (convert
fractions or object coordinates to pixels) or by measuring the label on the image, and
put the language version in `case.json.language` when the case does not. Do not add a
label the case did not list and do not change text the case did not ask about.

## Outputs

| file | content |
|---|---|
| `updated/<name>.corrected.png` or `.svg` | the corrected figure (requested language only) |
| `label_check.json` | per label: old, new, zh/en, language, status, lines, font size, fit, object |
| `validation.json` | edited / unresolved counts, language checks, fit, content preserved, font |
| `report.md` | readable report with the label table and limits |
| `result.json` | `case_id`, `status`, `results` (contract fields → artifacts), labels, validation |
| `raw/`, `run.log` | input snapshot with sha256, step log |

## Failure handling

| situation | behaviour |
|---|---|
| label box missing | `status: unresolved`, reason "no bounding box"; other labels still edited |
| no replacement text | `status: unresolved`, reason "no replacement text given" |
| bilingual requested, second language missing, no glossary entry | `status: unresolved` (no invention) |
| no CJK font installed for zh/bilingual | fall back to a Latin font and record the missing CJK font in `limits`; the label check marks the language problem |
| font file absent | recorded in `limits`; labels are not drawn rather than drawn wrong |
| text does not fit even at the minimum size | `fit: false` in the label check, result `partial` |
| old text not found in an SVG | `status: unresolved`, reason "label text not found in the SVG" |
| PDF figure | recorded in `limits` (convert to PNG/SVG first) |

## Limits

- raster correction needs the label bounding box from the case; the skill does not OCR a
  figure to guess where a label is;
- raster editing paints the box with the estimated local background, so a label over a
  texture/gradient may need a supplied `background` colour;
- SVG editing assumes the label text is a plain `<text>` node (text in paths cannot be
  re-lettered — recorded as unresolved);
- no translation, no terminology decisions: bilingual pairs come from the case or its
  glossary;
- PDF pages are not edited directly.

## Minimal example

`examples/demo-input/` — a synthetic PNG and SVG figure with a misspelled label
("Urin sample") and a wrong unit ("mg/ml"), a `labels.json` giving the corrected zh/en text
and boxes, a `glossary.json`, `case.json` with `language: bilingual` and `font_family: Arial`.
Run:

```bash
python3 /skills/weekly-skill/scripts/run_case.py --input examples/demo-input --out examples/demo-output
```

It writes `updated/figure_png.corrected.png` and `updated/figure_svg.corrected.svg` with
"尿液样本 / Urine sample" and "浓度 (mg/mL) / Concentration (mg/mL)", a label check with
2/2 edited, `all_fit: true`, `content_preserved: true`. **EXAMPLE ONLY** — synthetic, not an
official case.

## Files

```
SKILL.md
scripts/run_case.py    case → labels → edit → verify → report
scripts/case_io.py     case, label table, glossary, language, font requirement
scripts/text_layout.py language version, wrapping, font-size ladder, fit/overflow
scripts/edit_image.py  raster: background/text colour, erase boxes, draw wrapped text
scripts/edit_svg.py    SVG: replace target <text>, tspan lines, element counts
references/label-rules.md, layout-rules.md, failure-modes.md
templates/labels.schema.json, labels.example.json, label-check-template.md
examples/demo-input, examples/demo-output   synthetic example (EXAMPLE ONLY)
```
