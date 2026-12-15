# Example case (synthetic)

**EXAMPLE ONLY.** A synthetic demo that shows the interface and the output shape. It is not
an official case and its numbers must not be cited as a result.

## Input (`demo-input/`)

| file | what it is |
|---|---|
| `measurements.csv` | 91 rows: `sample_id`, `group` (Control/LowDose/HighDose), `score`, `age`, `sex` — with an empty cell, `NA`, `-999` sentinel, `ND`, a non-numeric value (`abc`), one outlier (38.5) and one exact duplicate row |
| `dictionary.csv` | field type and unit |
| `rules.json` | `group = group`, outcomes `score`, `age` |
| `case.json` | `case_id` + `output_contract` field names |

## Run

```bash
python3 ../submission/scripts/run_case.py --input demo-input --out demo-output
```

## Output (`demo-output/`)

Design `multi-group`; one-way ANOVA for `score` and `age`, Shapiro per group and Levene
reported, Holm-corrected p, η² for each outcome; a box plot in `figures/`; the exact
duplicate row removed (the table has `sample_id`). `result.json` carries `status`,
`analysis`, `self_check` and the limits; `report.md` is the readable version.

The files are described in `SKILL.md` ("Outputs").
