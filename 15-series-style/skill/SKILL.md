---
name: figure-series-style-skill
description: Unify a series of scientific figures to one style kit (palette, fonts, font sizes, stroke widths, icon style) while keeping the original scientific content intact. Restyles existing SVG figures by rewriting only their style attributes, builds added or replaced figures from a JSON figure spec with the same style kit, records the reusable asset-to-figure mapping and style configuration, and validates that the series is consistent and that nothing in the source figures was changed. Use when a case provides several related figures (or one figure to add/replace) with object descriptions, available assets and style requirements, and asks for a visually consistent series.
---

# Figure series: asset reuse and style consistency

A paper's figure series falls apart when each panel was drawn with its own colours and fonts.
This skill fixes that deterministically: it derives one style kit, **restyles existing SVG
figures without touching their content**, builds any added/replaced figure from a spec with
the same kit, records the asset mapping and style configuration for reuse, and validates both
consistency and content preservation.

## When to use it

Use it when the input contains a set of figures (SVG/PNG) and asks for 统一风格 / series
consistency / 素材复用 / 新增或替换图稿, or provides object descriptions, assets and style
requirements. It does **not** invent scientific content, does not re-layout a figure's
geometry, and is not a plotting skill for measurement data (use a data-visualization skill
for charts).

## Run it

```bash
python3 /skills/weekly-skill/scripts/run_case.py --input /input --out /app/output
```

Outputs land under `--out`: `figures/` (unified SVGs, plus PNG when a rasteriser is
available), `style.json`, `asset_map.json`, `validation.json`, `report.md`, `result.json`
(with `case_id` and every `output_contract` field mapped to an artifact).

## What it reads

| input | where | used for |
|---|---|---|
| existing figures | any `.svg` (not under `assets/`) | restyled into `figures/<name>.unified.svg` |
| assets / 素材 | `assets/` or any path with `asset`/`素材`, plus `.pdf` | listed in `asset_map.json` (hash, used-in), embedded in built figures |
| style requirements | `style*.json`, `palette*.json`, `theme*.json`, `style*.md`, `*风格*`, `*样式*`, `*要求*` | palette, font family, font sizes, stroke widths, text/background/edge colours |
| `figure_spec.json` | case root | added or replaced figures: nodes (boxes), edges (arrows), notes, optional raster images |
| `case.json`, `task.md` | case root | `case_id`, `output_contract`, explicit style (`case.json.style`) |

## Style resolution order

1. explicit requirements in `case.json` (`style` / `style_spec` / `requirements`);
2. style files found by name (`style.json`, `palette.json`, `theme.json`, `style.md`, …) —
   JSON shape `{"palette": [...], "font_family": [...], "font_sizes": {...},
   "stroke_widths": {...}, "text_color": "...", "background": "...", "edge_color": "..."}`;
   prose is also parsed for hex colours, font names, `12pt` sizes and `1.2px 线宽`;
3. the documented default (Okabe-Ito palette, Arial/Helvetica/DejaVu Sans, 12/10/9/8 pt,
   0.8/1.2/2.0 stroke).

The result is written to `style.json` with `source` saying where each part came from.

## Restyling an existing SVG (content preserved)

`restyle_svg.py` rewrites **only** style attributes — `font-family`, `font-size`, `fill`,
`stroke`, `stroke-width`, CSS inside `<style>` and `style=""` — mapping each value to the
nearest value in the kit:

- font family → the kit's first family; font size → nearest of the kit's size classes;
- stroke width → nearest class; colours → nearest palette colour, except text which becomes
  `text_color` (dark text) or stays white (light text on a coloured box) for contrast;
- geometry, text, element counts, `<image>` references and `viewBox` are untouched.

`validation.json` proves it: `preserved.ok` compares text, element counts and images of
source vs output; `style.ok` checks the output only uses kit fonts, sizes, strokes and
palette colours; `series_consistency` checks all figures share one font set and one palette.

## Adding or replacing a figure

Write `figure_spec.json` (see `templates/figure-spec.example.json`):

```json
{"figures": [{"name": "fig3_overview", "title": "Workflow", "width": 5.5, "height": 3.2,
  "nodes": [{"id": "a", "label": "Sample", "x": 0.08, "y": 0.62, "w": 0.25, "h": 0.18, "color": 0},
            {"id": "b", "label": "Measure", "x": 0.38, "y": 0.62, "w": 0.25, "h": 0.18, "color": 1}],
  "edges": [{"from": "a", "to": "b"}],
  "notes": [{"x": 0.05, "y": 0.05, "text": "n = 2"}]}]}
```

`build_spec.py` draws it with the same kit and writes **editable SVG** (text as text) and a
**300 dpi PNG**; arrows connect facing box edges, the axes auto-fit the content, node colours
cycle through the palette.

