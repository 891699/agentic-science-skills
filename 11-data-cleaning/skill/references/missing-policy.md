# Missing-value policy

Four things look like "no number" in a lab export and they mean different things. Merging
them corrupts the data more than a wrong decimal would, so the skill keeps them apart and
never fills any of them in.

| written as | category | what it means | what happens downstream |
|---|---|---|---|
| *(empty)* | `missing_empty` | nothing was recorded | stays empty, counted per field |
| `NA`, `n/a`, `-`, `—`, `未报` | `not_reported` | the source did not report it | stays as written |
| `ND`, `n.d.`, `未检测`, `未检出` | `not_detected` | the instrument did not detect the analyte | stays as written; not 0, not missing-at-random |
| `NC`, `未采集` | `not_collected` | no sample was taken | stays as written |
| `不适用` | `not_applicable` | the field does not apply to this row | stays as written |
| `-999`, `9999` (from rules) | `missing_sentinel` | a spreadsheet code for "no value" | stays as written, flagged |
| `<0.01`, `<LOD`, `BDL` | `below_detection_limit` | a censored measurement | kept with the bound and operator |
| `?`, `未知` | `unknown` | the source itself is unsure | stays as written |

Why no imputation: the workorder and the case contract for this topic say explicitly not to
infer population statistics or impute missing/invalid source values. A mean fill would also
destroy the difference between `not_detected` (a real measurement of "below the limit") and
`missing_empty` (no measurement at all), which is exactly the distinction a lab needs.

What the report gives instead: for every field, the count and rate of each category
(`field_report.json`), the affected row numbers (`issues.csv`), and the raw text in
`cell_status.csv` so a reviewer can decide.

Sentinels are checked before the number parser. `-999` is therefore never counted as a
negative outlier, and `9999` never becomes an extreme value.

Thresholds, rounding and "obvious typo" fixes are not guessed. If the workorder asks for a
human decision, it is listed in `report.md` under limits and in `uncertainty.json`.
