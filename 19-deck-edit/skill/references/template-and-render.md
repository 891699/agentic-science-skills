# Template audit and render

## What the audit compares

`verify_deck.py --template template.pptx` compares the deck with the template:

| part | check |
|---|---|
| `ppt/slideMasters/*.xml` | sha256 identical to the template's master(s) |
| `ppt/slideLayouts/*.xml` | sha256 identical for every layout |
| `ppt/theme/*.xml` | sha256 identical (theme fonts/colours untouched) |
| slide size | width/height equal to the template's |
| layouts used | every slide's layout name exists in the template |
| fonts | major/minor latin theme typefaces + any explicit run fonts are reported; a font missing on this machine is a validation failure |

The deck is built with python-pptx only through `add_slide(layout)`, placeholders and
`add_picture`, so masters/layouts/theme are not rewritten. The scripts never set a font name
or colour; long titles (> 80 chars) get size 24 pt and frames get auto-fit.

## Overflow risk heuristic

For every text frame: font size (run size, else 18 pt), frame width/height in points, greedy
line wrap with the actual font metrics (PIL + a font file found for the frame), required
height = lines × size × 1.25. A frame whose required height exceeds its height by more than
2 % is flagged, and the slide is listed under `overflow_slides`. It is an estimate — the
renderer output (when available) is the ground truth for a visual check.

## Rendering

Only when LibreOffice is installed:

```
soffice --headless --convert-to pdf --outdir render deck.pptx
```

Each PDF page is then rendered to `render/slide-NN.png` with PyMuPDF. Without a renderer the
deck is still verified and `limits` says no preview was produced; nothing pretends a render
happened.

## Reading the result

`validation.json` aggregates: `ok`, `failures`, `n_slides`, `max_slides`,
`template_audit`, `overflow_slides`, `all_evidence_resolved`, `all_numbers_in_paper`,
`all_notes_present`, `render`. `evidence_map.json` holds per-slide detail.
