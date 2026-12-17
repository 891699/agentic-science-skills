# Example case (synthetic)

**EXAMPLE ONLY.** A synthetic demo showing the interface and the output shape. It is not an
official case and its numbers must not be cited as a result.

## Input (`demo-input/`)

| file | what it is |
|---|---|
| `measurements.csv` | 76 rows: `sample_id`, `group` (Control/LowDose/HighDose), `activity` (nmol/min), `weight` (mg) — a missing cell, an outlier and a duplicate row |
| `dictionary.csv` | column type and unit |
| `rules.json` | `group = group`, outcomes `activity`, `weight` |
| `case.json` | `case_id` + `output_contract` field names |

## Run

```bash
python3 ../submission/scripts/run_case.py --input demo-input --out demo-output
python3 ../submission/scripts/run_case.py --input demo-input --out demo-output --resume
```

## Output (`demo-output/`)

The five steps run in order: import → clean → analyze → visualize → report; the second call
reports `cached` for the steps whose inputs did not change. It writes `report.md` (9 sections),
`numbers_ledger.csv` (51 entries), `report_check.json` (`pass`, 0 unsourced numbers in 66),
`cleaned.csv` (76 → 75 rows, one duplicate removed), `tests.json`, 2 figures rendered as runtime
artifacts, `caption.md`, `mapping.csv`, `steps.jsonl` and `checkpoints/`.

> The submission package is text-only, so `demo-output/figures/` (PNG/PDF/SVG) is not included
> here; running the command above recreates the three formats per figure.
