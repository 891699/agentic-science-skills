# Preflight items

Every item is `{required, measured, pass}`. `pass` is `true`/`false` for applicable items and
`null` when the item does not apply to the format; `all_pass` considers only applicable
items. `measurements` holds the raw values read from the file.

| item | applies to | measured from | notes |
|---|---|---|---|
| `file_name` | all | the written path | must equal `file_name` |
| `file_exists` | all | filesystem | byte size in `detail` |
| `format` | all | TIFF: Pillow open; PDF: `%PDF` header; EPS: `%!PS` header | |
| `file_readable` | all | TIFF: Pillow; PDF: header + page count; EPS: header | |
| `physical_size_in` | all | TIFF: pixels / dpi; PDF: MediaBox / 72; EPS: `%%BoundingBox` / 72 | tolerance 0.03 in or 1 % |
| `resolution_dpi` | TIFF (real); PDF/EPS (vector) | TIFF: Pillow dpi; PDF: embedded image count | vector formats report "dpi not applicable" |
| `color_mode` | all | TIFF: Pillow mode; PDF: `/DeviceRGB`/`/DeviceCMYK`/`/DeviceGray` tokens; EPS: `setrgbcolor` etc. | |
| `compression` | TIFF (real); PDF filters | TIFF: Pillow `compression`; PDF: `/FlateDecode`… | |
| `bit_depth` | TIFF | mode → 8 bits/channel | |
| `transparency` | all | TIFF: alpha mode; PDF: page background path ends in `f` (opaque) or `n` (transparent) and `/SMask`; EPS: alpha operators | EPS cannot be transparent |
| `font_installed` | font requested | font manager lookup | missing font fails even though a fallback exported |
| `font_family` | PDF/EPS | `/BaseFont` names; EPS font names | for TIFF "baked into pixels" (null) |
| `font_embedded` | PDF/EPS | `/FontFile2`/`/FontFile3`/`/FontFile`; `FontType 42` | |
| `vector_content` | PDF/EPS | text operators in decompressed streams; image XObjects | |
| `line_width_pt` | line width requested | min/max of every Line2D/Patch edge after adjustment | count of adjusted artists in `detail` |
| `content_complete` | all | tight bbox vs page (clipping) + glyph coverage | missing glyphs listed |
| `file_size` | size limit requested | byte size | |
| `export` | on failure | the exception text | pass false |

## Reading PDF transparency

Matplotlib writes the page rectangle as a path and then either fills it (`f`, opaque white
background) or ends the path without painting (`n`, transparent background). The preflight
decompresses the content streams and inspects the operator after the page rectangle; `/SMask`
is also accepted as transparency. This is measured, not inferred from options.

## Reading PDF text

Content streams are Flate-compressed; the preflight decompresses them (zlib) before counting
`BT` text blocks and checking vector content.
