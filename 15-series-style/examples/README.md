# Example case (synthetic)

**EXAMPLE ONLY.** A synthetic demo of two inconsistently styled SVG figures; it is not an
official case.

## Input (`demo-input/`)

| file | what it is |
|---|---|
| `figures/fig1_workflow.svg` | 2 rounded boxes + arrow; font Times New Roman, sizes 14/10, colours `#ff6666`/`#6699ff`, stroke 3 |
| `figures/fig2_workflow.svg` | the same objects drawn with font Comic Sans MS, sizes 11/9, colours `#66cc66`/`#cccc66`, stroke 1 |
| `assets/qc_badge.svg` | a provided asset (hashed into `asset_map.json`) |
| `style-requirements.json` | palette (6 hex), font stack (Arial/Helvetica/DejaVu Sans), sizes 12/10/9/8, strokes 0.8/1.2/2.0 |
| `objects.md` | object description (what the figures show, what not to handle) |
| `case.json` | `case_id` + `output_contract` field names |

## Run

```bash
python3 ../submission/scripts/run_case.py --input demo-input --out demo-output
```

## Output (`demo-output/`)

- `figures/fig1_workflow.unified.svg`, `figures/fig2_workflow.unified.svg` — both now Arial,
  sizes from {8,9,10,12}, palette colours and stroke 2.0; text, element counts, `viewBox`
  unchanged;
- `validation.json` — `ok: true`: style conformance, `content_preserved: true`,
  `series_consistency: {ok: true, palette_share: 1.0}`;
- `style.json`, `asset_map.json`, `report.md`, `result.json`;
- PNG previews are omitted here (no SVG rasteriser on this machine) and listed in `limits`.

`figure-spec` variant (see `../demo-input` plus a `figure_spec.json`): the skill also builds
`fig3_overview` from the spec — SVG + 300 dpi PNG — using the same style kit.

> The submission package is text-only: SVGs are kept (they are text), PNGs are not.
