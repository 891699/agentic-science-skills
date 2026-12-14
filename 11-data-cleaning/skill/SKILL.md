---
name: data-cleaning-skill
description: Clean and audit messy scientific tables — missing/sentinel values, outliers, duplicates, unit and format conversion, and a field-level quality report that is verified against the output table. Use when a case (researcher, lab, or benchmark) hands over dirty CSV/TSV/Excel tables with a data dictionary, unit/QC rules or a cleaning workorder, and asks for a clean, reproducible, reviewable result. Never imputes missing or invalid values.
---

# Scientific data cleaning

Turn a dirty table plus its dictionary and workorder into a cleaned table, a field-level
issue list, a rules file, a change log and a quality report whose numbers are re-computed
from the cleaned table itself.

The five things this skill handles are the five things the workorder asks about: **missing
values, outliers, duplicate records, format/unit conversion, and the quality report**.

## When to use it

Use it whenever the input contains a tabular file (`.csv`, `.tsv`, `.txt`, `.xlsx`) and the
task mentions any of: 缺失值 / missing, 异常值 / outlier, 重复记录 / duplicate, 单位换算 /
unit conversion, 数据质量报告 / data quality report, 数据字典 / data dictionary, 清洗 /
cleaning. Do not use it for statistical modelling, hypothesis tests, plotting-only requests
or paper writing — this skill cleans and documents; it does not infer.

## Run it

```bash
# typical case: inputs under /input, deliverables under /app/output
python3 /skills/weekly-skill/scripts/run_case.py --input /input --out /app/output

# or point at a directory of files
python3 /skills/weekly-skill/scripts/run_case.py --input ./case --out ./out
```

`run_case.py` prints one line per step to stderr and writes everything under `--out`. It
exits 0 when a result was produced; read `result.json` for the honest `status`
(`success` / `partial` / `failed`).

## What it reads

Any of these that exist in the input directory (names are matched loosely, case-insensitive):

| file | how it is recognised | what it provides |
|---|---|---|
| `case.json` | name | `case_id`, `output_contract` field names, optional notes |
| table: `*.csv` / `*.tsv` / `*.txt` / `*.xlsx` | any table file | the data; the largest table is the main one, others are cleaned too |
| dictionary: name contains `dict`, `codebook`, `schema`, `数据字典`, `字段` | CSV/JSON/Excel/markdown table | field type, unit, min/max, primary key, description |
| rules: name contains `rule`, `qc`, `spec`, `规则`, `质控` | JSON or markdown | sentinel codes, primary key, per-metric units and ranges |
| workorder: `task.md`, `*order*.md`, or any other markdown | markdown | stated policy; parsed for sentinels, keys, units, ranges |

Per-metric rules: when the table is long-format (a metric/indicator column plus a value
column), `rules.json` may map each metric to a unit and a range. A unit column is read row by
row, so one row can be `mg/m3` and the next `µg/m3`. See `references/rules-format.md`.

## What it writes (under `--out`)

| file | content |
|---|---|
| `result.json` | `case_id`, `status`, `output_contract`, `results` (files), `stats`, `sources`, `uncertainty`, `limits`, `change_records`, `self_check`, `run` |
| `cleaned.csv` | cleaned table, original columns plus `_row_id` and `_qc_status`; missing/invalid cells keep their raw text |
| `cell_status.csv` | one row per cell: row, field, status, category, value, unit, unit_out, raw, note |
| `issues.csv` | field-level issue list: field, issue, count, affected rows, detail |
| `field_report.json` | per-field counts: missing (by category), censored, invalid, out_of_range, converted, key flag |
| `duplicates.csv` | each key collision: key, kept row, dropped row, reason |
| `conversions.csv` | each unit conversion: row, field, raw, from, to, factor, round_trip_ok |
| `rules.json` | the effective policy and per-field rules actually applied |
| `report.md` | readable quality report (its numbers are checked against the CSVs) |
| `uncertainty.json` | what remains unresolved, with counts |
| `change_log.jsonl` | one entry per repair / conversion / dedupe action |
| `run.log` | step log |
| `raw/` | byte-identical copies of the inputs that were read (the raw snapshot) |

`result.json` maps every `output_contract` field name to an artifact file, and also carries a
`results` dictionary with the canonical names above.

## Policy (also written into `rules.json`)

- **No imputation.** Missing, sentinel-coded, invalid and censored cells keep their raw text
  and get a category: `missing_empty`, `not_reported` (`NA`, `-`, `—`), `not_detected` (`ND`,
  `n.d.`, `未检出`), `not_collected`, `not_applicable`, `unknown`, `missing_sentinel` (`-999`,
  `9999` from the rules), `below_detection_limit`. No mean/median/zero filling, ever.
