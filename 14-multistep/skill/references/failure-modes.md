# Failure modes and what the chain does

| situation | what happens | where it shows |
|---|---|---|
| no readable table (empty CSV, corrupt xlsx) | import raises; later steps `skipped`; `status: failed` | `steps.jsonl`, `result.json.limits` |
| all-missing column | column typed `empty`; excluded from numeric analyses; counted in missing | `data_profile.json` |
| missing markers (`NA`, `ND`, `-`, `-999`) | counted as missing, never imputed; n of each analysis drops accordingly | `cleaning_report.json` |
| exact duplicate rows | removed **only** when the table has an id column (`sample_id`, `编号`, …); otherwise flagged and kept | `cleaning_report.json` |
| IQR outliers | flagged, kept, reported per column | `data_profile.json` |
| tiny group (n=2) | test runs but is flagged; normality untestable (n<3) is noted | `tests.json`, report limits |
| zero within-group variance | test reports that the statistic is undefined; rank test where valid | `tests.json` |
| regression design is singular | regression figures are skipped with a log line; the chain continues | `run.log`, `figure_spec.json` |
| SQLite open failure | logged; if no other table is readable, import fails | `run.log` |
| matplotlib missing | chart choice, captions and report are still written; figures skipped with a limit | `result.json.limits` |
| no CJK font | Chinese labels drop to ASCII; limit recorded | report limits |
| a step's inputs changed | with `--resume` that step and everything after it recompute | `steps.jsonl` |
| a report number cannot be traced | `report_check` fails, `status: partial` | `report_check.json` |
