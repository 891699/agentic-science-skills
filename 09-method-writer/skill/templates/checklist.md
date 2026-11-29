# 六要素检查表（方法章节）

Fill one row per element. `source` names the material the value came from; `status` is one of
`stated` (the paper gives it), `unavailable` (the paper is silent) or `conflict` (two
materials disagree). A row that stays `unavailable` must also appear in the follow-up list.

| element | what it covers | required | status | source | note |
|---|---|---|---|---|---|
| steps | the procedure, in order | yes | | | |
| settings | training and evaluation conditions | yes | | | |
| parameters | values with units | yes | | | |
| data | dataset name, version, split | yes | | | |
| controls | ablations and comparisons | yes | | | |
| repro | seeds, hardware, runtime, code | yes | | | |

## How to use it

1. Fill the table before writing prose; the prose then only states what the table holds.
2. Every `stated` row must carry a `source` (fact id, page or file plus line).
3. Every `unavailable` row becomes a question in `follow_up.md`; do not soften it into prose.
4. A `conflict` row keeps both values and names both sources.