## Using an image-generation model (生图模型)

The harness may expose an image-generation tool. Use it only for an illustration/icon that is
not available as an asset, and always against the locked brief in
`references/image-model-brief.md`:

1. same palette hexes, flat vector scientific-illustration look, uniform thin outline, white
   background, no text/numbers/watermarks in the image;
2. same prompt template, size and seed for every asset in the series;
3. save each asset under `assets/` and record `prompt`, `seed`, `model`, `size`, `sha256`
   and the figures that use it in `asset_map.json`;
4. add all labels, arrows and numbers as vector text (never inside the generated image) so
   the figure stays editable and the text stays exact;
5. never let the generator alter the scientific content or the node counts of the figure.

If no image tool is available, draw the icon from the style kit (rounded box + text, see
`build_spec.py`) or reuse a provided asset; say so in `limits`.

## Outputs

| file | content |
|---|---|
| `figures/<name>.unified.svg` (+`.png` when a rasteriser exists) | restyled existing figures |
| `figures/<name>.svg` + `.png` | figures built from `figure_spec.json` |
| `style.json` | palette, fonts, sizes, strokes, colours, `source` |
| `asset_map.json` | asset → sha256 → figures that use it → role (reuse this when adding figures) |
| `validation.json` | per-figure `style`/`preserved` checks, `series_consistency`, overall `ok` |
| `report.md` | human report: input, style, processing, validation, limits |
| `result.json` | `case_id`, `status`, `results` (contract fields → artifacts), figures, style, validation, limits |
| `raw/`, `run.log` | byte-identical input snapshot, step log |

## Failure handling

| situation | behaviour |
|---|---|
| a figure is PNG/PDF, not SVG | restyle cannot run on it; recorded in `limits`, other figures still processed |
| no style file | default kit used, `style.source` says `default` |
| no SVG rasteriser (cairosvg/rsvg-convert/inkscape) | restyled SVGs are delivered, PNG preview omitted and listed in `limits` |
| figure_spec missing a node/edge target | that edge/box is skipped and logged; rest of the figure is drawn |
| `figure_spec.json` unreadable | recorded in `limits`; existing figures are still restyled |
| unknown colours in a source figure | mapped to the nearest palette colour and recorded in `changes.colour_mapping` |
| no figures at all | `status: failed` with a limit that says so |

## Policies

- **Content is never re-drawn** for existing figures: only style attributes change, and the
  text/element/image counts are compared before and after.
- **One kit for the whole series**: every figure is validated against the same `style.json`.
- **No invented science**: labels, node counts and text come from the input (or from the
  spec the case provides); the skill does not add or remove content.
- **Reusable by design**: `style.json` + `asset_map.json` + `figure_spec.json` are the
  reusable configuration; a new or replaced figure reuses them unchanged.

## Limits

- Restyle works on inline style attributes and `<style>` CSS; presentation attributes set via
  exotic CSS selectors or external stylesheets are not resolved;
- PNG/PDF figures cannot be restyled (no vector style attributes to rewrite);
- colour mapping is by nearest RGB, so a brand colour not in the palette is replaced;
- a rasteriser may be absent; the editable SVG is then the deliverable (PNG omitted and
  reported);
- the image-generation path needs an image tool provided by the runtime; the skill never calls
  a model itself.

## Minimal example

`examples/demo-input/` holds two synthetic SVGs drawn with different fonts/colours/stroke
widths, a style requirement (`style-requirements.json`), an asset (`assets/qc_badge.svg`), an
object description and `case.json`. Run:

```bash
python3 /skills/weekly-skill/scripts/run_case.py --input examples/demo-input --out examples/demo-output
```

It writes `figures/fig1_workflow.unified.svg` and `figures/fig2_workflow.unified.svg`
(same font, same size classes, same palette, stroke 2.0), `validation.json` with
`ok: true`, `style.json`, `asset_map.json` and `result.json`. **EXAMPLE ONLY** — synthetic,
not an official case. `examples/demo-input/figure-spec` variant shows the add/replace path.

## Files

```
SKILL.md
scripts/run_case.py      discover → style kit → restyle / build → validate → report
scripts/stylekit.py      palette/fonts/sizes/strokes, load and merge style requirements
scripts/restyle_svg.py   rewrite only style attributes, keep content; rasterise if possible
scripts/build_spec.py    draw an added/replaced figure from figure_spec.json
scripts/validate_style.py style conformance, content preservation, series consistency
references/style-rules.md, image-model-brief.md, consistency-checklist.md
templates/style.schema.json, figure-spec.example.json, asset-map.schema.json
examples/demo-input, examples/demo-output   synthetic example (EXAMPLE ONLY)
```
