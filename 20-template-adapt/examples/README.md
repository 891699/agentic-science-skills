# Example case (synthetic)

**EXAMPLE ONLY.** A synthetic paper + default template + 5-slide plan; not an official case.

## Input (`demo-input/`)

| file | what it is |
|---|---|
| `paper.pdf` / `paper.md` | the synthetic 2-page paper (Figure 1 and Table 1 captions) |
| `slide_plan.json` | 5 slides: title, gap, result with `figures/fig1.png`, mechanism/limitations, take-home |
| `template.pptx` | default python-pptx template (11 layouts, footer/slide-number placeholders, theme font Calibri) |
| `figures/fig1.png` | figure image (binary, not shipped in the text-only package) |
| `case.json` | `case_id` and `output_contract` |

## Run

```bash
python3 ../submission/scripts/run_case.py --input demo-input --out demo-output
```

## Output (`demo-output/`)

- `template_profile.json` — slide 10×7.5 in, 11 layouts, roles {title 1, content 8, picture 5,
  footer 11, slide_number 11}, theme major/minor Calibri, colour scheme;
- `layout_report.json` — per slide: role → layout (`Title Slide`, `Title and Content`),
  title size 32–40 pt and body 28 pt from the ladder, figure 4.76×3.05 in
  (`aspect_preserved: true`), footer and slide number clones (10 pt);
- `deck.pptx` (binary, not shipped) — 5 slides built in the template's placeholders;
- `validation.json` — `ok: true`: template audit (masters/layouts/theme identical, slide size
  10×7.5 in, theme font present, no explicit run fonts), no overflow risk, evidence resolved,
  numbers in the paper, notes present, 5 ≤ 10 slides; render unavailable (no LibreOffice);
- `layout_audit.json` — `ok: true`: title sizes {32, 40}, body sizes {20, 28} (20 from the
  title-slide subtitle), no free text boxes, no shapes outside the slide, no stretched
  pictures, footer/number on all slides;
- `evidence_map.json`, `report.md`, `result.json`; `paper.json/md`.

A second test with two figures on one slide splits the content area
(2.32 × 1.48 in each, aspect preserved); `deck_to_plan.py` converts the 5-slide deck back to
a 5-slide plan (text + notes).
