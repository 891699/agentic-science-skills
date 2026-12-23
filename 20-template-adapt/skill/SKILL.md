---
name: template-adapt-deck
description: Fit academic slide content into a specified PPTX template and audit the result. Profiles the template (slide size, layouts, placeholders and their geometry, theme major/minor fonts and colour scheme, footer/slide-number placeholders), maps each slide's role to the matching layout, fills the template's own placeholders with content fitted by a title/body font-size ladder, places figures inside the content area with the aspect ratio kept (multi-figure slides split the area), clones the layout's footer and slide-number placeholders onto every slide, and then audits batch consistency (placeholders, title/body size ladders, footer/number presence, shapes inside the slide, picture aspect) plus export/PPTX agreement when LibreOffice is available. Use when a case gives a paper or slide content plus a target template (or a starting deck to re-template) and asks for template application, format adaptation, uniform layout, 模板套用/格式适配.
---

# Adapt content to a slide template

Content comes from a slide plan (or a starting deck), every visual rule comes from the
template: slide size, layouts, placeholders, theme fonts and colours. The deck is filled
into the template's own placeholders, long text is fitted by a size ladder instead of being
squeezed, figures keep their aspect ratio, and the result is audited for batch consistency.

## Run it

```bash
python3 /skills/weekly-skill/scripts/run_case.py --input /input --out /app/output
```

Chain (each script also usable on its own):

```bash
python3 scripts/extract_paper.py paper.pdf out/            # paper.json / paper.md
python3 scripts/template_profile.py template.pptx out/      # template_profile.json
python3 scripts/deck_to_plan.py starting_deck.pptx out/     # slide_plan.json (text + notes)
python3 scripts/adapt_template.py slide_plan.json template.pptx out/template_profile.json out/
python3 scripts/verify_deck.py out/deck.pptx out/paper.json slide_plan.json out/ --template template.pptx
python3 scripts/audit_layout.py out/deck.pptx template.pptx out/ --profile out/template_profile.json
```

`run_case.py` discovers the paper (prefers PDF), the template (name contains template/模板,
or the only pptx), a `slide_plan.json` or a starting deck, and runs the chain, writing
`deck.pptx`, `template_profile.json`, `layout_report.json`, `validation.json`,
`layout_audit.json`, `evidence_map.json`, `report.md` and `result.json`.

## Template profile

`template_profile.json`: slide size in inches; every layout with its placeholders
(`idx`, type, name, left/top/width/height in inches); theme `major`/`minor` fonts (latin,
ea, cs); colour scheme (`dk1`, `lt1`, `accent1`…); roles found — `title` layouts, `content`
layouts, `section` layouts, `picture` layouts, and which layouts carry footer or slide-number
placeholders.

## Adaptation rules (`layout_report.json` records each decision)

1. **Role → layout**: slide 1 → title layout (title + subtitle placeholders); `role:
   "section"` → section-header layout if present; otherwise a title-and-content layout; a
   `layout` name given in the plan is honoured when it exists in the template. A slide with
   `columns` prefers the template's two-content layout (the first layout whose name contains
   "title" and that has two or more content placeholders).
2. **Fonts (latin / east-asian pairing)**: the template's theme major/minor faces are read;
   a face installed on this machine is inherited unchanged. A missing face is replaced by an
   installed fallback, marked in `font_resolution` (`requested`, `resolved`, `available`,
   `requested_installed`, `file`), and set explicitly on the runs so the renderer does not
   silently substitute something else. Runs containing CJK characters get a usable CJK face
   (`a:ea`, e.g. Noto Sans SC / Microsoft YaHei / SimHei / WenQuanYi) when one is available.
   Text fitting measures mixed Latin/CJK text per character with the latin and ea metrics.
