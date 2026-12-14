# Example case (synthetic)

**EXAMPLE ONLY.** This folder is a synthetic demo used to show the interface and the output
shape. It is not an official case and its numbers must not be cited as a result.

## Input (`demo-input/`)

| file | what it is |
|---|---|
| `measurements.csv` | 26 rows, long format (`sample_id`, `metric`, `value`, `unit`, `date`, `site`), `;` delimiter, decimal comma, written so the umlaut comes out as mojibake when decoded as UTF-8 |
| `dictionary.csv` | field types, primary key flag |
| `rules.json` | sentinels `-999`/`9999`, primary key, per-metric units and ranges |
| `workorder.md` | the cleaning order in prose |
| `case.json` | `case_id` and `output_contract` field names |

Faults injected on purpose: decimal comma (`12,5`), German thousands (`1.234,5`), exponent
with comma (`1,2E+1`), full-width digits (`１２,５`), sentinel (`-999`), `ND`, `n.d.`, `—`,
`<0,01`, `<LOD`, mixed units in a unit column (`mg/m3` vs `µg/m3`), an incompatible unit
(`mg/m3` for NO2 whose target is `ppb`), an out-of-range value (`1234.5`, `15.2`, `99999`),
a duplicate row differing only by trailing space, and three date formats.

## Run

```bash
python3 ../submission/scripts/run_case.py --input demo-input --out demo-output
```

## Output (`demo-output/`)

26 rows in, 25 rows out (one duplicate dropped), 2 unit conversions (`mg/m3` → `µg/m3`,
round trip ok), 2 censored bounds, 2 out-of-range values, 15 missing cells in four
categories (`missing_empty`, `not_reported`, `not_detected`, `missing_sentinel`), 2
`unit_incompatible` cells left uncertain, self-check `pass`.

The files are described in `SKILL.md` ("What it writes"). `result.json` is the one to read
first: it says `status`, lists every artifact and records the self-check.
