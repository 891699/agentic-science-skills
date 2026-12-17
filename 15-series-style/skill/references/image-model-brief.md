# Image-generation brief (when a figure needs an asset that does not exist yet)

Use the harness's image-generation tool only for an illustration/icon that is **not** in the
assets. Everything textual, every arrow and every number must be vector text added by the
skill.

## Locked brief template

```
Flat vector scientific illustration of <OBJECT>, <VIEW>, white background, no text, no
numbers, no watermark, no caption, no labels; uniform thin outline (<STROKE>px equivalent);
fills only from this palette: <PALETTE HEXES>; same line weight everywhere; no gradients,
no shadows, no photorealism; consistent size <W x H>; transparent or white background.
```

Replace `<OBJECT>` with the object description from the case (e.g. "a microcentrifuge tube",
"a QC badge"), `<VIEW>` with the viewpoint required (front/side/top), `<STROKE>` and
`<PALETTE>` with the values in `style.json`.

## Rules

1. **Same prompt template, same size, same seed** for every asset in the series.
2. The generated image **must not contain any text, numbers, arrows or labels** — those are
   added as vector text so they stay editable and exact.
3. After generation, save the PNG/SVG under `assets/` and add a record to `asset_map.json`:
   `{"asset": "assets/x.png", "sha256": "...", "prompt": "...", "seed": 123, "model": "...",
   "size": "512x512", "used_in": ["fig3_overview"]}`.
4. Check the generated asset against the palette (dominant colours) and the brief; regenerate
   with a tightened prompt if it drifts, or map/quantise colours to the palette.
5. Never let the model change scientific content: node counts, labels, relationships and the
   layout orientation stay as specified in the case.
6. If no image tool is available, draw the icon from the style kit (rounded box + label) or
   reuse a provided asset; record that in `limits`.

## Recording

`asset_map.json` is the reuse contract: a new figure looks up objects there, so the same
icon is reused with the same hash instead of being regenerated with a slightly different
look.
