# Consistency and export audit

`audit_layout.py` answers "is the series of slides uniformly laid out, and does the export
match the source?".

## Per slide

| check | how |
|---|---|
| title is a template placeholder | `slide.shapes.title.is_placeholder` |
| free text boxes | shapes with text that are not placeholders (should be 0) |
| title size on ladder | from paragraph/run font size (explicit set by the adapter) |
| body size on ladder | same, from the first body paragraph |
| footer / slide number present | placeholder kinds FOOTER / SLIDE_NUMBER when the template defines them |
| shapes inside the slide | bounding boxes within the slide with a 0.2 in margin |
| picture aspect ratio | `shape.width/shape.height` vs `shape.image.size` ratio (tolerance 3 %) |
| layout belongs to the template | layout name in the template's layout names |

## Series level

`title_sizes` and `body_sizes` sets across all slides; `ok` is false when any slide has a
problem (missing placeholder, size off the ladder, footer missing, shape outside, stretched
picture, layout not in the template).

## Export agreement (when `render/deck.pdf` exists)

- page count == slide count;
- page size == slide size (pt, ±2 pt);
- every slide title (first 40 characters, whitespace-normalised) appears in the text
  extracted from its PDF page;
- the set of fonts used in the PDF is listed (`pdf_fonts`).

Without a renderer the audit reports `render_audit.checked = false` and the validation
record carries the reason in `limits` — no claim of a render is made.

## Where to look

`layout_audit.json` (per-slide details, problems, render audit), `validation.json` (template
audit, overflow, evidence, numbers, notes), `layout_report.json` (which layout and sizes the
adapter chose and why), `evidence_map.json` (evidence per slide).


## Round 2 checks

- title placeholder geometry (left/top/width/height) identical across slides that share a
  layout;
- slide-number text equals the slide index; footer/slide-number placeholders present when
  the template defines them;
- caption and table counts per slide;
- theme text/background contrast ratio (WCAG) reported; flagged below 3.0;
- font resolution and explicit run fonts listed per slide (`explicit_fonts`);
- when a render exists, page count, page size, titles-in-PDF and PDF fonts are checked as
  before; the overflow estimate uses the deck theme font.


## Round 3 checks

- picture aspect uses the **visible** image area when the picture is cropped (`fit: cover`):
  `source_aspect = image_w*(1-crop_left-crop_right) / (image_h*(1-crop_top-crop_bottom))`;
- chart count per slide (native charts), decoration shape list per slide, and any overlap
  between an added non-placeholder shape and a layout/master decoration (> 0.05 in²);
- caption prefixes count Figure / Fig. / Chart / Table / 图 / 表.
