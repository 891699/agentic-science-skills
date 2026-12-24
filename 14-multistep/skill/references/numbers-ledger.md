# Numbers ledger and report consistency

## Why a ledger

A report can lie by arithmetic even when every number came from a real computation: an old
table, a value copied from the previous run, a percentage recomputed from the wrong
denominator. The ledger makes that visible.

```text
analysis → value (key, source) → ledger → report text (placed by key) → re-scan → report_check
```

## How the report is built

1. The report step never types a number. It calls `ledger.add(key, value, source, fmt)` and
   gets back the formatted string; the `source` is the JSON path the value came from
   (`descriptives.activity.mean`, `tests.activity.p`, `regression.model.r_squared`, …).
2. Captions from the visualize step are inserted and their numbers registered from the same
   meta objects that drove the figure.
3. `numbers_ledger.csv` lists every entry: `key, value, text, source, stage, note`.

## The check

`ledger.verify(report_text, ledger)` removes headings, then strips identifiers that are not
quantities — sha256 hex runs, version strings (`3.14.7`), identifier-like tokens (`od280_od315`)
— and scans the rest for numbers. Each token must match a ledger entry or one of the fixed
constants (`95` for the CI level, `300` for the export dpi, the seed). Anything else is listed
under `unsourced` and the result becomes `partial`.

Current runs: demo 66 numbers, unsourced 0; Iris 90 ledger entries, unsourced 0; Wine 216
entries, unsourced 0; Concrete 133 entries, unsourced 0.

## Updating a report

Rerun the chain (`--resume` will skip steps whose inputs did not change). If a step's inputs
changed, it recomputes and the ledger is rebuilt; a number that no longer has a source makes
`report_check` fail instead of silently staying in the text.


## Sources added in round 2

| keys | source |
|---|---|
| `cat_p_summary:<outcome>`, `cat_stat:<outcome>`, `cat_v:<outcome>` | `group_categorical.<outcome>.p` / `.statistic` / `.cramers_v` |
| `vif:<predictor>` | `regression.diagnostics.vif.<predictor>` |
| `diag_norm_p` | `regression.diagnostics.residual_normality.p` |
| `diag_bp_p` | `regression.diagnostics.breusch_pagan.p` |
| `diag_cooks_count`, `diag_cooks_threshold` | `regression.diagnostics.cooks_distance.above_4_over_n` / `.threshold` |
| diagnostics warning numbers | `regression.diagnostics.warnings` via `add_from_text` |
