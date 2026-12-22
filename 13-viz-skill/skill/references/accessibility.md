# Accessibility and readability

## Colour

Palette: Okabe–Ito (`#0072B2`, `#E69F00`, `#009E73`, `#CC79A7`, `#56B4E9`, `#D55E00`,
`#F0E442`, `#000000`) — the standard colour-vision-deficiency-safe set.

Grayscale: the skill computes the relative luminance of every palette entry and reports pairs
that are closer than 0.06. Two entries (orange/light-blue) are close in luminance, so colour
is never the only encoding:

- box design: groups sit at different x positions and carry their own labels and n;
- heatmap: every cell prints its r value; the colour scale is fixed to [−1, 1];
- scatter: one series;
- histogram: one series.

The check therefore records `redundant_encoding: true` and accepts the close pair **with the
note**, rather than claiming the palette is luminance-separated when it is not.

## Text

- smallest text ≥ 7 pt; axis labels 8 pt; titles 8.5 pt;
- x tick labels of a 3-level group are two lines (label + `n=…`), so n is visible without
  reading the caption;
- no rotated text except heatmap column names (45°) and date ticks (30°);
- unit in parentheses after the axis label when the dictionary gives one; when it does not,
  the caption says "单位未给出" instead of inventing one.

## Layout

- one panel per figure for the group design (more than four outcomes do not fit readably);
- coefficient plot height grows with the number of terms (0.28 in per term);
- top/right spines removed; y axis of a box plot covers the data range with a 12 % margin;
- points jittered within ±0.12 of the box centre with a fixed seed (20250101) so overlapping
  points stay countable and the layout is reproducible.


## Panel letters and brackets

Panel letters (A, B, …) are bold, placed at the top-left of each panel, and mapped to their
outcomes in the caption. Significance brackets use the same dark grey as whiskers, with the
numerical p value printed next to the stars (except for p < 0.001); the brackets never carry
meaning by colour alone. Category counts are printed on the bars, so the bar height is
redundantly encoded.
