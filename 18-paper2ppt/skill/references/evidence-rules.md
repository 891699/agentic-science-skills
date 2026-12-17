# Evidence mapping rules

Each slide lists its evidence; the verifier resolves each item against `paper.json` (created
by `extract_paper.py` from the actual file).

## Text evidence

```json
{"type": "text", "page": 3, "quote": "verbatim sentence from page 3"}
```

- the quote is compared after whitespace normalisation against the page's extracted text;
- if the first 80 characters are not found on that page, the whole paper text is searched
  (sentences sometimes run across a page break);
- not found anywhere → the slide's evidence is marked unresolved (the deck fails validation).

## Figure / table evidence

```json
{"type": "figure", "label": "Figure 2", "page": 5}
{"type": "table", "label": "Table 1"}
```

- the label is matched against the captions detected in the paper (loose match on the number
  and kind: `Fig. 2` ≡ `Figure 2`); if `page` is given it must equal the caption's page;
- not found → unresolved.

## Numbers

Every number in a slide's title and bullets is compared with the numbers in the paper text
and captions. A number not found is listed in `evidence_map.json` under
`numbers_unknown` and fails validation. Copy numbers, units and effect sizes exactly; do not
round or convert them.

## Notes

`notes_ok` requires: non-empty notes, at least 20 characters, and not a copy of the slide's
bullet text. Notes are for the presenter: transition, emphasis, what to say if asked for the
backup evidence.

## Verdict

`validation.json` aggregates per-slide checks and lists every failure with its slide number.
`ok: true` means: slide count ≤ limit, every slide has a title and resolved evidence, all
numbers come from the paper, and notes are present.
