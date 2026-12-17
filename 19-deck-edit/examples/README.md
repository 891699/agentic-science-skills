# Example case (synthetic)

**EXAMPLE ONLY.** A synthetic paper + template + starting deck + edit plan; not an official case.

## Inputs (`demo-input/`)

| file | what it is |
|---|---|
| `paper.md` (and the regenerated `paper.pdf`) | the 2-page synthetic paper |
| `slide_plan.json` | the 5-slide final plan used for evidence verification |
| `edit_plan.json` | 6 operations: retitle slide 2, rewrite its bullets/notes, change the title-slide subtitle, replace the figure on slide 3, add a take-home slide |
| `case.json` | `case_id` and `output_contract` |
| `template.pptx`, `starting_deck.pptx`, `figures/fig1.png`, `paper.pdf` | binary inputs; **not shipped in the text-only submission package** (a default python-pptx `Presentation()` works as the template; the starting deck is built from the plan with `build_deck.py`) |

## Run

```bash
python3 ../submission/scripts/run_case.py --input demo-input --out demo-output
```

## Output (`demo-output/`)

- `deck.pptx` (5 slides) — binary, not shipped here;
- `starting_deck.pptx` — the 4-slide input deck (binary);
- `versions/v0.pptx` and `versions/v2.pptx` — snapshots before/after the edits (binary);
- `history.json` — v0 (input) and v2 (6 operations, note, diff summary);
- `diff_v2.json` / `diff_v2.md` — slide-level before/after (slides 4 → 5; slide 1 body;
  slide 2 title/body/notes; slide 5 added);
- `edit_report.json` — each operation ok with its detail;
- `validation.json` — `ok: true`: template audit passes (masters/layouts/theme identical,
  slide size 10×7.5 in, theme font Calibri present, no explicit run fonts), no overflow
  risk, all evidence resolved, all numbers in the paper, notes present, 5 ≤ 10 slides;
  render reported as unavailable (no LibreOffice here);
- `evidence_map.json`, `report.md`, `paper.json/md`, `result.json`.

The text-only package includes the JSON/MD artifacts above and excludes the binary deck
files.
