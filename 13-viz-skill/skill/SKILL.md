---
name: viz-skill
description: Turn a research table into publication-ready figures — choose the chart type from the data structure and the question, draw it with colourblind- and grayscale-safe encoding, annotate axes/units/legend/sample size/statistics, export PNG at 300 dpi plus vector PDF and SVG, and write a self-contained caption. Use when a case provides a dataset (CSV/TSV/Excel/JSON/SQLite) and asks for figures, plots, charts, or visualization of groups, distributions, correlations or trends. Does not do image post-processing or paper writing.
---

# Scientific data visualization

From a table to a figure that can go into a submission: pick the chart that fits the data and
the question, encode it so it stays readable in grayscale and for colour-blind readers, label
every element (unit, n, test, error bar / box definition, colour scale), export in vector and
300 dpi raster form, and write a caption that can be read without the main text.

## When to use it

Use it whenever the input has a data table (`.csv`, `.tsv`, `.xlsx`, `.json`, `.db`,
`.sqlite`) and the task asks for 图 / 图表 / 可视化 / figure / plot / chart, or for a group
comparison, distribution, correlation, trend or composition to be shown graphically. Not for
statistical modelling beyond what the annotations need, not for paper writing, not for image
retouching.

## Run it

```bash
python3 /skills/weekly-skill/scripts/run_case.py --input /input --out /app/output
```

`run_case.py` prints one line per step to stderr. Read `result.json`: it holds `status`, the
figure list, the figure spec (chart choice + rejected alternatives), and the self-check.

## What it reads

| input | how it is found | used for |
|---|---|---|
| data table | `.csv/.tsv/.txt/.xlsx/.json` or SQLite `.db/.sqlite` | the observations (largest table wins) |
| dictionary | name contains `dict`, `codebook`, `schema`, `数据字典`, `变量` | units (axis labels) and declared column types |
| rules | name contains `rule`, `spec`, `plan`, `分析`, or JSON with `group` / `target` | `group`, `target`, `outcomes`, `pairs`, `alpha` |
| workorder / task.md | markdown in the input directory | scanned for `分组:`, `目标:`, `配对`, size hints |
| case.json | name | `case_id`, `output_contract` field names |

## Chart selection (and what was rejected)

| data + question | chart | rejected, with reason |
|---|---|---|
| categorical group, numeric outcome | **box + strip** (box = Q1–median–Q3, whiskers 1.5×IQR, points = observations) | mean-only bar hides spread and n; pie is not a composition; line implies an order the levels do not have |
| numeric target, numeric predictors | **scatter + OLS line** and **coefficient plot with 95% CI** | bar of coefficients cannot show uncertainty; a line through unordered points invents a trend |
| several numeric columns | **correlation heatmap** (fixed −1…1 colour scale, numbers in cells) | one scatter per pair is more panels than a reader compares; colour-only cells fail in grayscale |
| date column + numeric | **line with formatted time axis** | bar per date hides continuity and order |
| paired observations | **paired slope plot** | two independent bars drop the pairing |
| one numeric column | **histogram + density line** | a single box hides bimodality and skew |

The choice, its reason and the rejected alternatives are written to `figure_spec.json`.

## What it draws and annotates

- x and y labels with **units** taken from the dictionary; n printed under each group label;
- omnibus test name, p and Holm-adjusted p in the panel title (box design), R², r and n for
  scatter, coefficient CIs for the forest plot, r values in heatmap cells;
- Okabe–Ito palette, colour-vision-deficiency safe, with **redundant encoding** (position,
  label, printed numbers, distinct markers) so the plot stays readable in grayscale;
- single-column width 3.5 in, smallest text 7 pt, boxes/points not overlapping;
- **export**: PNG 300 dpi, PDF with embedded TrueType text (`pdf.fonttype = 42`), SVG.

## Outputs (under `--out`)

