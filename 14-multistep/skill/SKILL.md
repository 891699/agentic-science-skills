---
name: multistep-analysis-skill
description: Run a five-step research analysis chain end to end — import, clean, analyse, visualize, report — from raw tables (CSV/TSV/Excel/JSON/SQLite) to a report whose every number is traced to the field it came from. Each step writes artifacts and a checkpoint; a failed step marks the rest skipped instead of pretending the chain completed. Use when a case asks for a multi-step analysis with cleaning, statistics, figures and a written report, or for a reproducible analysis pipeline with named checkpoints. Never imputes missing values and never invents numbers.
---

# Multi-step analysis chain

One call takes a directory of raw material to a finished analysis: field mapping, cleaned
table, statistics with assumptions and effect sizes, publication figures, and a report whose
numbers come from a ledger that records the field behind each one.

```
import ──► clean ──► analyze ──► visualize ──► report
   │         │          │            │            │
field map  cleaned    tests +      figures +   report.md
+ raw      table +    descriptives captions   + numbers_ledger
snapshot   dup log    + assumptions            + report_check
```

## When to use it

Use it for a task that ends with a report built from data — 多步骤分析 / 分析流水线 / 数据到
报告 / multi-step analysis — where the inputs are one or more tables (`.csv`, `.tsv`, `.xlsx`,
`.json`, `.db`, `.sqlite`) plus optional dictionary, rules and a task file. Not for a single
ad-hoc statistic, not for writing-only tasks, not for causal inference.

## Run it

```bash
python3 /skills/weekly-skill/scripts/run_case.py --input /input --out /app/output

# rerun only what is missing or changed (steps with a matching checkpoint are skipped)
python3 /skills/weekly-skill/scripts/run_case.py --input /input --out /app/output --resume
```

Each step writes its artifacts under `--out`, records a checkpoint in `checkpoints/`, and logs
one line per step. `result.json` carries `status`, the step records, `report_check` and the
list of results.

## The five steps

