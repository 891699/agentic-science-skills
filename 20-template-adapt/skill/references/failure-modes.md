# Failure modes

| situation | behaviour |
|---|---|
| no template in the input | limit recorded, nothing adapted (extraction/profile only if a paper exists) |
| no slide content (no plan, no deck) | limit recorded, extraction/profile only |
| template lacks a content placeholder | bullets cannot be written (holders empty), picture goes to the fallback safe area, recorded |
| template lacks a subtitle placeholder | subtitle skipped, `subtitle_ignored` recorded |
| text does not fit at the floor size | floor size set, slide flagged `overflow` in layout_report and validation |
| figure path missing | figure skipped, `figures[].missing = true` in layout_report |
| footer/slide-number placeholders in template | cloned into every slide as real placeholders (10 pt) |
| missing theme font on this machine | validation failure names the font |
| slide count > `max_slides` | excess dropped, `truncated` reported |
| starting deck only | converted to a plan (text + notes); pictures need explicit paths — recorded as a limit |
| paper only, no content | extraction + plan template only (partial) |
| LibreOffice absent | deck valid, no render, limit recorded |
| evidence quote/table/figure not found | validation failure |
| number on a slide not in the paper | validation failure listing the number |
| master/layout/theme changed | validation failure naming the part |
| title/body size off the ladder | layout audit problem |
| shape outside the slide | layout audit problem |
| stretched picture | layout audit problem |
| render page count/size mismatch or missing titles | layout audit problems |
