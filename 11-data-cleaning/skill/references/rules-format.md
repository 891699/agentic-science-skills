# Dictionary and QC rule formats

The pipeline accepts the common shapes below. Unknown files are ignored; every rule that is
read is listed in `rules.json` next to the file it came from.

## Data dictionary

CSV/TSV with a header row, or JSON, or a markdown table. Recognised columns (aliases in
brackets):

| column | alias | meaning |
|---|---|---|
| field | 字段, column, name | column name it describes |
| unit | 单位 | canonical unit for the field; values are converted into it |
| min / max | 最小/最大, lower/upper | physical bounds; a value outside them is `out_of_range` |
| type | 类型, kind | `numeric`, `date`, `text` (otherwise inferred from the data) |
| primary_key | 主键, key | `yes` marks a key column |
| missing | 缺失标记 | extra missing markers for this field |
| sentinels | 哨兵值 | extra sentinel codes (e.g. `-999`) |
| description | 说明 | free text, kept in `rules.json` |

Example `dictionary.csv`:

```csv
field,unit,type,min,max,primary_key,description
sample_id,,text,,,yes,样品编号
metric,,text,,,no,污染物或指标
value,,numeric,,,no,测量值（单位随 metric）
unit,,text,,,no,单位
date,,date,,,no,采样日期
site,,text,,,no,站点
```

JSON form:

```json
{"fields": {"value": {"unit": "mg/L", "type": "numeric", "min": 0, "max": 1000},
            "sample_id": {"type": "text", "primary_key": "yes"}}}
```

## QC rules (`rules.json`)

```json
{
  "sentinels": ["-999", "9999"],
  "primary_key": ["sample_id", "metric", "date"],
  "units": {"NO2": "ppb", "PM2.5": "µg/m3", "SO2": "µg/m3", "pH": ""},
  "ranges": {"PM2.5": {"min": 0, "max": 1000}, "pH": {"min": 0, "max": 14}}
}
```

* `sentinels` — codes that mean "no value". They are classified as `missing_sentinel`, never
  treated as numbers, and never replaced.
* `primary_key` — columns that together identify a record. Without it the skill falls back to
  dictionary `primary_key` fields, then id-like columns with near-unique values.
* `units` / `ranges` — **per metric** (keyed by the value of the metric column), applied row
  by row. A row's own unit column, when present, is the source unit; the per-metric unit is
  the target. Conversion only happens when the two share a dimension.
* A workorder in markdown is also scanned for `主键: a, b`, `哨兵值: -999`, `单位: X` and
  `范围: 0–100` lines; the result is merged into the same structure.

## Unit table

Same-dimension conversions only, all reversible:

- mass/volume → base `mg/L`: `g/L`, `mg/L`, `mg/mL`, `µg/mL`, `µg/L`, `ng/mL`, `ng/L`,
  `mg/dL`, `g/dL`, `pg/mL`
- mass → base `mg`: `kg`, `g`, `mg`, `µg`, `ng`, `pg`
- volume → base `mL`: `L`, `mL`, `µL`, `nL`, `m3`, `cm3`, `mm3`
- length → base `m`; time → base `s`; pressure → base `Pa`; molar → base `M`;
  energy → base `J`; percent → base `%` (`ppm`, `ppb`)
- temperature → base `°C`: `K`, `°C`, `°F`

`mg/m3` and `µg/m3` are mass/volume, so they convert to each other but not to `ppb`
(which is a mixing ratio). That case is reported as `unit_incompatible`.
