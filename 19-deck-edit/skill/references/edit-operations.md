# Edit operations

All operations are applied in order to the working copy of the deck; slide indices are
1-based and refer to the deck **at the moment the operation runs** (so a delete changes the
indices of later slides).

| op | fields | effect |
|---|---|---|
| `set_title` | `slide`, `text` | replaces the title placeholder text (auto-fit; 24 pt only when > 80 chars) |
| `set_bullets` | `slide`, `bullets` (strings or `{text, level}`) | replaces the content placeholder paragraphs; requires a body/object placeholder |
| `set_notes` | `slide`, `notes` | replaces the speaker notes |
| `replace_text` | `slide` (index or `"all"`), `old`, `new` | replaces text inside runs on that slide (or all slides); if the old string spans runs, the paragraph is rewritten and the count of hits recorded |
| `set_figure` | `slide`, `path`, optional `crop` | removes existing pictures on the slide and places the new picture (content area, aspect ratio kept) |
| `add_slide` | `after`, `layout`, `title`, optional `bullets`, `figure`, `notes` | adds a slide using the template layout and inserts it after the given index (`0` = first) |
| `delete_slide` | `slide` | removes the slide and its relationship |
| `duplicate_slide` | `slide`, `after` | new slide with the same layout, copies title/body/notes — **pictures are not copied** |
| `move_slide` | `slide`, `to` | moves a slide to a new position |
| `rollback` | `version` | copies `versions/<version>.pptx` over the working deck, then continues |

## Failure semantics

The first failing operation stops the list. Nothing is saved as the new version, the error is
written to `edit_report.json` (`operations[i].error`), and the previous snapshot stays the
deliverable. `deck_edit.py` exits non-zero in that case.

## Picture placement

A picture goes into the content placeholder when there is one: if the placeholder has text it
is narrowed to 48 % and the picture takes the right 48 %; if it is empty it is replaced by the
picture. Without a content placeholder the picture is placed below the title (84 % width).

## Not provided

- changing master/layout/theme/colours/fonts (deliberately — that would break the template);
- translating text (the agent writes the new text);
- adding charts from data (use `set_figure` with a prepared image, or rebuild with a script);
- picture duplication across `duplicate_slide`.


## Round 2 operations

| op | fields | effect |
|---|---|---|
| `add_bullets` | `slide`, `bullets` | appends paragraphs to the body placeholder |
| `remove_bullet` | `slide`, `text` | drops body paragraphs containing the text |
| `delete_notes` | `slide` | clears the notes |
| `set_footer` | `slide` (`"all"` or index), `text` | sets the footer placeholder text |

- `replace_text` also searches table cells and speaker notes;
- `duplicate_slide` copies pictures (blob, position, size, crop) as well as title/body/notes;
- `add_slide` accepts `evidence`, used by the effective plan;
- after the operations, missing layout FOOTER / SLIDE_NUMBER placeholders are cloned onto
  every slide (`ensure_layout_elements`, default true; counts in `edit_report.json`);
- slide lineage is tracked through add/delete/move/duplicate and written to
  `edit_report.json.lineage`, `history.json[*].lineage`, and (with `--plan`)
  `slide_plan.effective.json`, which maps each final slide to its source spec for evidence
  verification.


## Round 3: charts and tables

| op | fields | effect |
|---|---|---|
| `set_chart` | `slide`, `chart` (or top-level `type`/`categories`/`series`/`title`/`x_title`/`y_title`/`legend`/`data_labels`/`number_format`/`gap_width`), `index` | replaces the nth chart of the slide in its box, or adds one in the content placeholder; native chart from plan data, theme accents |
| `set_chart_data` | `slide`, `series` (`[{name, values}]`; scatter `[{name, x, values}]`), `categories` (optional), `chart_index` | replaces the chart data in place, keeping the chart object and its formatting |
| `set_table` | `slide`, `columns`, `rows`, `table_index` | replaces the nth table in its box (bold header, fitted font) |
| `set_table_cell` | `slide`, `row`, `col`, `text`, `table_index` | edits one cell; `row`/`col` are 1-based, header is row 1 |

- `add_slide` accepts `table` and `chart`; with bullets the side area narrows to 46 %.
- `duplicate_slide` copies charts (category and scatter, re-created from data), tables,
  pictures and non-placeholder text boxes (caption boxes) — paragraph font sizes are kept;
  `after` is the 1-based slide index to insert after (default: right after the source).
- slide-number placeholders are renumbered to the final index after add/delete/move/duplicate;
  real slide-number fields are untouched.
