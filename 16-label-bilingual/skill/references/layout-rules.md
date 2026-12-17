# Layout rules for corrected and bilingual labels

## Fitting inside the box

1. Start from the requested or original font size (or `h × 0.8` for a raster box).
2. Wrap: Latin text breaks between words, Chinese between characters; punctuation stays with
   the preceding character where possible.
3. Measure each wrapped line with the actual font file; the candidate size fits when the
   widest line ≤ box width **and** the total height ≤ box height.
4. Decrease by 1 px until it fits, down to 8 px. If it still does not fit, keep the minimum
   size and mark `fit: false` (the label check and `validation.json` report it).

## Bilingual pairing

- Chinese on the first line, English on the second, 1.15 line spacing — the same pattern for
  every label in the figure.
- Each language may wrap independently; the pair is laid out as one block inside the box.
- The pair uses the same font family (a CJK-capable one when Chinese is present).

## Alignment and colour

- Horizontal anchor stays what it was (`left`, `center`, `right`); vertical distribution is
  centred unless the label table says `top`/`bottom`.
- Text colour is estimated from the original label (the dominant dark colour inside the box)
  or taken from the label table; the background is the most common colour of a ring just
  outside the box.

## Order of operations (raster)

1. estimate background and text colour for every target box;
2. erase **all** target boxes;
3. draw the new text for each box.

Erasing everything first means two boxes that touch or overlap cannot clip a label that was
already drawn. The pixel diff afterwards confirms nothing outside the boxes changed.

## SVG

The `<text>` node is replaced in place; a bilingual pair becomes `<tspan>` children with
`x` and `dy` so the lines stack. `font-family` and `font-size` are set on the node; all other
nodes stay as they were (element counts compared before/after).
