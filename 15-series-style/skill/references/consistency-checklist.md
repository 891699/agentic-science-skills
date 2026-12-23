# Consistency checklist

Run through this when a figure is added or replaced.

## Style

- [ ] `style.json` exists and its `source` is right (explicit requirement / style file / default)
- [ ] every figure uses the same `font_family[0]`
- [ ] font sizes are from `font_sizes` (12 / 10 / 9 / 8 pt or the case's own set)
- [ ] stroke widths are from `stroke_widths` (0.8 / 1.2 / 2.0)
- [ ] fills/strokes are palette colours (or the neutral text/background/edge colours)
- [ ] node boxes share the corner treatment; arrows share one arrowhead style

## Content preservation (existing figures)

- [ ] text list of source == text list of output (same words, same order)
- [ ] element counts per tag identical (rect / circle / line / path / text / image)
- [ ] number of `<image>` elements identical
- [ ] `viewBox`, `width`, `height` unchanged
- [ ] no label removed, none invented

## Series

- [ ] `series_consistency.ok` is true (one font set, palette share 1.0)
- [ ] the same object is drawn the same way in every figure (same asset or same recipe)
- [ ] added figure uses the same kit and is listed in `asset_map.json`

## Export

- [ ] editable SVG for every figure
- [ ] PNG preview at 300 dpi if a rasteriser is available (otherwise recorded in `limits`)
- [ ] SVG text kept as text (`<text>`), not converted to paths

## Records

- [ ] `result.json` has `case_id` and all `output_contract` fields mapped
- [ ] `asset_map.json` has sha256 and `used_in` for every asset
- [ ] `limits` lists anything that could not be done (PNG, rasteriser, unsupported input)


## Round 2 checklist additions

- every unified figure has a PNG preview (300 dpi) and `validation.json` records the
  rasteriser and `png_previews`;
- `restyle_diff.json` lists only style attributes and `geometry_changed` is false; the
  structure hash of source vs output matches (`structure_preserved`);
- raster figures are palette-mapped (`palette_share` ≈ 1.0) and reported as raster in
  `result.json.figures`;
- `<image href>` references to assets are attributed in `asset_map.json.used_in`, as are
  image nodes of built figures;
- reference figures are excluded from the outputs and their style parts are recorded in
  `style.inferred`;
- `figures/series_preview.png` shows the whole series side by side.
