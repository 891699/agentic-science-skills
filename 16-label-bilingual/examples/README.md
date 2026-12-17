# Example case (synthetic)

**EXAMPLE ONLY.** A synthetic PNG/SVG pair with a misspelled label and a wrong unit; not an
official case.

## Input (`demo-input/`)

| file | what it is |
|---|---|
| `figure_png.png` | 1000×640 figure with labels "Urin sample" and "Concentration (mg/ml)" |
| `figure_svg.svg` | the same two labels as SVG `<text>` nodes |
| `labels.json` | 2 label edits: old text, corrected zh + en, bbox (pixels), anchor |
| `glossary.json` | zh→en terms (尿液样本 → Urine sample, 浓度 → Concentration) |
| `case.json` | `case_id`, `language: bilingual`, `font_family: Arial`, `output_contract` |

## Run

```bash
python3 ../submission/scripts/run_case.py --input demo-input --out demo-output
```

## Output (`demo-output/`)

- `updated/figure_png.corrected.png`, `updated/figure_svg.corrected.svg` — both labels now
  "尿液样本 / Urine sample" and "浓度 (mg/mL) / Concentration (mg/mL)", wrapped to two lines
  inside the original label boxes;
- `label_check.json` — 2/2 labels `edited`, language checks pass (zh line + en line);
- `validation.json` — `ok: true`, `all_fit: true`, `content_preserved: true` (raster: 0
  pixels changed outside the boxes; SVG: element counts and text nodes unchanged);
- `report.md`, `result.json`, `raw/`, `run.log`.

> The submission package is text-only, so `updated/*.png` is not included here; rerun the
> command above to regenerate the corrected PNG.
