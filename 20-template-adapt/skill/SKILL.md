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
   "section"` → section-header layout if present; otherwise a title-and-content layout;
   last-resort fallback is the template's second layout. If the slide plan's layout name
   exists in the template it is preferred.
2. **Placeholders**: title writes to the title placeholder, subtitle to the subtitle
   placeholder, bullets to the body/object placeholder. Nothing is written into free text
   boxes; content missing a matching placeholder is reported (`subtitle_ignored`, …).
3. **Size ladder**: title sizes 40 → 20 pt, body 28 → 16 pt. The largest size whose measured
   wrapped height fits the placeholder is used (font metrics from the theme's major latin
   font, fallback DejaVu Sans; 0.1 in text insets). If even the floor does not fit, the floor
   size is used and the slide is flagged `overflow` in `layout_report.json` and by
   `verify_deck.py`.
4. **Figures**: images are placed with `add_picture` inside the content placeholder's
   geometry — the placeholder is narrowed to 46 % when bullets are also present, otherwise
   the whole content area is used. Several figures split the area horizontally with a 0.12 in
   gap. Height never exceeds the box and the aspect ratio is checked after placement (no
   stretching); optional `crop` is applied as fractions.
5. **Footer / slide number**: when the chosen layout has footer or slide-number
   placeholders, they are cloned into the slide (footer text from `deck.footer` or the
   placeholder's own text; slide number = page index). Placeholders are cloned with a fresh
   shape id and 10 pt text.
6. **Notes**: written to the notes page when the plan has them.
7. `deck.max_slides` is enforced; excess slides are reported as `truncated`.

## Audits

`verify_deck.py --template` → template audit: slide masters, all layouts and theme XML parts
byte-identical to the template; slide size equal; layouts used exist in the template; theme
fonts present on the machine; per-slide title/notes, overflow estimate, evidence resolution
(page quotes / figure-table labels vs `paper.json`), numbers vs paper, render if LibreOffice.

`audit_layout.py` → batch consistency and export agreement:
title is a template placeholder and its size is on the ladder; title/body size sets; free
text boxes outside placeholders (should be 0); footer and slide-number placeholders present
on every slide when the template defines them; every shape inside the slide (0.2 in margin);
pictures keep the source aspect ratio; when `render/deck.pdf` exists: page count == slide
count, page size == slide size, each slide title appears in its PDF page text, PDF fonts
listed.

## Outputs

`deck.pptx` · `template_profile.json` · `layout_report.json` · `layout_audit.json` ·
`validation.json` · `evidence_map.json` · `paper.json`/`paper.md` · `report.md` · `render/`
(when rendered) · `result.json` (`case_id`, `output_contract` mapping, inputs, deck,
limits).

## Failure handling

| situation | behaviour |
|---|---|
| no template | `limits` says so; nothing adapted |
| no content (no plan, no deck) | `limits` says so; extraction/profile only |
| template has no content placeholder | body bullets cannot be written; reported (`holders` empty), picture placed in fallback safe area |
| text does not fit at the floor size | floor size used, slide flagged `overflow` in layout_report and validation |
| figure path missing | skipped and listed in `layout_report.figures` as `missing` |
| missing theme font | validation failure names it |
| slide count > `max_slides` | excess dropped, `truncated` reported |
| LibreOffice absent | deck valid; no render; `limits` states it |
| evidence quote/number not found | validation failure (same checks as the paper-to-deck skill) |
| starting deck only | `deck_to_plan.py` converts text+notes; pictures need explicit paths (limit recorded) |
| master/layout/theme changed | validation failure naming the part |

## Limits

- the size ladder is a font-metric **estimate** (greedy word wrap), not a pixel render;
- fitting sets an explicit paragraph font size (size only — family/colour stay the theme's);
- picture placeholders of the template are used as geometry, not via `insert_picture` (so the
  picture is not auto-cropped to the frame);
- `duplicate`-style slide copying is not offered here (see the deck-editing skill);
- CJK theme east-asian fonts are profiled but the fitting estimate uses the latin font;
- no translation, no content generation: text comes from the plan/starting deck.

## Minimal example

`examples/demo-input/` is **synthetic** (EXAMPLE ONLY): a 2-page paper PDF, the default
python-pptx template (11 layouts, footer and slide-number placeholders, theme font Calibri),
a 5-slide `slide_plan.json` with one figure. Run:

```bash
python3 ../submission/scripts/run_case.py --input examples/demo-input --out examples/demo-output
```

Results: `deck.pptx` (5 slides: Title Slide + 4 × Title and Content), titles fitted 32–40 pt,
bodies 28 pt, figure 4.76×3.05 in with aspect preserved, footer + slide number on every
slide, `validation.ok = true`, `layout_audit.ok = true` (title sizes {32, 40}, body sizes
{28, 20}, no free text boxes, no shapes outside the slide), only `limits` entry: no
LibreOffice → no render. A two-figure plan splits the content area (2.32 × 1.48 in each in
the test).

## Files

```
SKILL.md
scripts/run_case.py       discovery + chain → result.json
scripts/template_profile.py  layouts/placeholders/theme/roles → template_profile.json
scripts/extract_paper.py  pages/sections/captions → paper.json/paper.md
scripts/deck_to_plan.py   starting deck → slide_plan.json (text + notes)
scripts/adapt_template.py role→layout, placeholders, size ladder, figures, footer/number
scripts/verify_deck.py    template audit, overflow, evidence, numbers, notes, render
scripts/audit_layout.py   batch consistency + render/PPTX agreement
references/template-adaptation.md, size-ladder.md, consistency-audit.md, failure-modes.md
templates/slide_plan.schema.json, slide_plan.example.json, template-profile.schema.json
examples/demo-input, examples/demo-output (text only)
```
