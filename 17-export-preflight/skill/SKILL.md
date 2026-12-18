---
name: export-artwork-preflight
description: Export a matplotlib figure to TIFF, PDF or EPS exactly to a requirements JSON (file name, physical size, dpi, colour mode, compression, font, transparency, line width, file-size limit) and write a preflight report measured from the file that was actually produced. Applies the requirements to the figure before saving (font, line widths, grayscale conversion, layout fit), verifies the written file by reading its real properties (Pillow for TIFF, PDF structure for PDF, PostScript headers for EPS), and reports required / measured / pass per item plus all_pass. Use when a case provides a make_figure() plot script plus a technical requirements file and asks for a publication-ready export and file check.
---

# Export and file check

**Preferred entry point (auto-discovery):**

```bash
python3 /skills/weekly-skill/scripts/run_case.py --input /input --out /app/output
```

`run_case.py` finds the requirements JSON and the plot script in `--input` (the `*.json` with
export keys such as `file_name`/`format`/`dpi`/`size` — a `{"requirements": {...}}` wrapper is
unwrapped too — and the `*.py` defining `make_figure`), calls `export_artwork.py` with the
three arguments below, and makes sure `result.json` carries `case_id` and every
`output_contract` field.

**Direct call (as specified in the task):**

`export_artwork.py` is the entry point the platform calls:

```bash
python3 /skills/weekly-skill/scripts/export_artwork.py <requirements.json> <plot_script.py> <output_dir>
```

It imports the plot script, calls `make_figure()` (a matplotlib Figure), applies the
requirements, writes the file named by `file_name`, then **reads the written file back** and
writes `preflight.json` (per item: `required`, `measured`, `pass`; overall `all_pass`) and
`result.json` (`case_id`, `output_contract` fields mapped to artifacts).

## What it reads

| input | where | used for |
|---|---|---|
| requirements JSON | argument 1 | `file_name`, `format` (TIFF/PDF/EPS), size (in/mm/cm or `{width,height,unit}`), `dpi`, `color_mode`, `compression`, `font`, `embed_fonts`, `transparency`, `line_width` (number or `{min,max}`), `max_file_size_kb` / `max_file_size`, `vector`, `bit_depth`, `background` |
| plot script | argument 2 | must define `make_figure()` returning a matplotlib Figure |
| case.json | next to the requirements / `/input` | `case_id`, `output_contract` field names |
| output dir | argument 3 | the exported file, `preflight.json`, `result.json` |

## Steps

1. **Parse requirements** (tolerant of key aliases and unit suffixes; `LZW`/`Deflate`/`None`/
   `PackBits`/`JPEG` compression names, `RGB`/`CMYK`/`Grayscale`, `300 dpi` strings, `2 MB`
   limits).
2. **Prepare the figure**: set the physical size (`set_size_inches`), then `tight_layout`
   so labels are not clipped on the smaller canvas; apply the requested font to every text
   artist (and record missing fonts / missing glyphs); clamp or set line widths; convert
   artist colours for grayscale; render to the requested colour mode; check the tight
   bounding box against the page.
3. **Export**: TIFF through Pillow (mode `RGB`/`RGBA`/`L`/`LA`/`CMYK`, LZW/Deflate/PackBits/
   JPEG/None, dpi stored in the file); PDF with `pdf.fonttype=42` (TrueType embedded) and
   optional transparent background; EPS with `ps.fonttype=42` (transparency is flattened —
   EPS has no alpha, and that is stated).
4. **Preflight — measured, not assumed**:
   - TIFF: read with Pillow — pixels, dpi, physical size, mode, compression, alpha band;
   - PDF: read the file — header, pages, MediaBox in points, BaseFont names, `/FontFile*`
     embedding, colour-space tokens, image XObjects, whether the page background is
     actually filled (the shape operator after the page path is `f` vs `n`), compressed
     content stream analysed for text operators;
   - EPS: read the PostScript — `%%BoundingBox`, fonts, `setrgbcolor`/`setcmykcolor`/
     `setgray`, transparency operators.
5. **Report**: `preflight.json` with `checks` (list) and `items` (dict), each
   `{required, measured, pass}`, `all_pass`, `measurements` (all raw values), `notes`,
   `tools`; `result.json` with the contract mapping, status and limits.

## Truthful reporting rules

- No check is passed from assumption: `measured` is read from the written file or from the
  figure that was exported.
