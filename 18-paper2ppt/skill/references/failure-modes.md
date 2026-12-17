# Failure modes

| situation | behaviour |
|---|---|
| no paper file in the input | `status: failed`; limit names the cause |
| scanned PDF (no text layer) | extraction returns empty pages text → sections/captions empty; run OCR first and pass the OCR text (`.md`/`.txt`) |
| encrypted PDF | extraction raises; recorded in `run.log`; result partial |
| no `slide_plan.json` | extraction runs and `slide_plan.template.json` is written; build/verify skipped (partial) |
| plan without evidence on a slide | `evidence_ok` false for that slide; validation fails, listed |
| quote not found | evidence unresolved (checked on the cited page, then whole paper) |
| figure/table label not in captions | evidence unresolved |
| number not in the paper | listed in `numbers_unknown`; validation fails |
| notes empty / copy of bullets | `notes_ok` false; validation fails |
| template lacks a content placeholder | bullets are not written; slide still built with title; picture placed below title |
| figure path missing | slide built without picture; `build_report.json` shows `figure: false` |
| more slides than `max_slides` | excess dropped, `truncated` reported |
| LibreOffice absent | no render dir; `limits` records it; deck is still valid |
| invalid `slide_plan.json` | build fails; run.log shows the error; status partial |