| step | what it does | artifacts |
|---|---|---|
| **import** | find data/dictionary/rules/task; read the largest table (CSV/TSV/Excel/JSON/SQLite); type columns (numeric/categorical/binary/date, dictionary `type` overrides); copy inputs to `raw/` with sha256; write the field mapping | `field_mapping.csv`, `stage1_import.json`, `raw/` |
| **clean** | exact duplicate rows removed **only when an id column exists**; `NA`/`ND`/`-`/`-999` sentinels counted as missing; IQR outliers flagged; **no imputation** | `cleaned.csv`, `cleaning_report.json`, `data_profile.json` |
| **analyze** | design from rules/column names (`group`/`target`/`outcomes`/`pairs`); Shapiro + Levene decide t/ANOVA vs Mann-Whitney/Kruskal; effect size + CI; Holm correction; OLS for a numeric target with **diagnostics** (VIF, residual normality, Breusch–Pagan, leverage, Cook's distance); **categorical outcome × group** chi-square/Fisher tests; correlations | `analysis_plan.json`, `tests.json`, `tests.csv`, `assumptions.json`, `descriptives.csv` |
| **visualize** | chart choice with reason and rejected alternatives; box+strip (with **Holm pairwise brackets**) / scatter+fit / coefficient plot / heatmap / histogram / **multi-panel A–D** / **grouped count bars** for categorical outcomes; Okabe-Ito palette, 300 dpi PNG + PDF + SVG; self-contained captions; element→field mapping | `figures/*`, `caption.md`, `mapping.csv`, `figure_spec.json` |
| **report** | build the report **from a ledger**: every number is added with the field it came from and inserted by key (now including the categorical-outcome table and the regression-diagnostics numbers: `group_categorical.<outcome>.*`, `regression.diagnostics.*`); then the report is scanned again and any number not in the ledger is flagged | `report.md`, `numbers_ledger.csv/.json`, `report_check.json` |

## Numbers come from the ledger

The report is not typed from memory. `analysis.py` produces JSON; the report step adds each
value (`rows_after`, `p:activity`, `d:activity`, `coef:cement`, …) to a ledger with its source
path, places it with `ledger.text(key)`, and afterwards `ledger.verify` re-scans the report:
numbers that match a ledger entry (or the small allow-list of fixed constants such as 95 for
the CI level, 300 for the export dpi) pass; anything else is reported as **unsourced** and
makes the result `partial`. Captions written by the visualization step are registered in the
ledger from the same meta objects that produced the figures. New sources added in round 2:

- `group_categorical.<outcome>.p` / `.statistic` / `.cramers_v` for the categorical-outcome
  table and its summary sentence;
- `regression.diagnostics.vif.<predictor>`, `.residual_normality.p`, `.breusch_pagan.p`,
  `.cooks_distance.above_4_over_n` / `.threshold` for the diagnostics block;
- diagnostic warning sentences are registered with `add_from_text` so their numbers (5, 0.05,
  4, …) are traceable as well.

## Checkpoints and failure handling

- `checkpoints/<step>.json` stores the input signature and the step's output list. With
  `--resume`, a step whose signature matches and whose outputs still exist is reported as
  `cached` and not recomputed.
- A failed step is recorded with its traceback excerpt; later steps are marked `skipped` and
  the chain does not continue on half-built state. `status` becomes `partial` (or `failed`
  when the import step itself failed).
- An empty or unreadable table fails at import with a limit that says so; no table is
  invented.
- No dictionary/rules → types inferred (`source: inferred`), design from column names; the
  report says so.
- SQLite: read-only, largest table, declared column types recorded.
- matplotlib missing → the chain still produces the report, the chart choice and a limit
  saying figures were not drawn.

## Outputs (under `--out`)

`result.json` · `report.md` · `SUMMARY.md`（一页摘要）· `manifest.json`（文件清单 + sha256）· `sources_inventory.json`（数据文件与 SQLite 表清单）· `cleaned.csv` · `cleaning_report.json` · `field_mapping.csv` ·
`data_profile.json` · `analysis_plan.json` · `tests.json` / `tests.csv` ·
`assumptions.json` · `descriptives.csv` · `figures/*.png|pdf|svg` (per-outcome boxes, an
optional multi-panel overview and grouped count bars for categorical outcomes) ·
`caption.md` ·
`mapping.csv` · `figure_spec.json` · `numbers_ledger.csv` / `.json` · `report_check.json` ·
`steps.jsonl` · `checkpoints/*.json` · `raw/` · `run.log`.

`result.json` maps every `output_contract` field name to an artifact and also lists the
canonical names above. `tests.json` carries `tests`, `descriptives`, `assumptions`,
`group_categorical` and `regression_diagnostics`; `tests.csv` includes the categorical
outcome rows.

## After the run

1. Read `result.json`: `status` (`success` / `partial` / `failed`), `results` (artifact
   paths), `steps` (what ran, what was cached or skipped, any failure) and `report_check`.
2. Check `report_check.checked.unsourced_count`; if it is not 0 the report contains a
   number that is not in the ledger — say so instead of presenting the report as verified.
3. Present `SUMMARY.md` (one page) and point to `report.md` for the full text, `figures/`
   for the figures and `caption.md` for their captions.
4. Copy or point to `/app/output/result.json` (it already carries `case_id` and every
   `output_contract` field name mapped to its artifact).
5. If `status` is not `success`, report the failed step and `limits` verbatim; do not fill
   in what the chain could not compute.

## Multi-table and SQLite inputs

`sources_inventory.json` lists every data file with its row/column count, marks the main
table, and for a SQLite database lists every table with row counts. The analysis runs on
the largest table; other tables stay visible in the inventory so a reviewer sees what was
not used (a join is not guessed — state it as a limit if the task needs one).

## Policies

- **No imputation.** Missing values reduce the n of each analysis; they are reported.
- **No silent deletion.** IQR outliers are kept and reported; exact duplicates are removed
  only when the table has an id column, and the count is reported.
- **The method follows the data.** Shapiro and Levene decide the test; the rule and the
  assumption p-values are written next to each test.
- **Multiple comparisons are corrected** (Holm) whenever a design tests more than one
  comparison; raw and adjusted p are both reported.
- **Every comparison reports** the difference (with unit), the interval, the effect size with
  its interval, the statistic, df and exact p — never a lone p-value.
- **Observational data is not causal.** Correlations and regression coefficients are
  associations.

## Limits

- Up to 4 outcomes are drawn for a group design (the report lists the rest); 2–4 numeric
  outcomes with a primary test also produce a multi-panel A–D figure; categorical outcomes
  (2–8 levels, 2–12 levels accepted by the test) produce grouped count bars;
- regression diagnostics are approximations (VIF from auxiliary OLS R², Breusch-Pagan LM =
  n·R², Shapiro/D'Agostino on residuals, Cook's 4/n rule); they flag problems and do not
  replace robust SE or a model change;
- categorical-outcome tests use complete pairs, are reported separately from the Holm family
  of the numeric outcomes, and Fisher exact is used only for a sparse 2×2;
- paired designs need `rules.pairs`; a date axis needs a date-like column;
- no causal inference, no sample-size planning, no multiple imputation;
- the bootstrap CI for standardized effect sizes is a percentile interval with a fixed seed.
- figures are only produced when matplotlib is installed (the submission package itself is
  text-only; binary figures are runtime artifacts).

## Minimal example

`examples/demo-input/` is a **synthetic** case (76 rows, 3 groups, 2 numeric outcomes, a
missing cell, a sentinel, an outlier, a duplicate row) with dictionary units and rules. Run:

```bash
python3 /skills/weekly-skill/scripts/run_case.py --input examples/demo-input --out examples/demo-output
```

It runs the five steps, draws 3 figures (box + strip per outcome plus a 2-panel A/B
overview), and writes a report whose 63 numbers are all in `numbers_ledger.csv`
(`report_check: pass`). **EXAMPLE ONLY** — not an official case.

Round-2 validation: a group + categorical-outcome case produced the count bar figure, a
“分类结局” table and 0 unsourced numbers; the UCI Concrete regression produced the scatter +
coefficient figures, a “回归诊断” block (VIF 1.12–7.49, residual normality p = 0.002986,
Breusch-Pagan p = 9.205e-26, 79 observations above the 0.0039 threshold) and
`report_check: pass` with 149 ledger entries / 0 unsourced numbers.

Development validation on public datasets (statistics and figures use the same code as the
statistics/visualization skills): Iris sepal-length ANOVA F(2,147) = 119.265 p = 1.67e-31;
Wine alcohol ANOVA F(2,175) = 135.078; Concrete OLS R² = 0.6155, n = 1030 — all with
`report_check: pass` and 0 unsourced numbers.

## Files

```
SKILL.md
scripts/run_case.py     the five steps and result.json
scripts/pipeline.py     step runner, checkpoints, resume
scripts/ledger.py       number ledger, report scan
scripts/analysis.py     design choice, assumption checks, tests, regression + diagnostics,
                        categorical outcome × group tests
scripts/statcore.py     distributions, tests, effect sizes, CIs, OLS, Holm
scripts/dataio.py       CSV/TSV/Excel/JSON/SQLite reading, typing, missing parsing
scripts/sidefiles.py    dictionary / rules / workorder discovery
scripts/chart_choice.py chart rules with reasons and rejected alternatives
scripts/plotting.py     figure builders (box+strip with pairwise brackets, panel, bars, …)
scripts/style.py        palette, fonts, figure size, export settings
scripts/caption.py      self-contained captions (incl. bracket, panel and count-bar captions)
scripts/selfcheck.py    figure-vs-data consistency checks
scripts/textnorm.py     encoding detection and text normalisation
references/pipeline.md, numbers-ledger.md, failure-modes.md
templates/analysis-rules.json, report-outline.md
examples/demo-input, examples/demo-output   synthetic example (EXAMPLE ONLY)
```
