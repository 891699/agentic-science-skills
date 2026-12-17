# Format notes

## TIFF

- Written by matplotlib (Agg) then re-saved by Pillow to control mode, dpi and compression.
- Modes: `RGB`, `RGBA` (transparency), `L` (grayscale), `LA` (grayscale + alpha), `CMYK`.
- Compression names: `tiff_lzw` (LZW), `tiff_adobe_deflate` (Deflate/ZIP), `packbits`,
  `jpeg`, or none. Pillow stores it in the file; preflight reads it back.
- dpi: stored in the TIFF `XResolution`/`YResolution`; physical size = pixels / dpi.
- A 3.5×2.8 in page at 300 dpi is 1050×840 px; the preflight verifies both numbers.
- "Recovering" a higher dpi by editing the header or upscaling is not done and would be
  dishonest: the exporter renders at the requested dpi from the vector figure.

## PDF

- Vector; the page size is the MediaBox in points (1 in = 72 pt).
- `pdf.fonttype = 42` embeds TrueType as `/FontFile2` (subset prefix like `ABCDEF+DejaVuSans`);
  `3` would use Type 3.
- No fixed dpi for the page: a "300 dpi" requirement is checked for embedded raster images
  (none → passes with a note).
- Transparency: a transparent figure background means the page path is not filled (`n`);
  opaque means it is filled with the background colour (`f`).
- Compression: content streams are `/FlateDecode` (zlib); preflight decompresses them for
  text operators and background detection.

## EPS

- PostScript text; page size from `%%BoundingBox` in integer points (rounding visible:
  3.5×2.8 in can read as 3.500 × 2.806 in).
- Fonts embedded with `ps.fonttype = 42` (TrueType) or 3 (Type 3); preflight looks for
  `FontType 42`/`FontType 3`/`%%BeginResource: font`.
- EPS has no alpha channel: transparency is flattened onto the background; the preflight
  cannot pass a "transparent" requirement, and the report says so.
- EPS is PostScript, not compressed; compression does not apply.

## Honesty

- The report never claims the file was opened in Illustrator, Photoshop, Word, LaTeX or a
  journal system — those applications are not run.
- `measured` values come from parsing the written file (Pillow / PDF structure / PostScript
  header) or from the exported figure object (line widths, clipping).
