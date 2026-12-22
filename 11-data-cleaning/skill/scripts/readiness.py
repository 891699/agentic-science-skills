#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Derived, auditable views on top of the cleaned table.

Nothing here changes the cleaned table; every artifact is derived and can be re-checked:
* `changes.csv` — every cell whose value text or unit was rewritten, with raw and cleaned
  text, the action, the status/category and the units before/after;
* `readiness.json` — what downstream statistics and charts depend on after cleaning: n valid,
  missing by category, numeric distribution diagnostics (skew, kurtosis, IQR outliers,
  constant columns), group sizes, and chart candidates with rejected alternatives;
* `cross_table.json` + `aligned.csv` — how the cleaned tables relate: identical schemas are
  stacked (with a cross-table duplicate flag), different schemas are outer-joined on the
  common normalised key; matched / unmatched / duplicate keys are all counted;
* `environment.json` — tool version, Python, libraries, deterministic seed declaration and
  input hashes (the raw snapshot is in `raw/`).
"""

from __future__ import annotations

import datetime as dt
import json
import math
import platform
import re
from pathlib import Path


def _fmt(value) -> str:
    if value is None:
        return ""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if math.isnan(number) or math.isinf(number):
        return ""
    if abs(number - round(number)) < 1e-12 and abs(number) < 1e15:
        return str(int(round(number)))
    return f"{number:.12g}"


def _parse_number(value):
    text = str(value or "").strip()
    if not text or text.lower() in ("nan", "inf"):
        return None
    if text.startswith(("<", ">", "≤", "≥")):
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def changes_from_cells(cells: list[dict]) -> list[dict]:
    """Cells whose written text or unit differs from the raw text."""
    rows = []
    for cell in cells:
        status = str(cell.get("status") or "")
        if status in ("missing", "invalid"):
            continue
        raw = str(cell.get("raw") or "")
        value = cell.get("value")
        category = str(cell.get("category") or "")
        operator = str(cell.get("operator") or "")
        if status == "censored":
            cleaned = f"{operator or '<'}{_fmt(value)}"
        elif category == "number":
            cleaned = _fmt(value)
        elif category == "date":
            cleaned = str(value or "")
        else:
            cleaned = str(value if value is not None else "")
        unit_in = str(cell.get("unit") or cell.get("unit_effective") or "")
        unit_out = str(cell.get("unit_out") or "")
        kinds = []
        if raw.strip() != cleaned.strip():
            kinds.append("value_rewritten")
        if unit_out and unit_in and unit_out != unit_in:
            kinds.append("unit_converted")
        if not kinds:
            continue
        rows.append({"row": cell.get("row"), "field": cell.get("field"), "raw": raw,
                     "cleaned": cleaned, "change": "+".join(kinds), "status": status,
                     "category": category, "unit_in": unit_in, "unit_out": unit_out,
                     "note": cell.get("note") or ""})
    return rows


def _quantile(sorted_values: list[float], q: float) -> float:
    if not sorted_values:
        return float("nan")
    position = (len(sorted_values) - 1) * q
    low = int(math.floor(position))
    high = int(math.ceil(position))
    if low == high:
        return sorted_values[low]
    weight = position - low
    return sorted_values[low] * (1 - weight) + sorted_values[high] * weight


def _stats(values: list[float]) -> dict:
    n = len(values)
    if n == 0:
        return {"n_valid": 0}
    ordered = sorted(values)
    mean = sum(values) / n
    variance = sum((value - mean) ** 2 for value in values) / (n - 1) if n > 1 else 0.0
    sd = math.sqrt(variance)
    skew = None
    kurtosis = None
    if n > 2 and sd > 0:
        skew = (n / ((n - 1) * (n - 2))) * sum(((value - mean) / sd) ** 3 for value in values)
    if n > 3 and sd > 0:
        kurtosis = (n * (n + 1) / ((n - 1) * (n - 2) * (n - 3)) *
                    sum(((value - mean) / sd) ** 4 for value in values) -
                    3 * (n - 1) ** 2 / ((n - 2) * (n - 3)))
    q1 = _quantile(ordered, 0.25)
    q3 = _quantile(ordered, 0.75)
    iqr = q3 - q1
    low, high = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    outliers = sum(1 for value in values if value < low or value > high) if iqr > 0 else 0
    return {"n_valid": n, "mean": round(mean, 6), "sd": round(sd, 6),
            "median": round(_quantile(ordered, 0.5), 6), "q1": round(q1, 6),
            "q3": round(q3, 6), "min": round(min(values), 6), "max": round(max(values), 6),
            "skew": round(skew, 4) if skew is not None else None,
            "kurtosis_excess": round(kurtosis, 4) if kurtosis is not None else None,
            "outliers_iqr": outliers, "constant": bool(sd == 0)}


def build_readiness(cleaned_rows: list[dict], columns: list[str], field_report: dict,
                    dictionary: dict, cells: list[dict], rules_config: dict) -> dict:
    """What a downstream statistical test and chart selection can rely on."""
    fields = {}
    numeric_fields, text_fields, date_fields = [], [], []
    status_by_cell = {(str(cell.get("row")), str(cell.get("field"))):
                      str(cell.get("status") or "") for cell in cells}
    for column in columns:
        report = field_report.get(column) or {}
        kind = report.get("kind") or ("numeric" if any(
            _parse_number(row.get(column)) is not None for row in cleaned_rows[:50]) else "text")
        numbers = []
        for row in cleaned_rows:
            status = status_by_cell.get((str(row.get("_row_id")), column))
            if status in ("missing", "invalid", "censored"):
                continue
            value = _parse_number(row.get(column))
            if value is not None:
                numbers.append(value)
        spec = (dictionary or {}).get(column) or {}
        units = sorted({str(cell.get("unit_out") or cell.get("unit") or "")
                        for cell in cells if cell.get("field") == column} - {""})
        entry = {"kind": kind, "unit": spec.get("unit") or (units[0] if units else ""),
                 "rows": len(cleaned_rows), "missing": report.get("missing"),
                 "missing_rate": report.get("missing_rate"),
                 "missing_categories": report.get("missing_categories") or {},
                 "censored": report.get("censored"), "invalid": report.get("invalid"),
                 "out_of_range": report.get("out_of_range"), "converted": report.get("converted"),
                 "primary_key": bool(report.get("primary_key"))}
        if kind == "numeric":
            cell_units = sorted({str(cell.get("unit_out") or cell.get("unit") or "")
                                 for cell in cells if cell.get("field") == column} - {""})
            entry["units"] = cell_units
            if len(cell_units) > 1:
                subgroup_column = None
                for candidate in columns:
                    if candidate == column:
                        continue
                    values = {str(row.get(candidate) or "").strip() for row in cleaned_rows}
                    if candidate.lower() in ("metric", "analyte", "parameter", "pollutant",
                                             "species", "variable", "compound", "analyte_name") \
                            or len(values) == len(cell_units):
                        if 2 <= len(values) <= 12:
                            subgroup_column = candidate
                            break
                units_by_row = {}
                for cell in cells:
                    if cell.get("field") == column:
                        units_by_row[str(cell.get("row"))] = str(
                            cell.get("unit_out") or cell.get("unit") or "")
                subgroups = {}
                if subgroup_column:
                    levels = sorted({str(row.get(subgroup_column) or "").strip()
                                     for row in cleaned_rows})
                    for level in levels:
                        sub_numbers = []
                        sub_units = {}
                        for row in cleaned_rows:
                            if str(row.get(subgroup_column) or "").strip() != level:
                                continue
                            status = status_by_cell.get((str(row.get("_row_id")), column))
                            if status in ("missing", "invalid", "censored"):
                                continue
                            value = _parse_number(row.get(column))
                            if value is None:
                                continue
                            sub_numbers.append(value)
                            unit = units_by_row.get(str(row.get("_row_id")), "")
                            if unit:
                                sub_units[unit] = sub_units.get(unit, 0) + 1
                        stats = _stats(sub_numbers)
                        stats["unit"] = max(sub_units, key=sub_units.get) if sub_units else ""
                        subgroups[level] = stats
                entry.update({"pooled": False, "n_valid": len(numbers),
                              "subgroup_column": subgroup_column, "subgroups": subgroups,
                              "note": "mixed units: statistics are reported per subgroup and "
                                      "are not pooled across units"})
                for extra in ("mean", "sd", "median", "q1", "q3", "min", "max", "skew",
                              "kurtosis_excess", "outliers_iqr"):
                    entry.pop(extra, None)
            else:
                entry.update(_stats(numbers))
                entry["pooled"] = True
            numeric_fields.append(column)
        elif kind == "date":
            date_values = []
            for row in cleaned_rows:
                status = status_by_cell.get((str(row.get("_row_id")), column))
                if status in ("missing", "invalid"):
                    continue
                text = str(row.get(column) or "")
                if text:
                    date_values.append(text)
            entry["earliest"] = min(date_values, default="")
            entry["latest"] = max(date_values, default="")
            date_fields.append(column)
        else:
            counts: dict[str, int] = {}
            for row in cleaned_rows:
                status = status_by_cell.get((str(row.get("_row_id")), column))
                if status in ("missing", "invalid"):
                    continue
                text = str(row.get(column) or "").strip()
                if text:
                    counts[text] = counts.get(text, 0) + 1
            entry["levels"] = len(counts)
            entry["top_levels"] = sorted(counts.items(), key=lambda item: -item[1])[:8]
            entry["rare_levels"] = sorted(name for name, count in counts.items() if count < 5)
            text_fields.append(column)
        fields[column] = entry

    group_candidates = []
    id_like = re.compile(r"(^|[_\-\s])(id|key|code|uuid|index)$|^id$", re.I)
    unit_like = re.compile(r"^unit$|^units$|单位", re.I)
    try:
        from units import dimension_of as _dimension_of
    except Exception:  # noqa: BLE001
        _dimension_of = None
    for column in text_fields + date_fields:
        entry = fields[column]
        levels = entry.get("levels")
        if entry.get("primary_key") or id_like.search(column) or unit_like.search(column):
            continue
        if levels is None:
            levels = len({str(row.get(column) or "") for row in cleaned_rows})
        if _dimension_of is not None:
            values = [str(row.get(column) or "").strip() for row in cleaned_rows]
            non_empty = [value for value in values if value]
            hits = 0
            for value in sorted(set(non_empty)):
                result = _dimension_of(value)
                if isinstance(result, tuple):
                    result = result[0]
                if result:
                    hits += 1
            if non_empty and hits >= 0.5 * len(set(non_empty)):
                continue  # a unit column is not a grouping variable
        if 2 <= levels <= 12:
            group_candidates.append(column)

    warnings = []
    for column in numeric_fields:
        entry = fields[column]
        if entry.get("missing_rate") and entry["missing_rate"] >= 0.2:
            warnings.append(f"{column}: missing rate {entry['missing_rate']:.2%}; values were not "
                            f"imputed, so downstream n is smaller")
        if entry.get("constant"):
            warnings.append(f"{column}: constant after cleaning (sd = 0)")
        if entry.get("skew") is not None and abs(entry["skew"]) > 1:
            warnings.append(f"{column}: |skew| = {abs(entry['skew']):.2f}; a mean ± SD summary "
                            f"may misrepresent the distribution")
        if entry.get("units") and len(entry["units"]) > 1:
            warnings.append(f"{column}: values carry {len(entry['units'])} different units "
                            f"({', '.join(entry['units'])}); statistics are reported per "
                            f"subgroup ({entry.get('subgroup_column')}) and are not pooled")
        elif not entry.get("unit"):
            warnings.append(f"{column}: numeric field without a unit in the dictionary/rules")
        if entry.get("censored"):
            warnings.append(f"{column}: {entry['censored']} censored value(s) kept with their "
                            f"bound; they are excluded from the numeric summary")

    chart_candidates = []
    pooled_numeric = [name for name in numeric_fields
                      if (fields.get(name) or {}).get("pooled") is not False]
    mixed_numeric = [name for name in numeric_fields
                     if (fields.get(name) or {}).get("pooled") is False]
    if mixed_numeric and not pooled_numeric:
        first = fields[mixed_numeric[0]]
        chart_candidates.append({
            "design": "per-unit distribution",
            "group": first.get("subgroup_column"),
            "outcomes": mixed_numeric[:6],
            "chart": "small multiples: one box + strip per subgroup, each panel with its own "
                     "y-axis unit",
            "reason": "the numeric column carries more than one unit; one shared axis would mix "
                      "units, so each subgroup is drawn on its own axis",
            "rejected": [{"chart": "one box plot of all rows", "why": "mixes units"},
                         {"chart": "bar of means", "why": "hides spread and n"}],
            "mixed_units": True})
    elif group_candidates and pooled_numeric:
        group = group_candidates[0]
        sizes = {}
        for row in cleaned_rows:
            key = str(row.get(group) or "").strip()
            if key:
                sizes[key] = sizes.get(key, 0) + 1
        small = [name for name, count in sizes.items() if count < 3]
        if small:
            warnings.append(f"group column {group}: groups with n < 3: {small}")
        chart_candidates.append({
            "design": "group comparison", "group": group, "outcomes": pooled_numeric[:6],
            "chart": "box + strip (box = Q1–median–Q3, whiskers 1.5×IQR, points = observations)",
            "reason": "a categorical grouping column with numeric outcomes: show the full "
                      "distribution and n per group",
            "rejected": [{"chart": "bar of means", "why": "hides spread and n"},
                         {"chart": "pie chart", "why": "groups are not a composition"}],
            "group_sizes": sizes})
    elif len(pooled_numeric) >= 2:
        chart_candidates.append({
            "design": "association" if len(pooled_numeric) == 2 else "multivariate",
            "fields": pooled_numeric[:8],
            "chart": "scatter with fit line" if len(pooled_numeric) == 2 else
                     "correlation heatmap (fixed −1…1 scale)",
            "reason": "numeric columns without a group column",
            "rejected": [{"chart": "bar chart", "why": "the columns are continuous, not categories"}]})
    elif date_fields and pooled_numeric:
        chart_candidates.append({
            "design": "time series", "date": date_fields[0], "outcome": pooled_numeric[0],
            "chart": "line with time on the x axis",
            "reason": "a date column with a numeric outcome",
            "rejected": [{"chart": "bar per date", "why": "hides continuity and order"}]})
    elif group_candidates and text_fields:
        chart_candidates.append({
            "design": "composition", "group": group_candidates[0],
            "outcomes": [name for name in text_fields if name != group_candidates[0]][:3],
            "chart": "grouped bar of category counts",
            "reason": "categorical outcome by group: counts per category per group",
            "rejected": [{"chart": "pie chart", "why": "group sizes differ"}]})
    elif pooled_numeric:
        chart_candidates.append({
            "design": "distribution", "outcome": pooled_numeric[0],
            "chart": "histogram with density line",
            "reason": "one numeric column without a group",
            "rejected": [{"chart": "single box", "why": "hides bimodality and skew"}]})
    elif text_fields:
        chart_candidates.append({
            "design": "composition", "fields": text_fields[:3],
            "chart": "bar of category counts",
            "reason": "categorical columns only",
            "rejected": [{"chart": "pie chart", "why": "different totals are hard to compare"}]})

    return {"schema": "data-cleaning/readiness/1.0", "rows": len(cleaned_rows),
            "fields": fields, "group_candidates": group_candidates,
            "warnings": warnings, "chart_candidates": chart_candidates,
            "note": "derived from the cleaned table; missing/invalid cells are not imputed and "
                    "censored values are counted but excluded from numeric summaries"}


def _key_text(value) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip().lower()


def _key_tuple(row: dict, keys: list[str]) -> tuple:
    return tuple(_key_text(row.get(key, "")) for key in keys)


def align_tables(tables: list[dict]) -> dict:
    """Stack identical schemas or outer-join on common key columns; report the counts."""
    if not tables:
        return {"schema": "data-cleaning/cross-table/1.0", "mode": "none", "keys": [],
                "tables": [], "note": "no cleaned tables"}
    if len(tables) == 1:
        table = tables[0]
        return {"schema": "data-cleaning/cross-table/1.0", "mode": "single",
                "keys": list(table.get("key_columns") or []),
                "tables": [{"name": table.get("name"), "rows": table.get("rows_after"),
                            "columns": table.get("columns")}],
                "note": "one table only: nothing to align"}
    signatures = {tuple(str(column).strip().lower() for column in table.get("columns") or [])
                  for table in tables}
    if len(signatures) == 1:
        columns = list(tables[0].get("columns") or [])
        key_columns = [key for key in (tables[0].get("key_columns") or [])
                       if key in columns]
        seen: dict[tuple, list[str]] = {}
        rows = []
        duplicates = []
        for table in tables:
            for row in table.get("rows") or []:
                record = {column: row.get(column, "") for column in columns}
                record["_source_table"] = table.get("name")
                record["_row_id"] = row.get("_row_id", "")
                record["_qc_status"] = row.get("_qc_status", "")
                if key_columns:
                    key = _key_tuple(row, key_columns)
                    owners = seen.setdefault(key, [])
                    owners.append(table.get("name"))
                    record["_cross_table_duplicate"] = "yes" if len(owners) > 1 else ""
                    if len(owners) > 1:
                        duplicates.append({"key": " | ".join(str(item) for item in key),
                                           "tables": list(owners)})
                rows.append(record)
        return {"schema": "data-cleaning/cross-table/1.0", "mode": "stack",
                "keys": key_columns, "columns": columns,
                "tables": [{"name": table.get("name"), "rows": table.get("rows_after"),
                            "columns": table.get("columns")} for table in tables],
                "aligned_rows": len(rows), "rows": rows,
                "duplicates": {"count": len(duplicates), "items": duplicates[:100]},
                "note": "identical column sets across tables: rows stacked with a source table "
                        "column; cross-table duplicate keys are flagged, not dropped"}

    # outer join on common key-like columns
    name_maps = [{str(column).lower(): column for column in table.get("columns") or []}
                 for table in tables]
    common = set(name_maps[0])
    for mapping in name_maps[1:]:
        common &= set(mapping)
    key_like = []
    for lowered in sorted(common):
        flagged = False
        for table in tables:
            report = table.get("field_report") or {}
            entry = next((value for name, value in report.items()
                          if str(name).lower() == lowered), None)
            if isinstance(entry, dict) and entry.get("primary_key"):
                flagged = True
                break
        flagged = flagged or any(lowered in [str(key).lower() for key in
                                             (table.get("key_columns") or [])]
                                 for table in tables)
        if flagged or re.search(r"id$|^id$|sample|subject|date|time|metric|site", lowered):
            key_like.append(lowered)
    if not key_like:
        return {"schema": "data-cleaning/cross-table/1.0", "mode": "none", "keys": [],
                "tables": [{"name": table.get("name"), "rows": table.get("rows_after"),
                            "columns": table.get("columns")} for table in tables],
                "note": "schemas differ and no common key-like column was found"}
    keys = [name_maps[0][lowered] for lowered in key_like]
    used_names: dict[str, int] = {}
    for table in tables:
        for column in table.get("columns") or []:
            used_names[str(column).lower()] = used_names.get(str(column).lower(), 0) + 1
    merged: dict[tuple, dict] = {}
    presence: dict[tuple, list[str]] = {}
    duplicates: list[dict] = []
    only_in = {table.get("name"): 0 for table in tables}
    for table, mapping in zip(tables, name_maps):
        seen_keys: dict[tuple, int] = {}
        for row in table.get("rows") or []:
            key = _key_tuple(row, keys)
            presence.setdefault(key, []).append(table.get("name"))
            if key in seen_keys:
                duplicates.append({"table": table.get("name"),
                                   "key": " | ".join(str(item) for item in key)})
                continue
            seen_keys[key] = 1
            target = merged.setdefault(key, {key_name: "" for key_name in keys})
            for column in table.get("columns") or []:
                if str(column).lower() in key_like:
                    continue
                out_name = column
                if used_names.get(str(column).lower(), 0) > 1:
                    prefix = Path(str(table.get("name") or "table")).stem
                    out_name = f"{prefix}__{column}"
                target[out_name] = row.get(column, "")
    for key, owners in presence.items():
        for table in tables:
            if table.get("name") not in owners:
                only_in[table.get("name")] += 1
    full = sum(1 for owners in presence.values()
               if all(table.get("name") in owners for table in tables))
    output_columns = list(keys)
    for table in tables:
        for column in table.get("columns") or []:
            if str(column).lower() in key_like:
                continue
            out_name = column
            if used_names.get(str(column).lower(), 0) > 1:
                out_name = f"{Path(str(table.get('name') or 'table')).stem}__{column}"
            if out_name not in output_columns:
                output_columns.append(out_name)
    rows = []
    for key, record in merged.items():
        ordered = {name: record.get(name, "") for name in output_columns}
        ordered["_matched_all_tables"] = "yes" if all(
            table.get("name") in presence.get(key, []) for table in tables) else "no"
        rows.append(ordered)
    return {"schema": "data-cleaning/cross-table/1.0", "mode": "join", "keys": keys,
            "columns": output_columns,
            "tables": [{"name": table.get("name"), "rows": table.get("rows_after"),
                        "columns": table.get("columns")} for table in tables],
            "aligned_rows": len(rows), "rows": rows,
            "matched": full, "only_in": only_in,
            "duplicates": {"count": len(duplicates), "items": duplicates[:100]},
            "note": "schemas differ: outer join on normalised key values; unmatched keys are "
                    "counted, duplicate keys within a table are reported not merged"}


def environment(sources: list[dict], tool_version: str = "data-cleaning-skill/1.1") -> dict:
    modules = {}
    for name in ("openpyxl", "pandas", "chardet", "charset_normalizer"):
        try:
            module = __import__(name)
            modules[name] = getattr(module, "__version__", "installed")
        except Exception:  # noqa: BLE001
            modules[name] = None
    return {"schema": "data-cleaning/environment/1.0", "tool": tool_version,
            "python": platform.python_version(), "platform": platform.platform(),
            "modules": modules, "seed": None, "deterministic": True,
            "seed_note": "the cleaning pipeline uses no random numbers; repeated runs give the "
                         "same output for the same inputs",
            "timezone": dt.datetime.now().astimezone().tzinfo.__str__(),
            "generated": dt.datetime.now().isoformat(),
            "inputs": [{"name": item.get("name"), "sha256": item.get("sha256"),
                        "bytes": item.get("bytes")} for item in (sources or [])]}
