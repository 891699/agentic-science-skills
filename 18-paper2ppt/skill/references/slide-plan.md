# Writing the slide plan

## Deck level

| key | meaning |
|---|---|
| `deck.title` | talk title (use the paper's title) |
| `deck.language` | `en` / `zh` — controls nothing automatically; write the text in that language |
| `deck.max_slides` | hard limit; `run_case.py` builds at most this many slides |
| `deck.file_name` | output PPTX name (default `deck.pptx`) |

## Slide level

| key | meaning |
|---|---|
| `layout` | template layout name or substring (`Title Slide`, `Title and Content`, …) |
| `title` | the **claim** of the slide — one sentence from the paper's own results |
| `subtitle` | title slide subtitle |
| `bullets` | strings or `{text, level}`; ≤ 5 per slide; short phrases, not paragraphs |
| `figure` | `{path, label, crop:[x0,y0,x1,y1]}`; path relative to the plan file |
| `notes` | speaker notes: transition, emphasis, backup — not the bullets repeated |
| `evidence` | list of `{type:"text", page, quote}` or `{type:"figure"/"table", label, page?}` |

## A good narrative skeleton (adapt to the paper)

1. Title slide (paper title, subtitle).
2. Problem / gap the paper addresses (evidence: introduction quote).
3. Approach / method (evidence: methods quote; one figure or scheme if available).
4. Key result 1 (claim with the numbers; evidence: results quote + figure/table).
5. Key result 2 (if the paper has a second independent finding).
6. Mechanism / interpretation (evidence: discussion quote).
7. Limitations / open questions (evidence: quote from the limitations or discussion).
8. Take-home / conclusion (evidence: conclusion quote).

Remove or merge slides to fit `max_slides`; do not exceed it.

## What keeps a claim honest

- use the paper's wording for the claim, not a stronger paraphrase ("improves" stays
  "improves", not "solves");
- every number, unit and method name comes verbatim from the paper text;
- a schematic is labelled as a schematic — never presented as measured data;
- limitations stated by the authors are on the limitations slide.
