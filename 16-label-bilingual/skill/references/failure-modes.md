# Failure modes

| situation | behaviour | where it shows |
|---|---|---|
| label without a bounding box (raster) | `unresolved` — "no bounding box for the label"; no guessing, no OCR | `label_check.json`, `validation.json.unresolved` |
| label without replacement text | `unresolved` — "no replacement text given" | same |
| bilingual requested, one language missing, no glossary entry | `unresolved` (the skill never translates) | `label_check.json.note` |
| requested language has no characters of that language | `language_ok: false` with the problem listed | `label_check.json` |
| no CJK font installed | falls back to a Latin font, records the missing CJK font in `limits`, language check flags it | `result.json.limits` |
| no usable font at all | label not drawn; figure still copied; limit recorded | `limits` |
| text cannot fit even at 8 px | `fit: false`; result becomes `partial` | `label_check.json`, `validation.json.all_fit` |
| old text not found in an SVG | `unresolved` — "label text not found in the SVG" | `label_check.json` |
| SVG label drawn as a path instead of text | not re-letterable → unresolved | `label_check.json` |
| target box over a texture/gradient | background estimate is a flat colour; pass `background` per label to override | `report.md` limits |
| PDF figure | not edited directly; convert to PNG/SVG first, limit recorded | `limits` |
| nothing to edit (no labels) | `failed` with a limit that says so | `result.json` |
