# Failure modes

| situation | behaviour |
|---|---|
| no paper | evidence/numbers checks skipped and stated in `validation` (nulls), structure/template checks still run |
| no plan and no deck | extraction only; `slide_plan.template.json` written; status partial |
| unknown operation name | that operation fails; list stops; deck stays at the previous version; error in `edit_report.json` |
| slide index out of range | same |
| `set_bullets`/`set_notes` on a slide with no such placeholder | operation fails with "no body placeholder"; use a title-only slide or a text op |
| figure path missing | `set_figure`/`add_slide` fails; deck stays at the previous version |
| template masters/layouts/theme changed | validation failure naming the part |
| theme/run font not installed | validation failure listing the font |
| overflow risk | validation failure naming the slide and frame (`content_complete` equivalent) |
| evidence quote / figure / table not found | validation failure |
| number on a slide not in the paper | validation failure listing it |
| notes missing, too short, or a copy of the slide text | validation failure |
| slide count above `max_slides` | validation failure (delete slides with `delete_slide` and re-verify) |
| LibreOffice absent | deck valid, no `render/`, `limits` states it |
| `replace_text` spanning runs | paragraph rewritten (formatting of extra runs dropped) and counted as one hit — review the diff |
| `duplicate_slide` | pictures are not duplicated (recorded per operation) |
| stale `history.json` | discarded when its v0 sha256 differs from the current input deck |
| edit fails after some operations | no new snapshot is written; the previous one remains the deliverable |
