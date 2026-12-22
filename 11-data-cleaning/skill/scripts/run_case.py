#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Entry point: read /input, clean every table it finds, write /app/output.

Usage:
    python run_case.py --input /input --out /app/output
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import platform
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from clean import clean_table, write_outputs  # noqa: E402
from report import render_report, self_check  # noqa: E402
from sidefiles import classify_files, load_dictionary, load_rules  # noqa: E402
import readiness as rd  # noqa: E402
from tableio import read_table  # noqa: E402

CONTRACT_HINTS = [
    ("clean", "cleaned.csv"), ("清洗", "cleaned.csv"),
    ("report", "report.md"), ("质量", "report.md"), ("质量报告", "report.md"),
    ("issue", "issues.csv"), ("问题", "issues.csv"),
    ("field", "field_report.json"), ("字段", "field_report.json"),
    ("rule", "rules.json"), ("规则", "rules.json"),
    ("log", "run.log"), ("日志", "run.log"),
    ("uncertain", "uncertainty.json"), ("不确定", "uncertainty.json"),
    ("raw", "raw"), ("原始", "raw"),
    ("duplicate", "duplicates.csv"), ("重复", "duplicates.csv"),
    ("convert", "conversions.csv"), ("单位", "conversions.csv"),
    ("cell", "cell_status.csv"), ("状态", "cell_status.csv"),
]