3. **Placeholders + fallback**: title → title placeholder, subtitle → subtitle placeholder,
   bullets → body/object placeholder. When the chosen layout lacks that placeholder the text
   is written into a text box inside the safe area (title 0.4 in margins, body 0.5 in) and
   recorded under `fallbacks` (`placeholder`, `kind`, `box`, `font_pt`); the same rule applies
   to subtitles on content layouts.
   **Decorations**: non-placeholder shapes on the layout and its master (logo, band, rule —
   anything smaller than 60 % of the slide) are collected as `reserved`; the safe area is
   shrunk away from full-width top/bottom bands and full-height left/right strips, so fallback
   text boxes do not cover them. The audit re-checks overlaps.
4. **Size ladder & overflow policy**: titles 40→20 pt, bodies 28→16 pt (table 18→10 pt). The
   largest size whose measured wrapped height fits the placeholder is used. When the body
   still does not fit at the floor, the bullets are **split onto a continuation slide**
   (same layout, title `… (cont.)`, same notes/evidence) — the ladder never shrinks below
   the floor; a single bullet that still does not fit is flagged `overflow`.
   `slide_plan.effective.json` is the resulting slide sequence (including continuations) and
   is what verification uses.
5. **Figures**: inside the content placeholder geometry (narrowed to 46 % when bullets are
   present), several figures split the area with a 0.12 in gap, the aspect ratio is kept
   (no stretching), optional `crop`. A figure with `fit: "cover"` fills the container and is
   centre-cropped (the visible aspect equals the container; the crop amounts are recorded);
   the default is `contain`. **Captions**: a figure with `label` and/or `caption` gets a
   caption box right under the picture (`Figure 1. caption`, 11→9 pt, aligned centre; the
   box is 0.34 in high, or 0.52 in for captions longer than 48 characters); the labels are
   collected in `figure_numbers`. An unsupported or missing image is caught per figure and
   recorded (`missing` / `error`), the rest of the slide still builds.
6. **Tables**: `table: {columns, rows, label, caption}` → a native PowerPoint table in the
   content area (or the table/picture placeholder geometry when present), header row bold,
   font fitted from the table ladder, optional caption box under the table.
7. **Native charts** (editable, theme-coloured): `chart` in the plan —
   `{type: bar | column | bar_horizontal | line | pie | doughnut | scatter, categories: [...],
   series: [{name, values}] (scatter: {name, x, values} or top-level x), title, x_title,
   y_title, legend, data_labels, number_format, gap_width, label, caption, font_pt}`.
   The chart is built with python-pptx as a real chart object; series take the template's
   theme accents (`accent1…accent6`) in order, series 0 is used point-by-point for pie /
   doughnut; the legend is on the bottom and outside the plot area, only when there are
   several series (or for pie/doughnut) unless `legend` says otherwise; category/value axis
   titles and tick-label sizes are set from `font_pt`; optional data labels honour
   `number_format`. With bullets the chart uses the right-hand area (46 % body, 54 % side);
   a figure and a chart share that side area 50/50; a table and a chart share it 50/50. The
   caption box sits under the chart; the label is collected in `chart_numbers`. An error is
   recorded per chart (`charts[].error`), the slide still builds.
8. **Two-column bullets**: `columns: [[bullets…], [bullets…]]` fills the layout's two
   content placeholders, each with its own size-ladder fit (`layout_report.records[].columns`).
   If the chosen layout has only one content placeholder, or the slide also carries side
   content (figure/table/chart), the two lists are merged into one list and the fallback is
   recorded (`columns` merged/skipped) — no bullet is dropped.
9. **Footer / slide number**: the layout's FOOTER and SLIDE_NUMBER placeholders are cloned
   into the slide (10 pt); the slide number text equals the slide index (the batch audit
   checks it).
10. **Notes**: written to the notes page when the plan has them; notes are not generated
    automatically.

## Audits

