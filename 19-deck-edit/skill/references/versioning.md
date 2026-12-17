# Versions, diffs and rollback

## Snapshots

```
versions/v0.pptx     the deck as received (only written once, when the input deck first)
versions/v2.pptx     after the operation list of edit_plan with version "v2"
versions/v3.pptx     next edit round ...
```

Each snapshot is byte-compared and hashed (sha256) in `history.json`.

## history.json entry

```json
{"version": "v2", "file": "versions/v2.pptx",
 "sha256": "…", "slides": 5, "timestamp": "…",
 "note": "group-meeting edit: tighter title, take-home slide",
 "operations": [{"op": "set_title", "detail": {"slide": 2, "text_len": 58}}, …],
 "diff": {"slides_before": 4, "slides_after": 5,
          "changed": [{"slide": 2, "changes": [{"field": "title", "before": "…", "after": "…"}]}]}}
```

Stale history (from a different input deck) is discarded automatically: the first entry's
sha256 must equal the current input deck, otherwise `history.json` is restarted.

## Diff files

`diff_<version>.json` has the structured slide-level diff; `diff_<version>.md` is the same in
readable form: slide number and field (`title`, `body`, `notes`, `pictures`) with before and
after (`null` = slide absent in that version).

## Rollback

```
{"op": "rollback", "version": "v1"}
```

copies `versions/v1.pptx` over the working deck (all later operations then apply to that
state). Rollback does not delete newer snapshots, so any version stays restorable by copying
it manually.
