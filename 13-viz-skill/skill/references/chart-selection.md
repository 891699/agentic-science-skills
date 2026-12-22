# Chart selection rules

The rules are deliberately simple and auditable. Each chart decision records the reason and
the alternatives that were rejected.

## Decision table

| data structure | question | chart | why not the usual alternative |
|---|---|---|---|
| categorical group (2–12 levels) + numeric outcome | do the groups differ? | box + strip: box Q1–median–Q3, whiskers 1.5×IQR, every observation as a point | a bar of means hides spread and n; a pie is only for parts of one whole; a line implies an order |
| numeric target + numeric predictors | association / prediction | scatter with OLS line + forest plot of coefficients with 95% CI | a bar of coefficients cannot show uncertainty; connecting scatter points invents a trend between unordered observations |
| ≥3 numeric columns | pairwise association | correlation heatmap, scale fixed to [−1, 1], r printed in each cell | one scatter per pair is more panels than a reader compares; a colour-only cell fails in grayscale |
| date column + numeric | trend over time | line, formatted date axis | a bar per date hides continuity and order |
| paired columns | change within a unit | slope plot per pair + group means | two independent bars drop the within-unit pairing |
| one numeric column | distribution shape | histogram + density line | a single box hides bimodality and skew |
| categorical composition (≤6 parts) | shares | stacked bar with counts | pie charts are hard to compare and fail in grayscale |

## Encoding rules

- Position on a common axis is the primary encoding; colour is secondary and always
  redundant with position, a label or a printed number.
- Area and angle are not used to encode magnitude (no bubbles sized by a value, no pies).
- A bar chart must start at 0; the box plot and the histogram show the full range.
- A log axis is only used when the spacing is multiplicative and the tick labels say so.
- Colour scale for correlations is symmetric around zero and fixed (never auto-scaled per panel).

## What the checker verifies

- the plotted group means and n equal the values recomputed from the raw table;
- heatmap cells equal recomputed Pearson r;
- the export exists at 300 dpi and in a vector format;
- captions define n and the encoding and name the source file;
- no pie chart for unordered categories.


## Round 2 additions

- **categorical outcome × categorical group** → grouped bar of category counts (counts
  printed, n per group, chi-square; Fisher exact for 2×2 with expected cell < 5). Rejected:
  pie (group sizes differ), box plot (needs numeric outcome).
- **2–4 numeric outcomes in a group design** → additionally a multi-panel box + strip figure
  with panel letters A–D (one y label + unit per panel, its test p in the panel title); the
  per-outcome figures remain available.
- **significance brackets** after a significant omnibus test: pairwise Welch t with Holm
  correction, drawn only for p_holm < 0.05 with * / ** / *** and the p value when not < 0.001;
  the caption lists each pair and its p_holm.
