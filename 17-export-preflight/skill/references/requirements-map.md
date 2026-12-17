# Requirement keys and how they are mapped

The requirements JSON may use aliases; the exporter normalises them.

| concept | accepted keys | handling |
|---|---|---|
| output name | `file_name`, `filename`, `output_file`, `output_name`, `name` | written into the output dir under this name |
| format | `format`, `file_format`, `output_format`, `type` (or the extension of `file_name`) | `tiff` / `pdf` / `eps` |
| physical size | `size` `{width,height,unit}`, `figure_size`, `physical_size`, `dimensions`, `width`/`height` (+ `size_unit`), `width_mm`, `width_cm` | converted to inches (in/mm/cm/pt), applied with `set_size_inches` |
| resolution | `dpi`, `resolution`, `ppi`, `output_dpi`, `raster_dpi` | number or "300 dpi"; default 300 |
| colour mode | `color_mode`, `colour_mode`, `color`, `colorspace`, `mode` | `rgb`, `rgba`, `cmyk`, `grayscale` |
| compression | `compression`, `tiff_compression`, `compress` | `lzw`, `deflate`/`zip`, `none`, `packbits`, `jpeg` |
| font | `font`, `fonts`, `font_family`, `typeface` | string or list; first installed family is used for every text artist |
| embed fonts | `embed_fonts`, `font_embed` | PDF/EPS `fonttype=42` (TrueType embedded) when true |
| transparency | `transparency`, `transparent`, `alpha` | TIFF keeps an alpha band; PDF uses a transparent background; EPS flattens |
| line width | `line_width`, `linewidth`, `stroke_width`, `line_width_pt` | number → set every line/patch edge; `{min,max}` → clamp |
| file size | `max_file_size_kb`, `max_file_size_mb`, `max_file_size`, `file_size_limit` | compared with the real byte size |
| vector | `vector`, `keep_vector` | PDF/EPS: no raster image and vector ops present |
| bit depth | `bit_depth`, `bits_per_channel` | TIFF mode-based (8 bits/channel) |
| background | `background`, `bg` | colour used for opaque exports |

## Applied-before-save changes

1. `fig.set_size_inches(width_in, height_in)` and `fig.tight_layout(pad=0.4)` so labels fit
   the requested canvas;
2. font family set on every `Text` artist (missing font is recorded and fails a check);
3. line widths clamped/set on every `Line2D` and `Patch`;
4. grayscale conversion of text/line/patch colours when requested;
5. export parameters: dpi, facecolor (transparent or background), fonttype, TIFF mode and
   compression.