`verify_deck.py --template` → template audit: slide masters, all layouts and theme XML parts
byte-identical to the template; slide size equal; layouts used exist in the template; theme
fonts present on the machine; per-slide title/notes, overflow estimate (measured with the
deck's theme font), evidence resolution (page quotes / figure-table labels against
`paper.json`, quote matching normalising case, ligatures and line-break hyphenation),
numbers vs paper, render (LibreOffice → PDF → PNG) when available.

`audit_layout.py` → batch consistency and export agreement:

- every slide title is a template placeholder and its size is on the ladder;
- title/body size sets across slides;
- **title placeholder geometry identical across slides that share a layout**;
- free text boxes outside placeholders are counted per slide (fallback boxes from
  `layout_report.fallbacks` are legitimate and listed);
- footer / slide-number placeholders present when the template defines them and the slide
  number text equals the slide index;
- every shape inside the slide (0.2 in margin);
- pictures keep the source aspect ratio (the crop from `fit: cover` is accounted for);
  caption, table and **chart** counts per slide;
- **layout-decoration overlaps**: no added (non-placeholder) shape overlaps a non-placeholder
  layout/master shape; the decoration names are listed per slide;
- **theme text/background contrast ratio** (WCAG) reported and flagged below 3.0;
- when `render/deck.pdf` exists: page count == slide count, page size == slide size, each
  slide title appears in its PDF page text, PDF fonts listed.

## Outputs

`deck.pptx` · `slide_plan.effective.json` (final slide sequence after any continuation
splits) · `template_profile.json` · `layout_report.json` (role→layout, font resolution,
ladder choices, fallbacks, splits, figures/tables/captions, footer/number) ·
`layout_audit.json` · `validation.json` · `evidence_map.json` · `paper.json`/`paper.md` ·
`report.md` · `render/` (when rendered) · `result.json` (`case_id`, `output_contract`
mapping, inputs, deck, layout_report, limits). `layout_report.json` carries
`figure_numbers`, `chart_numbers`, and per slide `figures`, `tables`, `charts`, `columns`,
`decorations`, `fallbacks`; `layout_audit.json` adds `charts`, `decorations`,
`decoration_overlaps`, and crop-aware picture aspect.

## Failure handling

| situation | behaviour |
|---|---|
| no template | `limits` says so; nothing adapted |
| no content (no plan, no deck) | `limits` says so; extraction/profile only |
| template has no content placeholder | bullets go to a fallback text box in the safe area (`fallbacks`), reported, picture placed beside it |
| template has no subtitle placeholder | subtitle goes to a fallback text box on the title slide, reported |
| requested font not installed | an installed fallback is used and set explicitly on the runs; `font_resolution` records requested/resolved; validation reports the substitution |
| no CJK font available | CJK runs keep the theme face; the lack is visible in `font_resolution.cjk_available = false` and `limits` |
| text does not fit at the floor size | bullets are split onto a continuation slide; a single non-fitting bullet is flagged `overflow` |
| figure path missing | skipped and listed in `layout_report.figures` as `missing`; other figures still placed |
| unsupported image format | that figure is recorded with `error`, the slide still builds |
| table has no columns | recorded `table error`; the rest of the slide still builds |
| chart has no series/categories | recorded `charts[].error`; the rest of the slide still builds |
| unknown chart type | falls back to a clustered column chart and records the requested type |
| `columns` on a layout with fewer than two content placeholders, or with side content | the two lists are merged into one and the fallback is recorded; no bullet is dropped |
| a layout/master decoration overlaps the fallback area | the safe area is shrunk away from the band/strip; the audit still reports any remaining overlap |
| slide count > `max_slides` | excess dropped, `truncated` reported (splits count toward the limit) |
| LibreOffice absent | deck valid; no render; `limits` states it |
| evidence quote/number not found | validation failure (same checks as the paper-to-deck skill) |
| starting deck only | `deck_to_plan.py` converts text+notes; pictures need explicit paths (limit recorded) |
| master/layout/theme changed | validation failure naming the part |
| slide-number text ≠ slide index | layout-audit problem |

## Limits

