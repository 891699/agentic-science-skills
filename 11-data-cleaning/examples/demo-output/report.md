# 数据清洗质量报告

本报告由清洗脚本自动生成；第 4 节的数字可以从同目录的 `cleaned.csv` 与 `cell_status.csv` 复算。

## 1. 输入

- `case.json` — sha256 `1e9ab6e10d1bc3d4…`, 307 字节, 编码 n/a
- `measurements.csv` — sha256 `04c83080e0f1191a…`, 1111 字节, 编码 n/a
- `dictionary.csv` — sha256 `b0330006915be5cc…`, 261 字节, 编码 n/a
- `rules.json` — sha256 `ff6c1372131167c2…`, 404 字节, 编码 n/a
- `case.json` — sha256 `1e9ab6e10d1bc3d4…`, 307 字节, 编码 n/a
- 数据行数（清洗前）: 26；清洗后: 25
- 列数: 6；主键列: sample_id, metric, date
- 分隔符: `;`；小数逗号: 是

## 2. 五类处理摘要

- 缺失类单元格: **15**（未插补；按类别见第 3 节）
- 异常值（超出规则范围）: **2**；越界项已标记，未删除
- 重复记录: 删除 **1** 行（共 1 组，保留者见 duplicates.csv）
- 单位换算: **2** 个单元格（逐条见 conversions.csv，均往返校验）
- 质量报告: 本文件；字段级统计见 field_report.json

## 3. 字段级清单

| 字段 | 类型 | 单位 | 行数 | 缺失 | 缺失率 | 缺失类别 | 审查值(越界) | 无效 | 换算 | 主键 |
|---|---|---|---|---|---|---|---|---|---|---|
| sample_id | text | - | 26 | 0 | 0.0 | - | 0 | 0 | 0 | 是 |
| metric | text | - | 26 | 0 | 0.0 | - | 0 | 0 | 0 | 是 |
| value | numeric | - | 26 | 8 | 0.3077 | not_detected:3, missing_sentinel:2, not_reported:2, missing_empty:1 | 2 | 0 | 2 | - |
| unit | text | - | 26 | 7 | 0.2692 | missing_empty:7 | 0 | 0 | 0 | - |
| date | date | - | 26 | 0 | 0.0 | - | 0 | 0 | 0 | 是 |
| site | text | - | 26 | 0 | 0.0 | - | 0 | 0 | 0 | - |

## 4. 一致性自检

- 结论: **pass**
- 行数: 25；单元格记录: 156
- row_count_reported: {"ok": true, "rows": 25, "dropped_duplicates": 1}
- missing_totals: {"ok": true, "total_missing": 15, "fields": 6}
- no_imputation: {"ok": true, "cells_with_value_but_not_ok": 0}
- invalid: {"count": 0}
- censored: {"count": 2}
- out_of_range: {"count": 2}
- changes_match_cleaned: {"ok": true, "changes": 20, "mismatches": []}
- readiness_recomputable: {"ok": true, "fields": 6, "mismatches": []}
- alignment_consistent: {"ok": true, "mode": null, "mismatches": []}

## 5. 说明与限制

- workorder/rules text was read but only structured rules are applied automatically; see report.md for the exact policy
- 不确定: unit missing:missing_empty x7
- 不确定: value missing:not_detected x3
- 不确定: value missing:missing_sentinel x2
- 不确定: value missing:not_reported x2
- 不确定: value missing:missing_empty x1


## 6. 单元格变化清单

- 共 20 个单元格的值文本或单位被改写；逐条见 `changes.csv`（raw → cleaned、动作、状态、类别、单位前/后）。缺失/无效单元格保持原文，不列入变化清单，只在 `cell_status.csv` 与 `issues.csv` 中标注。

## 7. 统计与图表准备度（readiness.json）

- 行数 25；组候选列：site。
- `value`（3 种单位，按 metric 分组、不合并汇总）：NO2 n=4 mean=8.98925 ppb；PM2.5 n=5 mean=254.54 µg/m3；SO2 n=3 mean=2.233333 µg/m3；pH n=4 mean=9.25 
- 建议图型：small multiples: one box + strip per subgroup, each panel with its own y-axis unit（the numeric column carries more than one unit; one shared axis would mix units, so each subgroup is drawn on its own axis）
- 提示：value: missing rate 30.77%; values were not imputed, so downstream n is smaller
- 提示：value: values carry 3 different units (mg/m3, ppb, µg/m3); statistics are reported per subgroup (metric) and are not pooled
- 提示：value: 2 censored value(s) kept with their bound; they are excluded from the numeric summary

## 8. 跨表对齐（cross_table.json）

- 模式：single；键：['sample_id', 'metric', 'date']；表数：1。
- one table only: nothing to align

## 9. 环境与可复现

- 工具版本 data-cleaning-skill/1.1，Python 3.14.7；seed=None（deterministic=True）；依赖：{'openpyxl': None, 'pandas': None, 'chardet': None, 'charset_normalizer': None}。

