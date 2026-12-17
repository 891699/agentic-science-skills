# Example case (synthetic)

**EXAMPLE ONLY.** A synthetic demo showing the interface and the output shape. It is not an
official case and its figures/numbers must not be cited as a result.

## Input (`demo-input/`)

| file | what it is |
|---|---|
| `measurements.csv` | 76 rows: `sample_id`, `group` (Control/LowDose/HighDose), `activity` (nmol/min), `weight` (mg) — with a missing cell, one outlier and one duplicate row |
| `dictionary.csv` | column type and **unit** (used on the axis labels) |
| `rules.json` | `group = group`, outcomes `activity`, `weight` |
| `case.json` | `case_id` + `output_contract` field names |

## Run

```bash
python3 ../submission/scripts/run_case.py --input demo-input --out demo-output
```

## Output (`demo-output/`)

Design `multi-group`; chart choice **box + strip** (mean-only bar and pie rejected with
reasons); two figures (`fig1_activity`, `fig2_weight`), each as PNG 300 dpi + PDF + SVG;
captions state n per group, the box/whisker definition, ANOVA p and Holm p; `mapping.csv`
maps every visual element to its field; `self_check.json` passes 28 checks; one duplicate row
removed (the table has `sample_id`).

See `SKILL.md` for the full output list.

> Note: the submission package is text-only, so demo-output/figures/ (PNG/PDF/SVG) is not included here. Running the command above recreates the three formats per figure.