- the size ladder is a font-metric **estimate** (greedy wrap), not a pixel render; CJK text
  is measured with an available ea font, otherwise with the latin face;
- fitting sets an explicit paragraph font size (size only — family/colour stay the theme's,
  except when a missing theme font is replaced by an explicit fallback face);
- automatic splitting adds slides; the deck never exceeds `max_slides` but the plan's
  original slide count may differ from the built count (see `slide_plan.effective.json`);
- captions are only added when the plan provides `label`/`caption`; they are not OCRed from
  the figure;
- the table font ladder is a height heuristic, not a cell-by-cell fit; the native chart
  supports bar/column/horizontal-bar/line/pie/doughnut/scatter only — no log axes, error
  bars, trend lines or secondary axes; chart data is taken from the plan as given (it is not
  recomputed or validated against the paper);
- `fit: "cover"` crops the image (centre crop) instead of stretching; the removed pixels are
  not shown, and the crop amounts are recorded per figure;
- decoration avoidance covers full-width top/bottom bands and full-height left/right strips;
  arbitrary floating decorations (e.g. a small logo in the middle of the content area) are
  not avoided automatically, only reported by the audit;
- `columns` handles bullets only; two-column figure/table/chart layouts are not modelled;
- picture placeholders of the template are used as geometry, not via `insert_picture` (so the
  picture is not auto-cropped to the frame);
- the contrast audit covers the theme's text/background pair, not every accent fill;
- fallback text boxes are plain text boxes (bullets via `buChar`): they do not inherit
  placeholder-level formatting beyond the theme;
- no translation, no content generation: text comes from the plan/starting deck;
- `duplicate`-style slide copying is not offered here (see the deck-editing skill).

## Minimal example

`examples/demo-input/` is **synthetic** (EXAMPLE ONLY): a 2-page paper PDF, the default
python-pptx template (11 layouts, footer and slide-number placeholders, theme font Calibri,
theme accents accent1–6), a 5-slide `slide_plan.json` with one figure **and one native bar
chart**. Run:

```bash
python3 ../submission/scripts/run_case.py --input examples/demo-input --out examples/demo-output
```

Results: `deck.pptx` (5 slides), titles fitted 32–40 pt, bodies 28 pt, figure 4.2×3.0 in with
aspect preserved and a "Figure 1" caption, **native chart** (2 series, categories 1 C/2 C/5 C,
axis titles, data labels, theme accent colours) with its caption, footer + slide number on
every slide, `validation.ok = true`, `layout_audit.ok = true` (contrast 21.0, slide numbers
match, charts=1, no decoration overlap), only `limits` entry: no LibreOffice → no render.

Edge cases exercised during development (`tools/edge_bold.py`): bar + scatter + doughnut
charts with captions (3 charts, alias chart_numbers), a "Two Content" slide with two bullet
columns, a cover-fit figure (no aspect-ratio problem reported), and a "Title Only" layout on
a template with a footer band (fallback text box stops above the band; decorations listed);
in every case `validation.ok = true` and `layout_audit.ok = true`.

## Files

```
SKILL.md
scripts/run_case.py       discovery + chain → result.json
scripts/template_profile.py  layouts/placeholders/theme/roles → template_profile.json
scripts/extract_paper.py  pages/sections/captions → paper.json/paper.md
scripts/deck_to_plan.py   starting deck → slide_plan.json (text + notes)
scripts/adapt_template.py role→layout, placeholders+fallback, decoration-aware safe area, font pairing, size ladder, split, figures/captions/cover, tables, native charts, two columns, footer/number, footer/number
scripts/verify_deck.py    template audit, overflow, evidence, numbers, notes, render
scripts/audit_layout.py   batch consistency + render/PPTX agreement
references/template-adaptation.md, size-ladder.md, consistency-audit.md, failure-modes.md
templates/slide_plan.schema.json, slide_plan.example.json, template-profile.schema.json
examples/demo-input, examples/demo-output (text only)
```
