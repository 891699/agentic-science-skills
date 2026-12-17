# The size ladder

## Ladders

| role | sizes (pt), largest first |
|---|---|
| title | 40, 36, 32, 28, 24, 20 |
| body | 28, 24, 22, 20, 18, 16 |

## Fitting

1. Width available = placeholder width − 2 × 0.1 in text inset.
2. Wrapped line count: greedy word wrap with PIL `ImageFont` at the candidate size using the
   theme's major latin font (fallback DejaVu Sans).
3. Required height = lines × size × 1.25; fits when required ≤ placeholder height − 10 pt.
4. The first (largest) size that fits is used; if none fits the **floor** size is set and the
   slide is flagged `overflow` in `layout_report.json` and by `verify_deck.py`.

The chosen size is written to the matching paragraph's font (size only); family and colour
stay the theme's.

## Overlaps and consistency

- all body paragraphs of a slide get the same size;
- title sizes and body sizes across slides should stay on the ladder (audited by
  `audit_layout.py`: `title_sizes ⊆ {40,36,32,28,24,20}`, `body_sizes ⊆ {28,24,22,20,18,16}`);
- a slide whose body was reduced to the floor and still flagged overflow should be split
  (move bullets to a new slide) rather than shrinking further.

## Why a ladder, not autofit alone

PowerPoint auto-fit shrinks per-frame unpredictably and can reach unreadable sizes. A fixed
ladder keeps type hierarchy comparable across slides: a reader sees the same body size on
most pages, and the recorded ladder makes the reduction explainable.
