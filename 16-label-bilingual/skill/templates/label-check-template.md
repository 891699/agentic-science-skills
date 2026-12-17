# 标签核对表（模板）

> 由 `scripts/run_case.py` 生成 `label_check.json` 与 `validation.json`；每个标签一行，
> 说明原文字、新文字（请求的语言版本）、是否适配、字号与状态。

| id | 对象/位置 | 原文字 | 新文字 | 语言 | 行数 | 字号 | 适配 | 状态 |
|---|---|---|---|---|---|---|---|---|
| L1 | 第 1 行标签 | Urin sample | 尿液样本 / Urine sample | bilingual | 2 | 26.6 | 是 | edited |
| L2 | 第 2 行标签 | Concentration (mg/ml) | 浓度 (mg/mL) / Concentration (mg/mL) | bilingual | 2 | 27.6 | 是 | edited |

## 状态取值

- `edited`：已替换并完成排版；
- `unresolved`：缺 bbox / 缺替换文字 / 缺第二种语言且术语表无对应 —— 不猜、不译；
- `fit: false`：最低字号仍放不下（结果降级为 partial）。

## 校验项

- `labels_edited_ok == labels_total`，`unresolved` 为空；
- `all_fit == true`；
- `content_preserved == true`（栅格：盒外像素改动 0；SVG：元素数量与文字节点数不变）；
- 字体：`validation.json.font`，中文/双语需 CJK 字体。
