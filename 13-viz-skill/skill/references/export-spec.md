# Export specification

## Formats

| format | setting | why |
|---|---|---|
| PNG | 300 dpi | raster submission backstop; text stays sharp at print size |
| PDF | TrueType text embedded (`pdf.fonttype = 42`, `ps.fonttype = 42`) | vector; fonts travel with the file and the text stays selectable |
| SVG | `svg.fonttype = "none"` | editable vector; text kept as text |

Each figure is written three times with the same stem, into `figures/`.

## Geometry

- Single-column figure: **3.5 in** wide (89 mm); height depends on the chart (2.6–2.7 in for
  one panel, 0.28 in per coefficient for the forest plot).
- Double-column width (7.0 in) is available in the theme and used by multi-panel layouts.
- Font sizes: base 8 pt, ticks/legend 7 pt, minimum 7 pt — no text below the minimum.
- Padding is tight (0.02 in) so the bounding box has no wasted white.

## Style

- Sans-serif (DejaVu Sans / Arial / Helvetica); CJK fonts (Noto Sans CJK SC, Microsoft YaHei,
  SimHei) are used only if installed, otherwise CJK characters are dropped from labels and a
  limit is recorded.
- Top and right spines removed; thin axes (0.6 pt); no grid by default; legend without frame.
- Line width 1.2 pt, markers 4 pt (scatter 8 pt² with alpha 0.55), boxes 0.8 pt.

## Verification

`self_check.json` records, per figure: the three files with byte sizes, PNG dpi, that a vector
format exists, the minimum font size, and the palette luminance pairs.


## Figure numbering manifest (round 2)

Every figure gets a number (`图 1`, `图 2`, …) recorded in `result.json.figures` and written to
`figure_index.json` with its files and caption; the caption heading uses the same number, so
the number on the figure, the caption and the manifest can be cross-checked. Export formats
are unchanged: PNG 300 dpi + PDF (TrueType text embedded, `pdf.fonttype = 42`) + SVG.
