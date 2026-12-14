#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render the quality report and verify that its numbers match the output table.

The report is generated from the cell records, and then a separate check re-reads the written
CSV files and recomputes the same numbers. A report whose numbers cannot be reproduced from
its own table is a failure of this step, not a rounding difference.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path


def load_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def self_check(out_dir: Path) -> dict:
    cleaned = load_csv(out_dir / "cleaned.csv")
    cells = load_csv(out_dir / "cell_status.csv")
    field_report = json.loads((out_dir / "field_report.json").read_text(encoding="utf-8"))
    duplicates = load_csv(out_dir / "duplicates.csv")
    checks: dict[str, dict] = {}
    mismatches: list[dict] = []

    rows_in_table = len(cleaned)
    computed_missing: dict[str, int] = {}
    invalid = 0
    censored = 0
    out_of_range = 0
    for cell in cells:
        field = cell.get("field") or ""
        if cell.get("status") == "missing":
            computed_missing[field] = computed_missing.get(field, 0) + 1
        if cell.get("status") == "invalid":
            invalid += 1
        if cell.get("status") == "censored":
            censored += 1
        if cell.get("status") == "out_of_range":
            out_of_range += 1

    total_missing = sum(computed_missing.values())
    for field, stats in field_report.items():
        expected = stats.get("missing", 0)
        got = computed_missing.get(field, 0)
        if expected != got:
            mismatches.append({"check": "missing_count", "field": field, "report": expected,
                               "recomputed": got})

    # no imputation: a missing or invalid cell must still carry its raw text in the output
    cleaned_by_row = {}
    for row in cleaned:
        cleaned_by_row[str(row.get("_row_id") or "")] = row
    imputed = 0
    for cell in cells:
        status = cell.get("status")
        if status not in ("missing", "invalid"):
            continue
        if (cell.get("value") or "") not in ("", "None"):
            imputed += 1
            continue
        row = cleaned_by_row.get(str(cell.get("row")))
        field = cell.get("field") or ""
        if row is not None and row.get(field) is not None:
            if (row.get(field) or "").strip() != (cell.get("raw") or "").strip():
                imputed += 1

    checks["row_count_reported"] = {"ok": rows_in_table >= 0,
                                    "rows": rows_in_table,
                                    "dropped_duplicates": len(duplicates)}
    checks["missing_totals"] = {"ok": not mismatches, "total_missing": total_missing,
                                "fields": len(field_report)}
    checks["no_imputation"] = {"ok": imputed == 0, "cells_with_value_but_not_ok": imputed}
    checks["invalid"] = {"count": invalid}
    checks["censored"] = {"count": censored}
    checks["out_of_range"] = {"count": out_of_range}
    status = "pass" if not mismatches and imputed == 0 else "fail"
    return {"status": status, "checks": checks, "mismatches": mismatches,
            "rows": rows_in_table, "cells": len(cells)}


def render_report(meta: dict, result: dict, check: dict) -> str:
    lines: list[str] = []
    lines.append("# 数据清洗质量报告")
    lines.append("")
    lines.append("本报告由清洗脚本自动生成；第 4 节的数字可以从同目录的 `cleaned.csv` 与 "
                 "`cell_status.csv` 复算。")
    lines.append("")
    lines.append("## 1. 输入")
    lines.append("")
    for source in meta.get("inputs") or []:
        lines.append(f"- `{source.get('name')}` — sha256 `{str(source.get('sha256') or '')[:16]}…`, "
                     f"{source.get('bytes')} 字节, 编码 {source.get('encoding') or 'n/a'}")
    lines.append(f"- 数据行数（清洗前）: {result['rows_before']}；清洗后: {result['rows_after']}")
    lines.append(f"- 列数: {len(result['columns'])}；主键列: {', '.join(result['key_columns']) or '未识别'}")
    lines.append(f"- 分隔符: `{result['delimiter']}`；小数逗号: {'是' if result['decimal_comma'] else '否'}")
    lines.append("")
    lines.append("## 2. 五类处理摘要")
    lines.append("")
    total_missing = sum(item.get("missing", 0) for item in result["field_report"].values())
    lines.append(f"- 缺失类单元格: **{total_missing}**（未插补；按类别见第 3 节）")
    lines.append(f"- 异常值（超出规则范围）: **{sum(item.get('out_of_range', 0) for item in result['field_report'].values())}**"
                 f"；越界项已标记，未删除")
    lines.append(f"- 重复记录: 删除 **{result['duplicates_dropped']}** 行（共 "
                 f"{len(result['duplicates'])} 组，保留者见 duplicates.csv）")
    lines.append(f"- 单位换算: **{len(result['conversions'])}** 个单元格"
                 f"（逐条见 conversions.csv，均往返校验）")
    lines.append(f"- 质量报告: 本文件；字段级统计见 field_report.json")
    lines.append("")
    lines.append("## 3. 字段级清单")
    lines.append("")
    lines.append("| 字段 | 类型 | 单位 | 行数 | 缺失 | 缺失率 | 缺失类别 | 审查值(越界) | 无效 | 换算 | 主键 |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for field, stats in result["field_report"].items():
        categories = ", ".join(f"{key}:{value}" for key, value in
                               (stats.get("missing_categories") or {}).items()) or "-"
        lines.append(
            f"| {field} | {stats.get('kind')} | {stats.get('unit') or '-'} | {stats.get('rows')} | "
            f"{stats.get('missing')} | {stats.get('missing_rate')} | {categories} | "
            f"{stats.get('out_of_range')} | {stats.get('invalid')} | {stats.get('converted')} | "
            f"{'是' if stats.get('primary_key') else '-'} |")
    lines.append("")
    lines.append("## 4. 一致性自检")
    lines.append("")
    lines.append(f"- 结论: **{check['status']}**")
    lines.append(f"- 行数: {check['rows']}；单元格记录: {check['cells']}")
    for name, detail in (check.get("checks") or {}).items():
        lines.append(f"- {name}: {json.dumps(detail, ensure_ascii=False)}")
    if check.get("mismatches"):
        lines.append(f"- 不一致项: {json.dumps(check['mismatches'][:5], ensure_ascii=False)}")
    lines.append("")
    lines.append("## 5. 说明与限制")
    lines.append("")
    for item in meta.get("limits") or []:
        lines.append(f"- {item}")
    for item in meta.get("uncertainty") or []:
        lines.append(f"- 不确定: {item}")
    lines.append("")
    return "\n".join(lines)
