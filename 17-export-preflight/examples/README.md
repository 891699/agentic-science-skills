# Example case (synthetic)

**EXAMPLE ONLY.** A synthetic plot script and requirements; not an official case.

## Input (`demo-input/`)

| file | what it is |
|---|---|
| `make_figure.py` | defines `make_figure()` — a two-line plot with `µ`, `°`, `p < 0.05` in the title, lines at 2.4 pt and 0.3 pt |
| `requirements_tiff.json` | 3.5×2.8 in, 300 dpi, RGB, LZW, no transparency, line widths 0.5–2.0 pt, ≤ 3 MB |
| `requirements_pdf.json` | 3.5×2.8 in, 300 dpi, embedded fonts, vector, line widths 0.5–2.0 pt |
| `requirements_eps.json` | 3.5×2.8 in, embedded fonts, vector, line widths 0.5–2.0 pt |

## Run

```bash
python3 ../submission/scripts/export_artwork.py ../examples/demo-input/requirements_tiff.json \
        ../examples/demo-input/make_figure.py ../examples/demo-output/tiff
```

## Output (each under `demo-output/tiff|pdf|eps/`)

- `figure2.tiff` / `figure2.pdf` / `figure2.eps`
- `preflight.json` — `all_pass: true`; TIFF measured 3.5×2.8 in, dpi [300, 300], RGB,
  `tiff_lzw`, no alpha, 92 KB; PDF MediaBox 252×201.6 pt, fonts `+DejaVuSans` embedded,
  no raster images, opaque background; EPS BoundingBox 3.5×2.806 in, DejaVuSans embedded;
  line widths measured 0.5–2.0 pt after clamping; no clipping, no missing glyphs.
- `result.json` — `case_id`, contract mapping, status `success`.

> The submission package is text-only; the exported TIFF/PDF/EPS are not included here
> (they are generated at run time). The JSON files and scripts are.
