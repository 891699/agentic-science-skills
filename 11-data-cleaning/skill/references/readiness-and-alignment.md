# Derived views, readiness and cross-table alignment

The cleaning pipeline writes the cleaned table and the cell-level audit files; on top of
them it writes four derived, re-checkable views. None of them changes the cleaned table.

## changes.csv

Every cell whose written text or unit differs from the raw text:

| column | meaning |
|---|---|
| `row` | `_row_id` of the cleaned row |
| `field` | column |
| `raw` | raw text as read (after storage repairs) |
| `cleaned` | the text actually written to `cleaned.csv` |
| `change` | `value_rewritten`, `unit_converted`, or both |
| `status`,`category` | as in `cell_status.csv` |
| `unit_in`,`unit_out` | unit before / after conversion |
| `note` | the parser note (ambiguous date, bound, range, …) |

Missing and invalid cells are excluded: they keep their raw text and are listed in
`cell_status.csv` and `issues.csv` only. The self-check re-reads `changes.csv` and
`cleaned.csv` and fails if any `cleaned` value differs from the table.

## readiness.json

Per field: kind, unit(s), rows, missing (with categories), censored/invalid/out_of_range/
converted counts, primary-key flag. For numeric fields: n valid, mean, SD, median, Q1, Q3,
min, max, skew, excess kurtosis, IQR outlier count, constant flag. For text: levels, top
levels, rare levels (<5). For dates: earliest/latest.

- Censored values (`<x`) are counted but excluded from numeric summaries.
- Missing/invalid cells are never imputed.
- A numeric field carrying more than one unit is reported **per subgroup** (the
  metric-like column); no pooled mean/SD is produced and the warning says so.
- `warnings` lists: missing rate ≥ 20 %, |skew| > 1, constant column, group with n < 3,
  numeric field without a unit, censored values present, mixed units.
- `chart_candidates` records the chart the data types support, its reason and the rejected
  alternatives; with mixed units it recommends small multiples (one panel per subgroup,
  own y axis).

The self-check recomputes n valid and mean (and each subgroup's n/mean) from `cleaned.csv`
and fails on a mismatch.

## cross_table.json and aligned.csv

- `single`: one table only.
- `stack`: every table has the same column set. Rows are stacked with `_source_table`,
  `_row_id`, `_qc_status`; a repeated key across tables is flagged
  `_cross_table_duplicate = yes` and counted — nothing is dropped.
- `join`: schemas differ but share key-like columns (dictionary primary key, rules primary
  key, or id/date/metric-like names). Outer join on the normalised key: matched keys,
  per-table `only_in` counts, duplicate keys within a table, `_matched_all_tables`.
  Non-key columns that repeat across tables get a table-stem prefix.
- `none`: no common key-like column; stated, not guessed.
- `aligned_rows` is the row count written; the self-check compares it with `aligned.csv`.

## environment.json

Tool version, Python/platform, library versions when installed, seed declaration
(no random numbers → deterministic), input hashes, generation time. `raw/` holds the
byte-identical input copies.