- **Outliers are marked, not deleted.** A value outside the dictionary/rule bounds becomes
  `out_of_range` and is reported with the bound it violated.
- **Censored values keep their bound.** `<0.01` stays censored and is reported with its
  operator; if the unit changed, the bound is converted with the same factor.
- **Unit conversion is dimensional and reversible.** Only same-dimension pairs convert
  (mg/L ↔ µg/mL ↔ g/L, mg/m3 ↔ µg/m3, K ↔ °C ↔ °F, …). Every conversion records its factor
  and verifies the round trip. Incompatible units (`mg/m3` vs `ppb`) are marked `uncertain`,
  never guessed.
- **Duplicates need a key.** The primary key comes from `rules.json`, else the dictionary,
  else the id-like columns whose values are (nearly) unique, else whole rows. The keeper has
  fewer missing numeric cells; on a tie the earlier row wins. Each drop is recorded.
- **Format faults are repaired and logged.** Encoding (UTF-8 / UTF-8-BOM / GB18030 / Big5 /
  cp1252), mojibake (`Ã¼` → `ü`), `\uXXXX` escapes, CRLF, non-breaking spaces, full-width
  digits/signs, decimal commas (`12,5` → `12.5`, `1.234,5` → `1234.5`), thousands separators
  (`1,234.5`), `1.2E+1`, `<0.01`, `1.2 ± 0.3`, `12.5 mg/L` inside a cell, Excel dates.
- **Report numbers are self-checked.** After writing, the skill re-reads `cleaned.csv` and
  `cell_status.csv` and recomputes the counts; a mismatch makes `self_check.status = fail`
  and the result `partial`, rather than shipping a report that disagrees with its table.

## Handling failures

| situation | what the skill does |
|---|---|
| no table file found | writes `result.json` with `status: failed` and a limit that says so |
| table has no readable header (corrupt xlsx) | records the file as unreadable, `status: failed`, no invented columns |
| no dictionary / rules | infers types from the data, uses defaults, records `source: inferred` |
| unknown unit | keeps the value, marks `uncertain`, lists the unit |
| ragged rows | pads short rows, ignores extra cells, reports it |
| permission / read error | logs it and continues with the other files |

## Minimal example

`examples/demo-input/` is a **synthetic** case (25 rows, long-format, semicolon-delimited,
decimal commas, injected mojibake, `ND`/`-999`/`<0.01`/`1.234,5`/`1,2E+1`/`１２,５`,
duplicates, a unit column with `mg/m3` and `µg/m3`) with its dictionary and rules. Run:

```bash
python3 /skills/weekly-skill/scripts/run_case.py --input examples/demo-input --out examples/demo-output
```

`examples/demo-output/` holds what it produced: 26 → 25 rows (one duplicate), 2 unit
conversions, 2 censored, 2 out-of-range, 15 missing cells in 4 categories, self-check
`pass`. **It is an example, not an official case result** — see `examples/README.md`.

## Limits

- It does not fill gaps, does not model, does not test hypotheses, does not draw figures.
- It cannot convert between dimensions (`mg/m3` ↔ `ppb` needs molar mass; `%` ↔ mass needs a
  denominator). Those are reported as `unit_incompatible`, not approximated.
- Statistical summary values from the paper (means, SDs) are not invented: if a value needs
  a source that is not in the inputs, it is listed in `uncertainty.json`.
- A `-` or `—` is treated as "not reported", never as a negative sign; a negative number is
  only read as a number when it is written as one (`-1`, `-1.5`).
- Answers to a workorder in free-text form (e.g. "clean the obvious typos") cannot be applied
  automatically; such a rule is kept in `report.md` under limits and marked for human
  confirmation.

## Files

```
SKILL.md
scripts/run_case.py      entry point: discover, clean, report, self-check
scripts/clean.py         the pipeline (classify, convert, dedupe, report rows)
scripts/parse_values.py  cell classifier (missing markers, numbers, dates, censored)
scripts/tableio.py       CSV/TSV/Excel reading, delimiter and header detection
scripts/sidefiles.py     dictionary / rules / workorder discovery and parsing
scripts/units.py         unit table, dimension check, reversible conversion
scripts/textnorm.py      encoding detection, mojibake repair, text normalisation
scripts/report.py        report.md rendering and the self-consistency check
references/rules-format.md   how dictionary and QC rules are read
references/missing-policy.md why the missing categories are kept apart
templates/cleaning-rules.json  fill-in rule file
templates/dictionary-template.csv  fill-in dictionary
templates/quality-report-template.md  report outline
examples/demo-input, examples/demo-output   synthetic example (EXAMPLE ONLY)
```
