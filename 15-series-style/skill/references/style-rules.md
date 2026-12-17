# Style rules

## What "the same style" means here

A series is consistent when every figure:

1. uses one font family (first entry of `font_family`);
2. uses font sizes from the kit's set (title / label / tick / small);
3. uses stroke widths from the kit's set (thin / normal / thick);
4. uses only palette colours for fills and strokes, plus the neutral text / background /
   edge colours;
5. keeps the same element conventions: rounded node boxes, same corner treatment, arrows
   with one arrowhead style, labels centred.

The checker tests 1–4 mechanically (`validation.json → style`); 5 is documented in `style.json`
and applied by `build_spec.py`.

## Resolution order

`case.json.style` → style files (`style*.json|md`, `palette*.json`, `theme*`) → default
(Okabe-Ito palette; Arial/Helvetica/DejaVu Sans; 12/10/9/8 pt; 0.8/1.2/2.0).

Prose style files are scanned for `#rrggbb` colours, known font names, `12pt`/`12px` sizes and
`1.2px 线宽` patterns.

## Restyle mapping

| source attribute | mapped to |
|---|---|
| `font-family` | `font_family[0]` |
| `font-size` | nearest of `font_sizes` values |
| `stroke-width` | nearest of `stroke_widths` values |
| `fill` (shape) | nearest palette colour |
| `stroke` | nearest palette colour (or the kit's `edge_color` when the source is near-neutral dark) |
| `fill` (text) | `text_color` for dark text; stays white for light text on a coloured box |

Every mapping is counted in `changes.colour_mapping` / `changes.size_mapping` so it can be
reviewed, and `validation.json → preserved` proves text, element counts, images and
`viewBox` did not change.

## Default palette (Okabe-Ito)

`#0072B2 #E69F00 #009E73 #CC79A7 #56B4E9 #D55E00 #F0E442 #999999` — distinguishable for
colour-vision deficiency and separable in grayscale by luminance order mostly (blue vs
orange differ strongly; text carries the label anyway).