- A vector PDF/EPS has no fixed dpi — the check says "vector (dpi not applicable)" and
  passes only when no raster image is embedded; it never claims a raster dpi.
- A missing font fails `font_installed` (and is in `limits`), even though a fallback was
  used to finish the export.
- Transparency on EPS is impossible: the exporter flattens it and records that; the
  transparency check cannot pass as "transparent".
- No external application is launched; the report never claims "verified in Illustrator /
  Photoshop / journal system".
- Clipping is detected geometrically (tight bbox against the page), not guessed from the
  image.
- Items that do not apply to a format (raster dpi for vector EPS, font embedding for raster
  TIFF) are reported with `pass: null` and excluded from `all_pass`.

## Outputs

| file | content |
|---|---|
| `<file_name>` | the exported figure (TIFF/PDF/EPS) |
| `preflight.json` | `checks` (list) and `items` (dict) with required, measured, pass — each item is **also at the top level** under its name (plus aliases `size`, `dpi`, `font`, `line_width`, `max_file_size`); `all_pass`; raw `measurements`; tools; notes; echoed requirements |
| `result.json` | `case_id`, `status`, `results` (contract fields), files, preflight summary, requirement echo, limits |
| stdout | one-line JSON summary `{status, exported, all_pass, checks, failed, limits}` |

## Requirement keys read

`file_name`, `format` (TIFF/PDF/EPS), `size`/`width`/`height` (+ `unit` or `width_mm`),
`dpi`/`resolution`, `color_mode`, `compression`, `font`/`fonts`, `embed_fonts`,
`transparency`, `line_width` (number or `{min,max}`), `max_file_size_kb`/`max_file_size_mb`/
`max_file_size`, `vector`, `bit_depth`, `background`. Aliases and nested
`{"requirements": {...}}` wrappers are accepted; unknown keys stay in the echoed
`raw_requirements` so nothing is silently dropped.

## Failure handling

| situation | behaviour |
|---|---|
| unsupported format | `status: failed`, limit names the format; nothing written |
| `make_figure` missing | export fails, `status: failed`, error recorded |
| font not installed | fallback used to export, `font_installed` fails, limit recorded |
| glyph missing from font | `content_complete` fails, missing characters listed |
| canvas too small for the content | `content_complete` fails (clipping detected by bbox) |
| file-size limit too tight | `file_size` fails; the file is still written |
| TIFF with transparency + RGB | RGBA is written and accepted for `rgb`+`transparency:true` |
| EPS with transparency requested | flattened, noted, transparency check fails |
| PDF with raster images while a dpi is required | resolution check fails (raster dpi not fixed) |

## Limits

- grayscale conversion is applied to text/lines/patches; embedded raster images are not
  re-quantised (they are noted in the measurement);
- CMYK is supported for TIFF only (Pillow conversion); PDF/EPS CMYK is not produced;
- PDF text-level font names are read from `/BaseFont`; subset prefixes are stripped by
  matching the base name;
- no external renderer is used, so "opens in software X" is never claimed;
- EPS physical size comes from `%%BoundingBox` and rounds to PostScript integer points.

## Minimal example

`examples/demo-input/` has a synthetic `make_figure.py` (a two-line plot with µ, °, a
title with `p < 0.05`, one line at 2.4 pt and one at 0.3 pt) and three requirement files:

```bash
python3 ../submission/scripts/export_artwork.py ../examples/demo-input/requirements_tiff.json \
        ../examples/demo-input/make_figure.py ../examples/demo-output/tiff
```

All three demo exports pass their preflight (`all_pass: true`): TIFF 3.5×2.8 in, 300 dpi,
RGB, LZW, alpha absent, file 92 KB; PDF 3.5×2.8 in, DejaVuSans embedded, vector, no raster
images; EPS 3.5×2.8 in (BoundingBox), DejaVuSans embedded. Line widths are clamped to
0.5–2.0 pt (`{min: 0.5, max: 2.0}` measured). **EXAMPLE ONLY** — synthetic, not an official
case.

## Files

```
SKILL.md
scripts/export_artwork.py    the exporter + preflight (single entry point)
references/requirements-map.md, preflight-items.md, format-notes.md, failure-modes.md
templates/requirements.example.json, requirements.schema.json, preflight.template.json
examples/demo-input (make_figure.py + requirements_*.json), examples/demo-output (text only)
```
