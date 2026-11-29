# 参数表模板

One row per value the section will state. Keep the unit column explicit: a number without a
unit cannot be checked. `source` is the sentence or file the value came from.

| slot | value | unit | source | confidence | note |
|---|---|---|---|---|---|
| model depth | | layers | | high / medium / low | |
| hidden size | | dim | | | |
| attention heads | | heads | | | |
| parameter count | | parameters | | | |
| corpus | | words / documents | | | |
| batch size | | sequences | | | |
| learning rate | | — | | | |
| warmup | | steps | | | |
| weight decay | | — | | | |
| dropout | | — | | | |
| hardware | | devices | | | |
| training duration | | hours / days | | | |

## Rules

- `confidence` is `high` only when the value appears in a sentence, not in a table caption
  alone.
- The same slot may appear twice with different values (base and large model). Keep both rows
  and add the qualifier to `slot`.
- Do not compute a derived value (for example tokens per step) unless the paper states the
  inputs; a derived number is a new claim.
