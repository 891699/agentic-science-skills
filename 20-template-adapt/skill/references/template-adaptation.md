# Template adaptation rules

## Profile first

`template_profile.py` reads the template and records:

- slide size in inches (`slide_width_in`, `slide_height_in`);
- every layout: name, index, placeholders with `idx`, `type` (TITLE, CENTER_TITLE, SUBTITLE,
  BODY, OBJECT, PICTURE, TABLE, CHART, FOOTER, SLIDE_NUMBER, DATE, SECTION_HEADER, TEXT),
  `name` and geometry in inches;
- theme: `major`/`minor` fonts (latin, ea, cs) and the colour scheme (`dk1`, `lt1`, `dk2`,
  `lt2`, `accent1`…`accent6`, `hlink`, `folHlink`);
- roles: which layouts are title layouts (CENTER_TITLE/SUBTITLE), content layouts (TITLE +
  BODY/OBJECT), section boards, picture boards, and which carry FOOTER / SLIDE_NUMBER
  placeholders.

## Role → layout

| role | chosen layout |
|---|---|
| slide 1 / `role: "title"` | title layout (title + subtitle) |
| `role: "section"` | section-header layout if present |
| content | title-and-content layout (prefers a name containing "Title and Content") |
| fallback | template layout 1 (or the last layout if the template has fewer) |

If the slide plan names a `layout` that exists in the template it is used directly.

## Placeholder filling

- `title` → title placeholder; `subtitle` → subtitle placeholder (title layout only);
- `bullets` → the first body/object placeholder (paragraph levels preserved);
- nothing goes into a free text box; if the template lacks the needed placeholder the plan
  item is skipped and recorded (`subtitle_ignored`, missing body);
- `notes` → notes page.

## Figures

- container: the content placeholder's geometry; with bullets present the placeholder is
  narrowed to 46 % and the figure takes the right-hand 54 %;
- with no content placeholder: the picture is placed in a fallback safe area
  (0.5 in left, 1.35 in top, slide − 1.0 in width, slide − 1.85 in height);
- several figures: the container is split horizontally with a 0.12 in gap;
- the picture is added with `add_picture(width=container)` and shrunk to fit the container
  height, so the aspect ratio is preserved; `crop` (fractions) is applied if given;
- `layout_report.figures` records file, box in inches, source and placed aspect, and
  `aspect_preserved`.

## Footer and slide number

When the chosen layout has FOOTER / SLIDE_NUMBER placeholders, they are cloned into the
slide as real placeholders (fresh shape id, 10 pt text). Footer text: `deck.footer` from the
plan, else the placeholder's own text. Slide number: the page index.

## Not done

- no master/layout/theme edits (they are audited to be byte-identical to the template);
- no font family/colour changes — only sizes are set, on paragraphs;
- no automatic picture cropping into the frame (aspect preserved instead).


## Font pairing and fallback (round 2)

- the theme's major/minor **latin** and **east-asian** faces are read from the template;
- a face installed on this machine is inherited unchanged; a missing face is resolved to an
  installed fallback (latin: Arial → Helvetica → Liberation Sans → DejaVu Sans; CJK: Noto
  Sans CJK SC → Noto Sans SC → Source Han Sans SC → Microsoft YaHei → SimHei → WenQuanYi →
  Arial Unicode MS → DejaVu Sans) and set explicitly on the runs;
- `font_resolution` records `requested`, `resolved`, `available`, `requested_installed`,
  `file`, and `cjk_available`;
- runs that contain CJK characters always get an explicit usable `a:ea` face when one is
  installed — otherwise CJK text would be rendered by an arbitrary fallback;
- text fitting measures mixed text character by character with the latin and ea metrics.

## Overflow policy: split, not shrink (round 2)

- body ladder floor is 16 pt. If the bullets do not fit at the floor, the longest fitting
  prefix stays on the slide and the remainder goes to a continuation slide with the same
  layout, title `… (cont.)`, same notes/evidence;
- the number of continuation slides counts toward `max_slides`;
- a single bullet that cannot fit at the floor is flagged `overflow`;
- `slide_plan.effective.json` lists the final slide sequence and is what verification uses.

## Captions, tables, placeholders fallback (round 2)

- **captions**: a figure with `label`/`caption` gets a caption box under the picture;
  labels are collected in `figure_numbers` for the numbering audit;
- **tables**: plan `table: {columns, rows, label, caption}` → native table in the content
  area / placeholder geometry, header bold, font from the table ladder 18→10 pt, optional
  caption;
- **fallback**: a missing title/body/subtitle placeholder is replaced by a text box in the
  safe area and recorded under `fallbacks` (`placeholder`, `kind`, `box`, `font_pt`).


## Round 3: charts, two columns, cover fit, decorations

- **Native charts** (`chart` in the plan): bar/column/bar_horizontal/line/pie/doughnut/scatter
  built with python-pptx; series use theme accents in order, pie/doughnut colour points;
  legend bottom & outside, only when several series or pie; axis titles and tick sizes from
  `font_pt`; data labels + number format; caption box + `chart_numbers`; errors recorded per
  chart. Layout: bullets take 46 % left, chart 54 % right; figure+chart split 50/50; table+chart
  split 50/50.
- **Two-column bullets** (`columns`): the adapter prefers a two-content layout (name contains
  "title", ≥2 content placeholders), fills both content placeholders with independent
  size-ladder fits; if only one placeholder exists or the slide has side content the lists
  are merged and the fallback is recorded.
- **Cover fit** (`figure.fit`): "contain" (default) keeps the whole image; "cover" fills the
  container and centre-crops the excess; crop amounts recorded; verification/audit use the
  visible aspect.
- **Decorations**: layout/master non-placeholder shapes (excluding background-sized ones) are
  recorded as `decorations`; the fallback safe area shrinks away from top/bottom bands and
  left/right strips; the audit reports any overlap with an added shape.
- **Caption height**: caption boxes are 0.52 in when the caption is longer than 48 characters
  (two lines), 0.34 in otherwise; the space is subtracted from the figure/table/chart box.