def load(payload: dict, path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return payload


def pick_contract_fields(case: dict) -> list[str]:
    contract = case.get("output_contract") or case.get("outputContract")
    if isinstance(contract, dict):
        return list(contract.keys())
    if isinstance(contract, list):
        return [str(item) for item in contract]
    return []


def map_contract(fields: list[str], files: dict) -> dict:
    mapped = {}
    for field in fields:
        lowered = field.lower()
        target = None
        for hint, artifact in CONTRACT_HINTS:
            if hint in lowered:
                target = artifact
                break
        if target is None:
            target = "report.md"
        mapped[field] = {"file": target, "note": f"produced by the cleaning skill ({field})"}
    return mapped


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=Path("/input"))
    parser.add_argument("--out", type=Path, default=Path("/app/output"))
    parser.add_argument("--case", type=Path, default=None)
    args = parser.parse_args(argv)

    started = time.time()
    input_dir = args.input if args.input.exists() else Path("/app/input")
    out_dir = args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    log_lines: list[str] = []

    def log(message: str) -> None:
        stamp = dt.datetime.now().strftime("%H:%M:%S")
        log_lines.append(f"{stamp} {message}")
        print(f"[clean] {message}", file=sys.stderr)

    case_path = args.case or (input_dir / "case.json")
    case = load({}, case_path) if case_path.exists() else {}
    case_id = str(case.get("case_id") or case.get("id") or input_dir.name or "case")
    log(f"case_id={case_id} input={input_dir}")

    discovered = classify_files(input_dir) if input_dir.exists() else {
        "tables": [], "dictionaries": [], "rules": [], "workorders": [], "other": []}
    log(f"tables={[p.name for p in discovered['tables']]} "
        f"dictionaries={[p.name for p in discovered['dictionaries']]} "
        f"rules={[p.name for p in discovered['rules']]}")

    dictionary: dict[str, dict] = {}
    for path in discovered["dictionaries"]:
        try:
            payload = load_dictionary(path)
            dictionary.update(payload.get("fields") or {})
        except Exception as error:  # noqa: BLE001
            log(f"dictionary {path.name} unreadable: {error}")
    rules_config: dict = {}
    rule_texts: list[str] = []
    for path in discovered["rules"]:
        try:
            payload = load_rules(path)
            config = payload.get("config") or {}
            for key, value in config.items():
                if key in ("units", "ranges") and isinstance(value, dict):
                    rules_config.setdefault(key, {}).update(value)
                else:
                    rules_config[key] = value
            if payload.get("text"):
                rule_texts.append(payload["text"])
        except Exception as error:  # noqa: BLE001
            log(f"rules {path.name} unreadable: {error}")
    for path in discovered["workorders"]:
        try:
            rule_texts.append(path.read_text(encoding="utf-8", errors="replace"))
        except Exception:  # noqa: BLE001
            pass
    workorder_text = "\n".join(rule_texts)

    # raw snapshot of every input file we read
    raw_dir = out_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    sources = []
    for path in (discovered["tables"] + discovered["dictionaries"] + discovered["rules"]
                 + [p for p in [case_path] if p and p.exists()]):
        try:
            target = raw_dir / path.name
            shutil.copyfile(path, target)
            import hashlib
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            sources.append({"name": path.name, "sha256": digest,
                            "bytes": path.stat().st_size, "path": str(path)})
        except Exception as error:  # noqa: BLE001
            log(f"raw copy failed for {path.name}: {error}")

    tables = [path for path in discovered["tables"]
              if path.name.lower() not in ("case.json", "task.json", "metadata.json")]
    if not tables:
        result = {
            "schema": "data-cleaning/result/1.0", "case_id": case_id, "status": "failed",
            "results": {}, "sources": sources, "uncertainty": [],
            "limits": ["no table file was found under the input directory"],
            "change_records": [], "run": {"started": dt.datetime.now().isoformat(),
                                          "wall_s": round(time.time() - started, 2)},
        }
        (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1),
                                             encoding="utf-8")
        (out_dir / "run.log").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
        return 1

    tables_sorted = sorted(tables, key=lambda p: p.stat().st_size, reverse=True)
    cleaned_reports = []
    all_sources = list(sources)
    contract_files: dict = {}
    total_before = total_after = total_cells = 0
    limits: list[str] = []
    uncertainty: list[dict] = []
    change_log: list[dict] = []
    cleaned_tables: list[dict] = []

    for index, path in enumerate(tables_sorted):
        table = read_table(path)
        if not table.get("columns"):
            limits.append(f"table {path.name} has no readable header")
            continue
        text_meta = table.get("text_meta") or {}
        for repair in text_meta.get("repairs") or []:
            change_log.append({"kind": "storage_repair", "file": path.name, **repair})
        cleaned = clean_table(table, dictionary, rules_config)
        for item in cleaned["issues"]:
            if item["issue"].startswith("missing:"):
                uncertainty.append({"field": item["field"], "issue": item["issue"],
                                    "count": item["count"],
                                    "note": "left as-is; no imputation performed"})
        if cleaned["decimal_comma"]:
            change_log.append({"kind": "format", "file": path.name,
                               "detail": "decimal comma detected and parsed"})
        if cleaned["duplicates"]:
            change_log.append({"kind": "deduplicate", "file": path.name,
                               "groups": len(cleaned["duplicates"]),
                               "dropped": cleaned["duplicates_dropped"]})
        for item in cleaned["conversions"]:
            change_log.append({"kind": "unit_conversion", "file": path.name, **item})
        suffix = "" if index == 0 else f"_{index + 1}"
        sub_dir = out_dir if index == 0 else out_dir / f"table{index + 1}"
        files = write_outputs(cleaned, sub_dir)
        table_changes = rd.changes_from_cells(cleaned["cells"])
        with (sub_dir / "changes.csv").open("w", encoding="utf-8", newline="") as handle:
            import csv as _csv
            writer = _csv.DictWriter(handle, fieldnames=["row", "field", "raw", "cleaned",
                                                        "change", "status", "category",
                                                        "unit_in", "unit_out", "note"],
                                     extrasaction="ignore")
            writer.writeheader()
            for item in table_changes:
                writer.writerow(item)
        table_readiness = rd.build_readiness(cleaned["cleaned_rows"], cleaned["columns"],
                                             cleaned["field_report"], dictionary,
                                             cleaned["cells"], rules_config)
        (sub_dir / "readiness.json").write_text(
            json.dumps(table_readiness, ensure_ascii=False, indent=1), encoding="utf-8")
        cleaned_tables.append({"name": path.name, "columns": cleaned["columns"],
                               "rows": cleaned["cleaned_rows"], "rows_after":
                               cleaned["rows_after"],
                               "key_columns": cleaned["key_columns"],
                               "field_report": cleaned["field_report"],
                               "changes": len(table_changes),
                               "readiness": table_readiness})
        total_before += cleaned["rows_before"]
        total_after += cleaned["rows_after"]
        total_cells += len(cleaned["cells"])
        cleaned_reports.append({"file": path.name, "rows_before": cleaned["rows_before"],
                                "rows_after": cleaned["rows_after"],
                                "fields": len(cleaned["columns"]),
                                "output": str(sub_dir.relative_to(out_dir)),
                                "field_report": cleaned["field_report"],
                                "issues": cleaned["issues"],
                                "duplicates": cleaned["duplicates"],
                                "duplicates_dropped": cleaned["duplicates_dropped"],
                                "conversions": cleaned["conversions"],
                                "key_columns": cleaned["key_columns"],
                                "decimal_comma": cleaned["decimal_comma"],
                                "delimiter": cleaned["delimiter"],
                                "columns": cleaned["columns"]})
        if index == 0:
            contract_files = files
        log(f"cleaned {path.name}: {cleaned['rows_before']} -> {cleaned['rows_after']} rows, "
            f"{len(cleaned['conversions'])} conversions, "
            f"{cleaned['duplicates_dropped']} duplicates dropped")

    main = cleaned_reports[0] if cleaned_reports else None
    check = self_check(out_dir) if main else {"status": "failed", "checks": {}, "mismatches": []}
    meta = {"inputs": [{"name": s["name"], "sha256": s["sha256"], "bytes": s["bytes"],
                        "encoding": ""} for s in all_sources],
            "limits": limits, "uncertainty": [f"{item['field']} {item['issue']} x{item['count']}"
                                              for item in uncertainty[:20]]}
    if main and rule_texts:
        meta["limits"].append("workorder/rules text was read but only structured rules are "
                              "applied automatically; see report.md for the exact policy")
    report_text = render_report(meta, {
        "columns": main["columns"] if main else [],
        "rows_before": total_before, "rows_after": total_after,
        "key_columns": main["key_columns"] if main else [],
        "delimiter": main["delimiter"] if main else ",",
        "decimal_comma": main["decimal_comma"] if main else False,
        "field_report": main["field_report"] if main else {},
        "duplicates": main["duplicates"] if main else [],
        "duplicates_dropped": main["duplicates_dropped"] if main else 0,
        "conversions": main["conversions"] if main else [],
    }, check) if main else "# Data cleaning report\n\nNo table could be cleaned.\n"
    (out_dir / "report.md").write_text(report_text, encoding="utf-8")
    alignment = rd.align_tables(cleaned_tables)
    aligned_file = None
    if alignment.get("mode") in ("stack", "join") and alignment.get("rows"):
        aligned_file = "aligned.csv"
        columns = alignment.get("columns") or []
        with (out_dir / aligned_file).open("w", encoding="utf-8", newline="") as handle:
            import csv as _csv
            fieldnames = list(columns)
            for extra in ("_source_table", "_row_id", "_qc_status",
                          "_cross_table_duplicate", "_matched_all_tables"):
                if any(extra in row for row in alignment["rows"]):
                    fieldnames.append(extra)
            writer = _csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
            writer.writeheader()
            for row in alignment["rows"]:
                writer.writerow(row)
    cross_table = {key: value for key, value in alignment.items() if key not in ("rows", "columns")}
    cross_table["aligned_file"] = aligned_file
    (out_dir / "cross_table.json").write_text(
        json.dumps(cross_table, ensure_ascii=False, indent=1), encoding="utf-8")
    environment = rd.environment(all_sources)
    (out_dir / "environment.json").write_text(
        json.dumps(environment, ensure_ascii=False, indent=1), encoding="utf-8")
    main_changes = cleaned_tables[0]["changes"] if cleaned_tables else 0
    main_readiness = cleaned_tables[0]["readiness"] if cleaned_tables else {}
    extra_lines = ["", "## 6. 单元格变化清单", "",
                   f"- 共 {main_changes} 个单元格的值文本或单位被改写；逐条见 `changes.csv`"
                   f"（raw → cleaned、动作、状态、类别、单位前/后）。缺失/无效单元格保持原文，"
                   f"不列入变化清单，只在 `cell_status.csv` 与 `issues.csv` 中标注。", ""]
    readiness = main_readiness or {}
    if readiness:
        extra_lines += ["## 7. 统计与图表准备度（readiness.json）", ""]
        extra_lines.append(f"- 行数 {readiness.get('rows')}；组候选列："
                           f"{', '.join(readiness.get('group_candidates') or []) or '无'}。")
        for name, entry in (readiness.get("fields") or {}).items():
            if entry.get("kind") != "numeric" or entry.get("n_valid") is None:
                continue
            if entry.get("pooled") is False and entry.get("subgroups"):
                parts = "；".join(
                    f"{level} n={sub.get('n_valid')} mean={sub.get('mean')} {sub.get('unit')}"
                    for level, sub in entry["subgroups"].items())
                extra_lines.append(f"- `{name}`（{len(entry.get('units') or [])} 种单位，"
                                   f"按 {entry.get('subgroup_column')} 分组、不合并汇总）：{parts}")
            else:
                extra_lines.append(
                    f"- `{name}`：n={entry['n_valid']}，mean={entry.get('mean')}，"
                    f"sd={entry.get('sd')}，skew={entry.get('skew')}，"
                    f"IQR 异常值 {entry.get('outliers_iqr')}，"
                    f"缺失率 {entry.get('missing_rate')}")
        for item in readiness.get("chart_candidates") or []:
            extra_lines.append(f"- 建议图型：{item.get('chart')}（{item.get('reason')}）")
        for item in (readiness.get("warnings") or [])[:12]:
            extra_lines.append(f"- 提示：{item}")
        extra_lines.append("")
    extra_lines += ["## 8. 跨表对齐（cross_table.json）", "",
                    f"- 模式：{cross_table.get('mode')}；键：{cross_table.get('keys') or '无'}；"
                    f"表数：{len(cross_table.get('tables') or [])}。"]
    if cross_table.get("mode") == "stack":
        extra_lines.append(f"- 堆叠后行数 {cross_table.get('aligned_rows')}；跨表重复键 "
                           f"{cross_table.get('duplicates', {}).get('count')} 个（已标记，不删除）。")
    elif cross_table.get("mode") == "join":
        extra_lines.append(f"- 外连接后行数 {cross_table.get('aligned_rows')}；所有表都匹配的键 "
                           f"{cross_table.get('matched')}；仅出现在单表的键 "
                           f"{cross_table.get('only_in')}。")
    if cross_table.get("note"):
        extra_lines.append(f"- {cross_table['note']}")
    extra_lines += ["", "## 9. 环境与可复现", "",
                    f"- 工具版本 {environment.get('tool')}，Python {environment.get('python')}；"
                    f"seed={environment.get('seed')}（deterministic={environment.get('deterministic')}）；"
                    f"依赖：{ {k: v for k, v in (environment.get('modules') or {}).items()} }。", ""]
    report_text = report_text.rstrip() + "\n\n" + "\n".join(extra_lines) + "\n"
    (out_dir / "report.md").write_text(report_text, encoding="utf-8")
    (out_dir / "run.log").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    (out_dir / "uncertainty.json").write_text(
        json.dumps({"schema": "data-cleaning/uncertainty/1.0", "items": uncertainty,
                    "limits": limits, "no_imputation": True}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    with (out_dir / "change_log.jsonl").open("w", encoding="utf-8") as handle:
        for item in change_log:
            handle.write(json.dumps(item, ensure_ascii=False) + "\n")

    contract_fields = pick_contract_fields(case)
    results = map_contract(contract_fields, contract_files) if contract_fields else {}
    results.update({"cleaned_table": "cleaned.csv", "quality_report": "report.md",
                    "field_report": "field_report.json", "issues": "issues.csv",
                    "cell_status": "cell_status.csv", "duplicates": "duplicates.csv",
                    "conversions": "conversions.csv", "rules": "rules.json",
                    "change_log": "change_log.jsonl", "raw_snapshot": "raw/",
                    "uncertainty": "uncertainty.json", "log": "run.log",
                    "changes": "changes.csv", "readiness": "readiness.json",
                    "cross_table": "cross_table.json",
                    "aligned": aligned_file or None,
                    "environment": "environment.json"})
    status = "success" if check.get("status") != "fail" and main else "partial"
    if not main:
        status = "failed"
    result = {
        "schema": "data-cleaning/result/1.0",
        "case_id": case_id,
        "status": status,
        "output_contract": case.get("output_contract"),
        "results": results,
        "stats": {"tables": len(cleaned_reports), "rows_before": total_before,
                  "rows_after": total_after, "cells": total_cells,
                  "duplicates_dropped": sum(item["duplicates_dropped"] for item in cleaned_reports),
                  "conversions": sum(len(item["conversions"]) for item in cleaned_reports),
                  "columns": len(main["columns"]) if main else 0},
        "tables": [{"file": item["file"], "rows_before": item["rows_before"],
                    "rows_after": item["rows_after"], "fields": item["fields"],
                    "output": item["output"]} for item in cleaned_reports],
        "sources": sources,
        "uncertainty": [{"kind": "missing", **item} for item in uncertainty],
        "limits": limits,
        "change_records": change_log[:200],
        "changes": {"cells_changed": sum(item["changes"] for item in cleaned_tables),
                    "file": "changes.csv"},
        "readiness": {"rows": main_readiness.get("rows"),
                      "fields": len(main_readiness.get("fields") or {}),
                      "group_candidates": main_readiness.get("group_candidates"),
                      "chart_candidates": main_readiness.get("chart_candidates"),
                      "warnings": (main_readiness.get("warnings") or [])[:20],
                      "file": "readiness.json"},
        "cross_table": cross_table,
        "environment": environment,
        "self_check": check,
        "run": {"started": dt.datetime.now().isoformat(),
                "wall_s": round(time.time() - started, 2),
                "python": platform.python_version(), "tool": "data-cleaning-skill/1.1"},
    }
    (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    log(f"done status={status} rows={total_before}->{total_after} self_check={check['status']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
