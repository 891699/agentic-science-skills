# The chain: steps, checkpoints, resume

## Step contracts

| step | reads | writes | fails when |
|---|---|---|---|
| import | `--input` tree | `raw/`, `field_mapping.csv`, `stage1_import.json` | no readable table |
| clean | table + types | `cleaned.csv`, `cleaning_report.json`, `data_profile.json` | (never — missing values are counted, not fatal) |
| analyze | table + rules | `analysis_plan.json`, `tests.json`, `tests.csv`, `assumptions.json`, `descriptives.csv` | design cannot be formed (e.g. no numeric column) |
| visualize | table + analysis | `figures/`, `caption.md`, `mapping.csv`, `figure_spec.json` | chart cannot be built (recorded as a limit, not a failure) |
| report | analysis + figures | `report.md`, `numbers_ledger.*`, `report_check.json` | a number in the report cannot be traced |

## Checkpoints

After each step, `checkpoints/<step>.json` stores:

```json
{"signature": "ab12cd34ef56", "context": {...}, "outputs": ["..."], "outputs_ok": true}
```

`signature` is a sha256 of the input file hashes plus the dictionary and rules. With
`--resume`, a step whose checkpoint signature matches the current inputs and whose outputs
still exist is reported as `cached`; everything else runs again. A changed rules file changes
the signature, so the affected steps recompute.

## Failure is recorded, not hidden

`steps.jsonl` has one JSON object per step: `step`, `status` (`ok` / `cached` / `failed` /
`skipped`), `seconds`, `outputs`, and on failure an `error` and a traceback excerpt. The steps
after a failure are `skipped` (never run on half-built state). `result.json.status` is
`success` only when all steps are `ok`/`cached` and `report_check` passed; `partial` when
something failed later in the chain; `failed` when the import step could not read a table.

## Reproducing

1. Same input files → same step signatures → the same outputs.
2. `environment.json`, `analysis_plan.json`, `numbers_ledger.csv` and `raw/` (with sha256) are
   the evidence; `tests.json` holds every test parameter.
3. Seeds: jitter and bootstrap use `20250101`.
