---
name: stats-analysis-skill
description: Choose and run the right statistics on a research table — descriptive statistics, assumption checks (normality, equal variance), two-group/multi-group/paired comparisons, correlation, OLS regression, effect sizes with confidence intervals, Holm multiple-comparison correction, and a plain-language interpretation that separates statistical significance from practical size. Use when a case provides a dataset (CSV/TSV/Excel/JSON/SQLite) and asks for group differences, associations, effect sizes, confidence intervals or a statistical result to report. Never invents numbers and never imputes missing values.
---

# Statistical analysis and result interpretation

Given a table and a question ("do the groups differ?", "how large is the effect?", "is X
associated with Y?"), this skill checks the assumptions first, picks a test that matches the
data and the design, reports the estimate **with** its interval and its effect size, corrects
for multiple comparisons, and says what the numbers do and do not support.

## When to use it

Use it whenever the input has a data table (`.csv`, `.tsv`, `.xlsx`, `.json`, `.db`,
`.sqlite`) and the task asks for any of: 描述统计 / descriptive statistics, 组间差异 / group
comparison, 相关 / correlation, 回归 / regression, 效应量 / effect size, 置信区间 /
confidence interval, 假设检验 / hypothesis test, 显著性 / significance, 结果解读 /
interpretation. Do not use it for data cleaning with no analysis (use a cleaning skill), for
causal inference from observational data, or for sample-size planning.

## Run it

```bash
python3 /skills/weekly-skill/scripts/run_case.py --input /input --out /app/output
```

`run_case.py` writes every artifact under `--out` and prints one line per step to stderr.
Read `result.json` first: it carries `status`, the analysis, `self_check` and the limits.

## What it reads

| input | how it is found | used for |
|---|---|---|
| data table | any `.csv/.tsv/.txt/.xlsx/.json` or SQLite `.db/.sqlite` | the observations; largest table wins |
| dictionary | name contains `dict`, `codebook`, `schema`, `数据字典`, `变量` | column description, declared `type` (overrides inference), unit |
| rules | name contains `rule`, `spec`, `plan`, `分析`, `规则`, or JSON with `group` | `group`, `target`, `outcomes`, `pairs`, `alpha` |
| workorder / task.md | markdown in the input directory | scanned for `分组:`, `目标:`, `α=0.05`, `配对` |
| case.json | name | `case_id`, `output_contract` field names |

SQLite: the skill opens the database read-only, reads the largest table with its declared
types, and records the query it used.

## What it does

1. **Typing** — numeric vs categorical vs binary vs id; a dictionary `type` overrides the
   inference; an integer code with very few distinct values (class 1/2/3) is treated as a label.
2. **Quality profile** — missing per column (including `NA`, `ND`, `-`, `-999` sentinels and
   non-numeric text in a numeric column), exact duplicate rows, IQR outliers and z>3 points.
   Missing values are never imputed; outliers are marked and kept.
3. **Design** — from `rules.group` / `rules.target` / column names:
   - `two-group`: a group column with 2 levels;
   - `multi-group`: a group column with 3+ levels;
   - `paired`: `rules.pairs = [[pre, post], ...]`;
   - `regression`: a numeric target and numeric predictors (OLS + correlations);
   - `correlation`: no group and no target, numeric pairs;
   - `descriptive`: fallback (means, SDs, intervals only).
4. **Assumptions first** — Shapiro-Wilk per group (D'Agostino K² above n=5000), Levene
   (Brown-Forsythe) for equal variance.
5. **Test choice** (written next to each test, with the rule that picked it):
   - two groups: Student t when normal + equal variance; Welch t when normal + unequal
     variance or when both groups are large; Mann-Whitney U when non-normal and a group has
     n<20;
   - 3+ groups: one-way ANOVA, or Kruskal-Wallis when non-normal and a group is small;
     a significant omnibus test triggers pairwise follow-up (Welch t), Holm-corrected;
   - paired: paired t and Wilcoxon signed-rank on the differences;
   - association: chi-square (and Fisher exact for a 2×2 with a cell <5);
   - correlation: Pearson **and** Spearman with Fisher-z interval;
   - regression: OLS with coefficient SE, t, p, 95% CI, R², adjusted R², overall F.
6. **Effect size + interval** — Cohen's d / Hedges' g (bootstrap percentile CI, fixed seed)
   for mean differences, rank-biserial r for Mann-Whitney, η² / ω² for ANOVA, ε² for
   Kruskal-Wallis, Cramér's V for chi-square, paired d for paired designs, r with CI for
   correlations.
7. **Multiple comparisons** — Holm correction across the family of tests in the design; both
   raw p and adjusted p are reported.
8. **Interpretation** — one paragraph per result: group means, difference and interval, test
   statistic and df, exact p, effect size with interval, size label, then the caveats.
9. **Self-check** — re-computes the descriptive numbers from the raw table, checks p-values
   are probabilities, intervals bracket their estimates, Holm ≥ raw p, and that each test's n
   matches the data. Figure files are checked to exist and every plotted group's n and mean
   are recomputed from the table. A failure makes `status: partial` instead of shipping the
   numbers.
10. **Figures (chart choice + caption + mapping)** — the chart is chosen from the data and the
    design (group → box + strip per outcome; regression → scatter + OLS line and coefficient
    plot with 95% CI; several numeric columns → correlation heatmap with r printed; paired
    → slope plot; otherwise histogram + density). Each figure is written as PNG 300 dpi +
    PDF + SVG, with a self-contained caption (n, box/whisker definition, test + p + effect
    size, units, source file), and `figure_spec.json` records the reason and the rejected
    alternatives (`mapping.csv` maps each visual element to its field). The Okabe-Ito palette
    with redundant encoding is used (readable in grayscale).
11. **Outlier sensitivity** — for each outcome whose IQR-flagged observations are reported,
    the primary test is recomputed with those observations treated as missing and the report
    states whether the conclusion changed (`sensitivity.json`). The main analysis keeps all
    observations; nothing is silently excluded.
12. **Missingness analysis** — per-column missing counts/rates, and per group for each
    outcome plus a chi-square test of whether missingness differs between groups
    (`missingness.json`). Reported so a differential dropout cannot hide.
13. **Regression diagnostics** — when OLS is fitted, `regression.diagnostics` records: VIF
    per predictor (R² of each predictor on the others; flag > 5), Shapiro/D'Agostino on the
    residuals, Breusch-Pagan (n·R² from regressing squared residuals on the predictors,
    chi-square with df = k), leverage (max, mean, count above 2k/n) and Cook's distance
    (max, count above 4/n, threshold). Warnings (VIF>5, non-normal residuals, unequal
    variance, observations above 4/n) are stated in the report and checked by the self-check.
14. **Categorical outcomes in a group design** — for every categorical column other than the
    group (2–12 levels) a chi-square test of the group × category table is added to
    `group_categorical` (Fisher exact for a sparse 2×2), written to `tests.csv`/`tests.json`
    and drawn as grouped count bars; the interpretation quotes Cramér's V.
15. **Significance marks and panels** — box panels carry **Holm-adjusted pairwise brackets**
    (post-hoc pairs with p_holm < 0.05: `*` < 0.05, `**` < 0.01, `***` < 0.001, p printed
    when ≥ 0.001); 2–4 numeric outcomes additionally produce a **multi-panel figure with
    panel letters A–D**; categorical outcomes get grouped count bars; captions define the
    brackets/panels/counts; figures are numbered sequentially.

## Outputs (under `--out`)

| file | content |
|---|---|
| `result.json` | `case_id`, `status`, `results` (contract field names → artifact), `analysis` (plan, descriptives, tests, assumptions, regression, correlations, outliers, interpretation), `limits`, `uncertainty`, `self_check`, `environment`, `run` |
| `report.md` | the human report: design, data quality, descriptive table, tests, interpretation, caveats, self-check |
| `descriptives.csv` | per variable: n, missing, mean, SD, median, Q1, Q3, min, max, skew, kurtosis, mean CI |
| `tests.csv` / `tests.json` | every test: outcome, comparison, method, statistic, df, p, p_holm, effect size, effect CI; `tests.json` also carries `group_categorical` (categorical-outcome tests) and `regression_diagnostics` |
| `assumptions.json` | Shapiro p per group, Levene p, whether each assumption passed, the rule that chose the test |
| `analysis_plan.json` | the design, the columns used and why they were chosen |
| `data_profile.json` | missing counts, duplicate rows, IQR/z outliers, types, dictionary entries |
| `interpretation.md` | the plain-language results and the points a human must confirm |
| `cleaned.csv` | the table actually analysed (exact duplicates removed only when an id column exists) |
| `figures/` | publication-ready figures chosen by the design: PNG 300 dpi + PDF + SVG, with captions |
| `figures.json` | figure list with the caption, format files and the plotted values check |
| `figure_spec.json` | the chart choice, its reason, the rejected alternatives and style settings |
| `mapping.csv` | visual element → data field → transformation → notes |
| `sensitivity.json` | outlier sensitivity: the primary test with and without that outcome's IQR-flagged observations and whether the conclusion changes (the main analysis keeps all observations) |
| `missingness.json` | per-column missing counts/rates and, with a grouping column, per-group missingness per outcome with a chi-square test of whether missingness differs by group |
| `environment.json` | Python, numpy, scipy versions and the seed |
| `change_log` / `run.log` / `raw/` | step log and byte-identical copies of the inputs |

## Policies

- **No imputation.** Missing values reduce the n of the analysis that needs them; they are
  never replaced by 0, the mean or the median. A high missing rate is reported as a caveat.
- **No silent deletion.** IQR outliers are flagged and kept; sensitivity analysis is left to
  a human. Exact duplicate rows are removed only when the table has an id column, and the
  count is reported.
- **No single p-value.** Every comparison reports the difference, its interval, the effect
  size with its interval, and the exact p — in that order — and labels the effect size as
  small/medium/large.
- **The method follows the data.** Shapiro and Levene decide between t/ANOVA and
  Mann-Whitney/Kruskal-Wallis; the rule and the assumption p-values are written next to the
  test so a reviewer can disagree with the choice.
- **Multiple comparisons are corrected** (Holm) whenever a design tests more than one
  comparison.
- **Significant ≠ important.** The interpretation states the effect size and its interval,
  notes when an interval includes 0 or when p is near 0.05, and never writes "proves".
- **Observational data is not causal.** Regression coefficients are conditional associations.

## Failure handling

| situation | what happens |
|---|---|
| no readable table | `result.json` with `status: failed` and a limit that says so |
| group has n<2 / n<3 | no test is run (or the test is flagged); the reason is in `tests.json` |
| zero variance in a group | the test reports that the statistic is undefined; rank test is chosen where valid |
| 90% missing | analysis proceeds on what is left, with the effective n reported and a caveat |
| normality untestable (n<3) | noted; the parametric test is flagged as untested |
| SQLite open failure / missing table | logged; `status: failed` if no table could be read |
| no dictionary or rules | types inferred, `source: inferred`, design chosen from column names |

## Limits

- No causal inference, no sample-size planning, no multiple-imputation machinery.
- Paired designs need `rules.pairs`; the skill does not guess which columns pair.
- The bootstrap CI for standardized effect sizes uses a fixed seed (recorded); it is a
  percentile interval, not an exact one.
- Very high-dimensional tables are summarised as a correlation matrix between numeric columns
  (Holm-corrected) rather than one model per variable.
- A figure is produced only when matplotlib is installed; the numbers do not depend on it.
- Regression diagnostics are approximations: VIF uses auxiliary OLS R², Breusch-Pagan uses
  LM = n·R² with chi-square df = number of predictors, Shapiro/D'Agostino on the residuals,
  Cook's distance with the 4/n rule (at large n many rows exceed 4/n by construction — the
  count and maximum are reported, not a verdict). They flag problems; they do not replace
  robust standard errors, transformation or dropping a variable.
- Categorical-outcome tests use complete pairs only, are reported separately (not in the
  Holm family of the numeric outcomes) and are skipped when a column has more than 12 levels;
  the chi-square expected-count warning is reported and Fisher exact is used only for a
  sparse 2×2.
- The multi-panel figure is drawn for the first 2–4 numeric outcomes with a primary test; the
  per-outcome figures stay available.

## Minimal example

`examples/demo-input/` is a **synthetic** dataset (91 rows, 3 groups, 2 numeric outcomes, a
sex column, injected missing markers, a sentinel, a non-numeric value, an outlier and a
duplicate row) with a dictionary and rules. Run:

```bash
python3 /skills/weekly-skill/scripts/run_case.py --input examples/demo-input --out examples/demo-output
```

It selects the multi-group design (group = `group`), compares `score` and `age` across the
three groups, tests `sex` (categorical) by group, and draws: box + strip per outcome with
Holm pairwise brackets (score), a 2-panel A/B overview, and grouped count bars for sex
(plus captions, mapping and sequential figure numbers). **The example is synthetic and is not an official
case result.** The method was checked against published reference values on public datasets
(Iris: sepal-length ANOVA F(2,147) = 119.265; Wine: alcohol ANOVA F(2,175) = 135.078;
Concrete: OLS R² = 0.6155, n = 1030) — see `SUBMISSION.md` in the submission root.

## Files

```
SKILL.md
scripts/run_case.py      entry point: discover → type → profile → design → figures → report → self-check
scripts/statcore.py      distributions, tests, effect sizes, CIs, OLS, Holm
scripts/dataio.py        CSV/TSV/Excel/JSON/SQLite reading, typing, missing/sentinel parsing
scripts/analysis.py      design choice, assumption checks, comparisons, correlation, regression
scripts/sensitivity.py   outlier sensitivity and missingness analysis
scripts/figures.py       chart choice → figure (PNG/PDF/SVG) → caption → mapping
scripts/style.py         palette, fonts, figure size, export settings (Okabe-Ito, 300 dpi)
scripts/chart_choice.py  chart rules with reasons and rejected alternatives
scripts/plotting.py      box+strip, scatter+fit, coefficient plot, heatmap, histogram,
                         paired slope
scripts/caption.py       self-contained figure captions
scripts/interpret.py     plain-language results and caveats
scripts/report.py        report.md and the consistency self-check
scripts/sidefiles.py     dictionary / rules / workorder discovery and parsing
scripts/textnorm.py      encoding detection and text normalisation
references/methods.md    formulas and the test-selection rules
references/effect-sizes.md  which effect size goes with which design
references/interpretation-guide.md  how to phrase results without overclaiming
templates/analysis-plan.json   fill-in analysis plan
templates/stats-report-template.md   report outline
examples/demo-input, examples/demo-output   synthetic example (EXAMPLE ONLY)
```
