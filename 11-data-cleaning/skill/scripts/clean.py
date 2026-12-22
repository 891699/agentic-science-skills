#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The cleaning pipeline: classify, convert, de-duplicate, report, self-check.

Policy decisions implemented here (all written into rules.json):

* Missing, sentinel-coded, invalid and censored cells are **never** imputed. They keep their
  raw text and carry a category so a downstream step can decide.
* Unit conversion happens only between units of the same dimension, and every conversion is
  checked by converting back.
* A duplicate is removed only when a declared or inferred primary key collides; the keeper is
  the row with fewer missing cells, then the earlier row. Every removed row is recorded.
* Per-metric unit and range rules are applied row by row when the table is long-format.
"""

from __future__ import annotations

import csv
import json
import math
import re
from pathlib import Path

from parse_values import clean_string, parse_cell, parse_date, parse_number
from units import convert, dimension_of, normalise_unit, round_trip_ok

ID_LIKE = re.compile(r"(^id$|_id$|^id_|编号|序号|sample|subject|patient|specimen|run|replicate|"
                     r"key|code|name|sample_id|item)", re.I)
METRIC_LIKE = re.compile(r"(metric|indicator|analyte|parameter|variable|field|指标|参数|项目)", re.I)
UNIT_LIKE = re.compile(r"(unit|单位)", re.I)


def split_header_unit(name: str) -> tuple[str, str]:
    match = re.match(r"^\s*(.+?)\s*[\(\[（]\s*([^\)\]）]+?)\s*[\)\]）]\s*$", name)
    if not match:
        return name, ""
    candidate = match.group(2).strip()
    if dimension_of(candidate)[0] or normalise_unit(candidate) in ("%", "ppm", "ppb"):
        return match.group(1).strip(), candidate
    return name, ""


def decimal_comma_table(rows: list[list[str]], delimiter: str) -> bool:
    comma_decimal = 0
    for row in rows[:200]:
        for cell in row:
            if re.fullmatch(r"[-+]?\d+,\d{1,2}", (cell or "").strip()):
                comma_decimal += 1
    if delimiter == ";" and comma_decimal > 0:
        return True
    return comma_decimal > 20 and delimiter != ","


def fold(text: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]", "", (text or "").lower())


def find_field(dictionary: dict, column: str) -> dict:
    if not dictionary:
        return {}
    if column in dictionary:
        return dictionary[column]
    target = fold(column)
    for name, spec in dictionary.items():
        if fold(name) == target:
            return spec
    for name, spec in dictionary.items():
        if fold(name) and (fold(name) in target or target in fold(name)):
            return spec
    return {}


def infer_kind(values: list[str], decimal_comma: bool) -> str:
    checked = [value for value in values if clean_string(value)]
    if not checked:
        return "text"
    sample = checked[:400]
    numeric = sum(1 for value in sample if parse_number(value, decimal_comma) is not None)
    dates = sum(1 for value in sample if parse_date(value) is not None)
    if numeric >= len(sample) * 0.6:
        return "numeric"
    if dates >= len(sample) * 0.6:
        return "date"
    return "text"


def detect_metric_column(columns: list[str], rows: list[list[str]], rules: dict,
                         specs: dict) -> str | None:
    keys = {fold(str(key)) for key in
            list((rules.get("ranges") or {}).keys()) + list((rules.get("units") or {}).keys())}
    if not keys:
        return None
    best, best_hits = None, 0
    for index, column in enumerate(columns):
        if specs[column]["kind"] != "text":
            continue
        values = [(row[index] if index < len(row) else "") for row in rows]
        hits = sum(1 for value in values if fold(value) in keys and clean_string(value))
        score = hits + (5 if METRIC_LIKE.search(column) else 0)
        if hits >= max(3, len([v for v in values if clean_string(v)]) * 0.5) and score > best_hits:
            best, best_hits = column, score
    return best


def detect_unit_column(columns: list[str], rows: list[list[str]], specs: dict) -> str | None:
    best, best_hits = None, 0
    for index, column in enumerate(columns):
        if specs[column]["kind"] != "text":
            continue
        values = [clean_string((row[index] if index < len(row) else "")) for row in rows]
        non_empty = [value for value in values if value]
        if not non_empty:
            continue
        hits = sum(1 for value in non_empty if dimension_of(value)[0] or
                   normalise_unit(value) in ("%", "ppm", "ppb"))
        score = hits + (5 if UNIT_LIKE.search(column) else 0)
        if hits >= len(non_empty) * 0.6 and score > best_hits:
            best, best_hits = column, score
    return best


def build_specs(columns: list[str], rows: list[list[str]], dictionary: dict,
                rules_config: dict, decimal_comma: bool) -> dict:
    specs: dict[str, dict] = {}
    rule_units = (rules_config or {}).get("units") or {}
    rule_ranges = (rules_config or {}).get("ranges") or {}
    rule_keys = [str(key).lower() for key in (rules_config or {}).get("primary_key") or []]
    for index, column in enumerate(columns):
        base_name, header_unit = split_header_unit(column)
        entry = find_field(dictionary, base_name) or find_field(dictionary, column)
        spec: dict = {}
        unit = header_unit or entry.get("unit") or rule_units.get(base_name) or \
            rule_units.get(column) or ""
        spec["unit"] = unit or ""
        low = entry.get("min")
        high = entry.get("max")
        rule_range = rule_ranges.get(base_name) or rule_ranges.get(column) or {}
        if low is None and rule_range.get("min") is not None:
            low = rule_range["min"]
        if high is None and rule_range.get("max") is not None:
            high = rule_range["max"]
        spec["min"] = low
        spec["max"] = high
        declared = str(entry.get("type") or "").lower()
        values = [(row[index] if index < len(row) else "") for row in rows]
        if declared in ("numeric", "number", "float", "int", "integer", "double"):
            kind = "numeric"
        elif declared in ("date", "datetime", "timestamp"):
            kind = "date"
        elif declared in ("text", "string", "category", "categorical", "id"):
            kind = "text"
        else:
            kind = infer_kind(values, decimal_comma)
        spec["kind"] = kind
        primary = str(entry.get("primary_key") or "").strip().lower() in ("yes", "true", "1", "y")
        if column.lower() in rule_keys or base_name.lower() in rule_keys:
            primary = True
        if not primary and not rule_keys:
            primary = bool(ID_LIKE.search(base_name)) and kind != "numeric"
        spec["primary_key"] = primary
        spec["description"] = entry.get("description") or ""
        spec["source"] = "dictionary" if entry else ("rules" if (rule_units or rule_ranges)
                                                     else "inferred")
        specs[column] = spec
    return specs


def choose_dedupe_key(columns: list[str], specs: dict, rows: list[list[str]],
                      decimal_comma: bool) -> list[str]:
    declared = [column for column in columns if specs[column].get("primary_key")]
    if declared:
        return declared

    def uniqueness(column: str) -> float:
        index = columns.index(column)
        values = [normalise_key_value((row[index] if index < len(row) else ""), specs[column]["kind"],
                                      decimal_comma) for row in rows]
        if not values:
            return 0.0
        return len(set(values)) / len(values)

    # an id-like column is a key whether it holds numbers (1, 2, 3) or labels (S-001)
    id_like = [column for column in columns
               if ID_LIKE.search(column) and not UNIT_LIKE.search(column)
               and not METRIC_LIKE.search(column) and uniqueness(column) >= 0.9]
    if id_like:
        return id_like
    # otherwise only columns that are (almost) one value per row can form a key
    distinctive = [column for column in columns
                   if uniqueness(column) >= 0.9 and not UNIT_LIKE.search(column)
                   and not METRIC_LIKE.search(column)]
    if distinctive:
        return distinctive[:3]
    # a column like "unit" is never a key; fall back to whole-row duplicate detection
    return columns


def normalise_key_value(value: str, kind: str, decimal_comma: bool) -> str:
    text = clean_string(value)
    if kind == "date":
        parsed = parse_date(text)
        if parsed:
            return parsed["iso"]
    if kind == "numeric":
        number = parse_number(text, decimal_comma)
        if number is not None:
            return repr(round(number["value"], 12))
    return re.sub(r"\s+", "", text).lower()


def format_number(value) -> str:
    if value is None:
        return ""
    if math.isnan(value) or math.isinf(value):
        return ""
    if abs(value - round(value)) < 1e-12 and abs(value) < 1e15:
        return str(int(round(value)))
    return f"{value:.12g}"


def clean_table(table: dict, dictionary: dict, rules_config: dict) -> dict:
    columns: list[str] = [str(column) for column in table.get("columns") or []]
    rows: list[list[str]] = [[("" if cell is None else str(cell)) for cell in row]
                             for row in table.get("rows") or []]
    delimiter = table.get("delimiter") or ","
    decimal_comma = decimal_comma_table(rows, delimiter)
    rules_config = rules_config or {}
    sentinels = [str(item) for item in (rules_config.get("sentinels") or [])]
    specs = build_specs(columns, rows, dictionary, rules_config, decimal_comma)
    key_columns = choose_dedupe_key(columns, specs, rows, decimal_comma)
    metric_column = detect_metric_column(columns, rows, rules_config, specs)
    unit_column = detect_unit_column(columns, rows, specs)
    metric_units = {fold(key): value for key, value in (rules_config.get("units") or {}).items()}
    metric_ranges = {fold(key): value for key, value in (rules_config.get("ranges") or {}).items()}

    cells: list[dict] = []
    cleaned_rows: list[dict] = []
    issues: dict[tuple, dict] = {}
    conversions: list[dict] = []
    observed_units: dict[str, str] = {}

    def note_issue(field: str, kind: str, row_id: int, detail: str = "") -> None:
        entry = issues.setdefault((field, kind), {"field": field, "issue": kind, "count": 0,
                                                  "rows": [], "detail": detail})
        entry["count"] += 1
        if len(entry["rows"]) < 50:
            entry["rows"].append(row_id)

    for row_index, row in enumerate(rows):
        row_id = row_index + 1
        padded = row + [""] * max(0, len(columns) - len(row))
        current_metric = (fold(padded[columns.index(metric_column)])
                          if metric_column else "")
        row_unit = clean_string(padded[columns.index(unit_column)]) if unit_column else ""
        cleaned = {"_row_id": row_id}
        worst = "ok"
        row_unit_out = ""
        for column_index, column in enumerate(columns):
            raw_value = padded[column_index] if column_index < len(padded) else ""
            spec = specs[column]
            bounds = None
            if spec.get("min") is not None or spec.get("max") is not None:
                bounds = {"min": spec.get("min"), "max": spec.get("max")}
            target_unit = spec.get("unit") or ""
            if current_metric:
                if current_metric in metric_ranges:
                    bounds = metric_ranges[current_metric]
                if current_metric in metric_units and metric_units[current_metric]:
                    target_unit = metric_units[current_metric]
            cell = parse_cell(raw_value, spec["kind"], decimal_comma, sentinels or None, bounds)
            value = cell["value"]
            unit = cell.get("unit") or (row_unit if spec["kind"] == "numeric" else "")
            converted = False
            if (cell["status"] in ("ok", "censored", "out_of_range")
                    and cell["category"] in ("number", "censored_value") and value is not None):
                if unit and target_unit and normalise_unit(unit) != normalise_unit(target_unit):
                    out, info = convert(float(value), unit, target_unit)
                    if out is None:
                        note_issue(column, "unit_incompatible", row_id,
                                   str(info.get("status")))
                        cell["note"] = (cell.get("note") or "") + \
                            f" unit {unit!r} not convertible to {target_unit!r}"
                        cell["status"] = "uncertain"
                    else:
                        ok, _forward, _check = round_trip_ok(float(value), unit, target_unit)
                        conversions.append({"row": row_id, "field": column, "raw": raw_value,
                                            "from": unit, "to": target_unit,
                                            "factor": info.get("factor"),
                                            "round_trip_ok": bool(ok)})
                        if not ok:
                            note_issue(column, "conversion_lossy", row_id,
                                       f"{value} {unit} -> {target_unit}")
                        value = out
                        converted = True
                        cell["unit_out"] = target_unit
                elif unit and not target_unit:
                    observed_units.setdefault(column, unit)
            if converted and unit_column:
                row_unit_out = target_unit
            if converted:
                # keep the written value and the source unit in cell_status as well
                cell["value"] = value
            if unit and not cell.get("unit"):
                cell["unit"] = unit
            cell["field"] = column
            cell["row"] = row_id
            cell["unit_effective"] = unit
            cells.append(cell)
            if cell["status"] == "missing":
                note_issue(column, f"missing:{cell['category']}", row_id, cell.get("note", ""))
            elif cell["status"] in ("invalid", "censored", "uncertain", "out_of_range"):
                note_issue(column, cell["status"], row_id, cell.get("note", ""))
            if "ambiguous" in (cell.get("note") or ""):
                note_issue(column, "ambiguous_date", row_id, cell.get("note", ""))
            if cell["status"] in ("ok", "out_of_range") and cell["category"] == "number":
                cleaned[column] = format_number(value)
            elif cell["status"] == "censored":
                cleaned[column] = f"{cell['operator'] or '<'}{format_number(value)}"
            elif cell["status"] == "uncertain" and cell["category"] == "number":
                cleaned[column] = format_number(value)
            elif cell["category"] == "date" and cell["status"] == "ok":
                cleaned[column] = cell["value"]
            else:
                cleaned[column] = clean_string(raw_value)
            if cell["status"] != "ok" and worst == "ok" and spec["kind"] in ("numeric", "date"):
                worst = cell["status"]
        if row_unit_out and unit_column:
            cleaned[unit_column] = row_unit_out
        cleaned["_qc_status"] = worst
        cleaned_rows.append(cleaned)

    # de-duplicate on the key columns
    seen: dict[tuple, int] = {}
    duplicates: list[dict] = []
    kept_rows: list[dict] = []
    dropped = 0
    for row in cleaned_rows:
        key = tuple(normalise_key_value(row.get(column, ""), specs[column]["kind"], decimal_comma)
                    for column in key_columns)
        if key in seen:
            keeper_id = seen[key]
            previous = next(item for item in kept_rows if item["_row_id"] == keeper_id)
            def missing_count(item: dict) -> int:
                return sum(1 for column in columns
                           if specs[column]["kind"] == "numeric" and
                           clean_string(item.get(column, "")) == "")
            if missing_count(row) < missing_count(previous):
                kept_rows[kept_rows.index(previous)] = row
                seen[key] = row["_row_id"]
                duplicates.append({"key": "|".join(key), "kept": row["_row_id"],
                                   "dropped": previous["_row_id"],
                                   "reason": "same key; fewer missing numeric cells"})
            else:
                dropped += 1
                duplicates.append({"key": "|".join(key), "kept": keeper_id,
                                   "dropped": row["_row_id"],
                                   "reason": "same key; earlier row kept"})
        else:
            seen[key] = row["_row_id"]
            kept_rows.append(row)

    field_report: dict[str, dict] = {}
    for column in columns:
        column_cells = [cell for cell in cells if cell["field"] == column]
        total = len(column_cells)
        missing = sum(1 for cell in column_cells if cell["status"] == "missing")
        categories: dict[str, int] = {}
        for cell in column_cells:
            if cell["status"] == "missing":
                categories[cell["category"]] = categories.get(cell["category"], 0) + 1
        field_report[column] = {
            "kind": specs[column]["kind"],
            "unit": specs[column].get("unit") or observed_units.get(column, ""),
            "rows": total,
            "missing": missing,
            "missing_rate": round(missing / total, 4) if total else 0.0,
            "missing_categories": categories,
            "censored": sum(1 for cell in column_cells if cell["status"] == "censored"),
            "invalid": sum(1 for cell in column_cells if cell["status"] == "invalid"),
            "out_of_range": sum(1 for cell in column_cells if cell["status"] == "out_of_range"),
            "uncertain": sum(1 for cell in column_cells if cell["status"] == "uncertain"),
            "converted": sum(1 for item in conversions if item["field"] == column),
            "primary_key": specs[column].get("primary_key", False),
            "source": specs[column].get("source", "inferred"),
            "bounds": {"min": specs[column].get("min"), "max": specs[column].get("max")},
        }
    return {
        "columns": columns, "rows_before": len(rows), "rows_after": len(kept_rows),
        "cleaned_rows": kept_rows, "cells": cells, "specs": specs,
        "key_columns": key_columns, "metric_column": metric_column,
        "unit_column": unit_column,
        "duplicates": duplicates, "duplicates_dropped": dropped,
        "conversions": conversions, "field_report": field_report,
        "issues": sorted(issues.values(), key=lambda item: (-item["count"], item["field"])),
        "decimal_comma": decimal_comma, "delimiter": delimiter,
        "table_meta": {k: v for k, v in table.items() if k not in ("rows",)},
    }


def write_outputs(result: dict, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    columns = result["columns"]
    with (out_dir / "cleaned.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns + ["_row_id", "_qc_status"],
                                extrasaction="ignore")
        writer.writeheader()
        for row in result["cleaned_rows"]:
            writer.writerow(row)
    cell_fields = ["row", "field", "status", "category", "value", "unit", "unit_out", "raw",
                   "note", "operator"]
    with (out_dir / "cell_status.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=cell_fields, extrasaction="ignore")
        writer.writeheader()
        for cell in result["cells"]:
            writer.writerow({key: cell.get(key, "") for key in cell_fields})
    with (out_dir / "issues.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["field", "issue", "count", "rows", "detail"])
        for item in result["issues"]:
            writer.writerow([item["field"], item["issue"], item["count"],
                             ";".join(str(row) for row in item.get("rows") or [])[:200],
                             item.get("detail", "")])
    with (out_dir / "duplicates.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["key", "kept_row", "dropped_row", "reason"])
        for item in result["duplicates"]:
            writer.writerow([item["key"], item["kept"], item["dropped"], item["reason"]])
    with (out_dir / "conversions.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["row", "field", "raw", "from_unit", "to_unit", "factor", "round_trip_ok"])
        for item in result["conversions"]:
            writer.writerow([item["row"], item["field"], item["raw"], item["from"], item["to"],
                             item["factor"], item["round_trip_ok"]])
    (out_dir / "field_report.json").write_text(
        json.dumps(result["field_report"], ensure_ascii=False, indent=1), encoding="utf-8")
    (out_dir / "rules.json").write_text(json.dumps({
        "schema": "data-cleaning/rules/1.0",
        "policy": {
            "impute": False,
            "impute_note": "missing, sentinel-coded, invalid and censored cells keep their raw "
                           "text and a category; nothing is filled in",
            "duplicate_keeper": "fewer missing numeric cells, then the earlier row",
            "unit_conversion": "same-dimension only, round-trip checked",
            "per_metric_rules": bool(result.get("metric_column")),
        },
        "key_columns": result["key_columns"],
        "metric_column": result.get("metric_column"),
        "unit_column": result.get("unit_column"),
        "decimal_comma": result["decimal_comma"],
        "delimiter": result["delimiter"],
        "fields": result["specs"],
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"cleaned": "cleaned.csv", "cells": "cell_status.csv", "issues": "issues.csv",
            "duplicates": "duplicates.csv", "conversions": "conversions.csv",
            "field_report": "field_report.json", "rules": "rules.json"}