| file | content |
|---|---|
| `result.json` | `case_id`, `status`, `results` (contract fields → artifacts), `figures` (each with files + caption), `figure_spec`, `self_check`, `data_profile`, `limits`, `sources`, `environment` |
| `figures/*.png/.pdf/.svg` | one triple per figure (300 dpi raster + two vector formats) |
| `caption.md` | self-contained caption per figure: what is plotted, n per group, box/whisker or error-bar definition, test + p, units, source file |
| `mapping.csv` | visual element → data field → transformation → notes (x axis, y axis, box, points, colour, title p) |
| `figure_spec.json` | chosen chart, reason, rejected alternatives, palette, style, design |
| `report.md` | readable report: input, design, chart choice, figure list, captions, export spec, self-check, limits |
| `self_check.json` | every consistency check with its result |
| `data_profile.json` | missing, duplicates, outliers, types, dictionary entries |
| `cleaned.csv` | the table actually plotted (exact duplicates removed only when an id column exists) |
| `environment.json`, `code_snapshot.py`, `run.log`, `raw/` | versions, seed, script manifest, log, byte-identical input snapshot |

## Self-check (the numbers on the figure come from the data)

1. every plotted group's **n and mean** are recomputed from the raw table and compared
   (`plotted_values:*`); heatmap cells are recomputed from `pearson`; histogram n is recounted;
2. each export exists and is non-empty, PNG dpi = 300, a vector format is present;
3. smallest font ≥ 7 pt, single-column width = 3.5 in;
4. grayscale readability: palette luminance pairs are reported; when the chart also separates
   series by position/label/number (redundant encoding) a close pair is accepted **with the
   note**, not hidden;
5. the caption states n, defines the encoding (box/whisker/colour/line), names the source file;
6. the chart is not a pie chart for unordered categories.

A failed check makes `status: partial` instead of shipping the figure as success.

## Policies and failure handling

- **No occluding points**: points are jittered within the box width with a fixed seed.
- **No truncated baseline on bars**: box plots and heatmaps are used instead; the y axis of a
  box plot covers the data range and the caption says what the box is.
- **Missing values are not imputed**; only non-missing values are drawn and the caption says
  so. IQR outliers are kept and drawn.
- **No CJK font in the environment**: Chinese labels are replaced by their ASCII part and a
  limit is recorded; units and English column names are unaffected.
- **matplotlib missing**: the skill still writes the choice, the captions and a limit saying
  figures were not drawn — it does not fail silently.
- A table with no numeric column cannot be plotted; the skill says so instead of drawing a
  meaningless figure.

## Limits

- No image post-processing, colour grading, or layout beyond the generated figure;
- no causal claims in titles or captions — they state the test, not a conclusion;
- at most 6 outcomes are drawn for a group design (one figure per outcome); the rest are
  listed in `figure_spec.json` as not drawn;
- a paired design needs `rules.pairs`; a date axis needs a date-like column;
- grey-scale safety relies on redundant encoding for box/histogram/heatmap designs.

## Minimal example

`examples/demo-input/` is a **synthetic** dataset (76 rows, 3 groups, 2 numeric outcomes with
a missing cell and one outlier, plus a duplicate row) with dictionary units
(`nmol/min`, `mg`) and rules. Run:

```bash
python3 /skills/weekly-skill/scripts/run_case.py --input examples/demo-input --out examples/demo-output
```

It selects **box + strip**, draws one figure per outcome (PNG+PDF+SVG), annotates ANOVA p and
Holm p, prints n per group, and writes captions. **EXAMPLE ONLY** — not an official case.

Validation during development (public datasets, same public reference values as the
statistics skill): Iris sepal-length ANOVA F(2,147) = 119.265 p = 1.7e-31 (plotted p matches),
Wine alcohol ANOVA F(2,175) = 135.078, Concrete OLS R² = 0.6155 with the coefficient plot.

## Files

```
SKILL.md
scripts/run_case.py        entry: discover → design → choose → draw → caption → self-check
scripts/chart_choice.py    chart rules, reasons, rejected alternatives
scripts/plotting.py        box+strip, scatter+fit, coefficient plot, heatmap, histogram,
                           paired slope, time line
scripts/statcore.py        tests and effect sizes used for the annotations
scripts/dataio.py          CSV/TSV/Excel/JSON/SQLite reading, typing, missing/sentinel handling
scripts/sidefiles.py       dictionary / rules / workorder discovery
scripts/style.py           palette, fonts, figure size, export settings
scripts/caption.py         self-contained captions
scripts/selfcheck.py       figure-vs-data and export consistency checks
references/chart-selection.md, export-spec.md, accessibility.md
templates/style.json, caption-template.md
examples/demo-input, examples/demo-output   synthetic example (EXAMPLE ONLY)
```
