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
