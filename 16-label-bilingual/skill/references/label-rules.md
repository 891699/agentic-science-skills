# Label correction rules

## What counts as a target label

A label is a target only when the case lists it (old text + location/object). Everything else
on the figure — axis ticks, legends, symbols, colours, arrows, panel letters — is **not** a
target and must not change.

## Text accuracy

- The replacement text is used **verbatim** from the case (`new`, or `zh` + `en`).
- Units and symbols keep their case and typography: `mg/mL` (not `mg/ml`), `μL` (U+03BC or
  U+00B5 as given), `°C`, `cm²`, `p < 0.05`, subscripts/superscripts as given.
- A long label is wrapped or shrunk — never shortened by deleting qualifiers ("in serum",
  "after 24 h", "mean ± SD").
- If the case gives only one language and a glossary, the other language comes from the
  glossary; if the glossary has no entry the label stays `unresolved`.

## Language versions

| requested | output |
|---|---|
| `zh` | Chinese only |
| `en` | English only (a Chinese prompt does not change this) |
| `bilingual` | Chinese line first, then the English line, inside the same label box |

Only the requested version is produced; no extra language file is generated.

## What may be adjusted

- line breaks and the font size (within the label box, down to 8 px);
- vertical distribution of the lines inside the box;
- nothing else: position of the box, colour of the text, the figure itself.

## Not handled

- translating terms on its own authority;
- inventing missing values, units or labels;
- changing the figure's geometry, colours or relationships;
- redrawing a label that sits on a texture with a single flat colour unless a `background`
  is given.
