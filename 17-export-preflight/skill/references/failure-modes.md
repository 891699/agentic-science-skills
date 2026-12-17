# Failure modes

| situation | behaviour | shown as |
|---|---|---|
| unsupported format (e.g. SVG) | export stops, nothing written | `status: failed`, limit "unsupported format" |
| plot script without `make_figure()` | export fails, error text recorded | `status: failed`, `limits`, traceback in `notes` |
| plot script raises inside `make_figure()` | same | same |
| font not installed | fallback font used to finish the file; `font_installed` fails; limit recorded | `all_pass: false`, failed item `font_installed` |
| glyph missing from the font | `content_complete` fails with the characters listed | failed item `content_complete` |
| content does not fit the requested canvas | `content_complete` fails with the overshoot in inches | failed item `content_complete` |
| file-size limit too small | file written anyway; `file_size` fails | failed item `file_size` |
| TIFF + transparency + `color_mode: rgb` | RGBA is written and accepted for the requested RGB + transparency pair | colour check passes |
| EPS + transparency requested | flattened; transparency check fails; note explains EPS has no alpha | failed item `transparency` |
| PDF with raster images while a dpi is required | resolution check fails (vector dpi not applicable) | failed item `resolution_dpi` |
| CMYK requested for PDF/EPS | not produced; the colour-mode measurement does not contain DeviceCMYK / setcmykcolor | failed item `color_mode` |
| `requirements.json` missing keys | the exporter runs with defaults and the preflight reports only the items it could require | fewer checks; `all_pass` over applicable items |
| case.json absent | `result.json` uses the requirements directory name as `case_id`; contract mapping empty | `result.json` |
