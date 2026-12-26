# Template and render notes

## Template use

`build_deck.py` opens the template with python-pptx and adds slides from its layouts:

- layout lookup: name substring (`Title Slide`, `Title and Content`, …), fallback layout 0
  for the title slide and layout 1 otherwise;
- text goes into the title placeholder and the first content placeholder (subtitle
  placeholder on the title layout);
- a picture goes into a second content placeholder when the layout has one; otherwise the
  first content placeholder is narrowed to 48 % and the picture placed beside it; with no
  content placeholder the picture is placed below the title;
- `slide_width`/`slide_height` are never changed; fonts, colours, footers and background come
  from the template (the script never sets a font name);
- long titles (over 80 characters) get a 24 pt size and title/bullet frames get auto-fit;
- `deck.max_slides` is enforced: extra slides are not built and the count is reported in
  `build_report.json` (`truncated`).

## Rendering

`verify_deck.py` exports the deck only if LibreOffice is installed (`soffice` or
`libreoffice`):

```
soffice --headless --convert-to pdf --outdir render deck.pptx
```

Then each PDF page is rendered to `render/slide-NN.png` with PyMuPDF. Without a renderer the
deck is still built and verified, and `limits` states that no preview was produced — the
report never claims a render it did not make.

## Why the deck stays editable

- layout placeholders are reused (no free-form text boxes replacing them);
- text runs inherit the template theme (no explicit font names set);
- pictures are embedded as pictures (one per figure), not as slide backgrounds;
- speaker notes are stored on the notes page.


## Round 2: shared template adapter

- with a template the pipeline now runs `template_profile.py` → `build_deck_adapted.py`
  (which calls `adapt_template.build` and writes `build_report.json` / `speaker_notes.md`) →
  `verify_deck.py --template` (on the effective plan) → `audit_layout.py`.
- behaviour added by the adapter: placeholder fallbacks, theme font pairing with explicit
  fallback faces and CJK `a:ea`, measured size ladder, continuation-slide splitting instead of
  shrinking below the floor, figure captions and `fit: cover`, native tables and charts,
  two-column bullets, decoration-aware safe areas, slide-number renumbering.
- the no-template path still uses `build_deck.py`; the template path is recorded by
  `template_profile.json` + `layout_report.json` and its template-fidelity proof by
  `validation.json.template` (masters/layouts/theme byte-identical).
