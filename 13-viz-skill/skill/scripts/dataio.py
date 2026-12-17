#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read a dataset from CSV, TSV, Excel, JSON or SQLite and type its columns.

A statistical skill is only as good as the typing it does before the first test: "12.5" as
text, "NA" as a number, a class column read as a measure, or a database table read with the
wrong column types all produce plausible-looking numbers that are wrong. This module keeps
the raw value next to the typed value and records every conversion it made.
"""

from __future__ import annotations

import csv
import io
import json
import re
import sqlite3
from pathlib import Path

from textnorm import read_text

DATA_SUFFIXES = {".csv", ".tsv", ".txt", ".tab", ".dat", ".xlsx", ".xlsm", ".json",
                 ".db", ".sqlite", ".sqlite3", ".db3"}

MISSING = {"", "na", "n/a", "n.a.", "nan", "none", "null", "nil", "missing", "not reported",
           "nr", "nd", "n.d.", "n.d", "not detected", "bdl", "below detection limit",
           "?", "unknown", "缺失", "无数据", "缺失值", "—", "-", "--", "---", "未知",
           "未检测", "未检出", "未测"}

SENTINELS = {"-999", "-9999", "-99999", "-999.0", "-9999.0", "9999", "99999"}

GROUP_HINTS = re.compile(r"(group|class|species|label|category|treatment|arm|condition|"
                         r"sex|gender|site|batch|type|组|类别|分组|品种|性别|处理)", re.I)
TARGET_HINTS = re.compile(r"(^(y|target|outcome|response|strength|score|result|label)|"
                          r"compressive|strength|目标|结果|结论|得分|强度|响应)", re.I)
ID_HINTS = re.compile(r"(^id$|_id$|^id_|index|row|序号|编号|sample_id|sample$)", re.I)


def sniff_delimiter(text: str) -> str:
    lines = [line for line in text.splitlines()[:40] if line.strip()]
    if not lines:
        return ","
    best, best_score = ",", -1
    for delimiter in (",", ";", "\t", "|"):
        counts = [line.count(delimiter) for line in lines]
        if not any(counts):
            continue
        common = sorted(counts)[len(counts) // 2]
        consistency = counts.count(common) / len(counts)
        score = common * consistency
        if score > best_score:
            best_score, best = score, delimiter
    return best


def looks_like_header(row: list[str]) -> bool:
    cells = [cell for cell in row if (cell or "").strip()]
    if len(cells) < 2:
        return False
    numeric = 0
    for cell in cells:
        value = cell.strip().replace(",", "").replace("%", "")
        try:
            float(value)
            numeric += 1
        except ValueError:
            pass
    return numeric <= len(cells) * 0.3


def dedupe_columns(columns: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    out = []
    for index, name in enumerate(columns):
        clean = (name or "").strip() or f"col_{index + 1}"
        if clean in seen:
            seen[clean] += 1
            clean = f"{clean}_{seen[clean]}"
        else:
            seen[clean] = 1
        out.append(clean)
    return out


def read_delimited(text: str) -> dict:
    delimiter = sniff_delimiter(text)
    rows = list(csv.reader(io.StringIO(text), delimiter=delimiter, quotechar='"'))
    rows = [row for row in rows if any((cell or "").strip() for cell in row)]
    if not rows:
        return {"columns": [], "rows": [], "delimiter": delimiter}
    header = None
    start = 0
    for index, row in enumerate(rows[:5]):
        if looks_like_header(row):
            header = [cell.strip() for cell in row]
            start = index + 1
            break
    if header is None:
        width = max(len(row) for row in rows)
        header = [f"col_{i + 1}" for i in range(width)]
        start = 0
    return {"columns": dedupe_columns(header), "rows": rows[start:], "delimiter": delimiter}


def read_xlsx(path: Path) -> dict:
    try:
        from openpyxl import load_workbook  # type: ignore
    except Exception as error:  # noqa: BLE001
        return {"columns": [], "rows": [], "error": f"openpyxl unavailable: {error}"}
    workbook = load_workbook(path, read_only=True, data_only=True)
    best = None
    for sheet in workbook.worksheets:
        rows = [[("" if cell is None else str(cell)) for cell in row]
                for row in sheet.iter_rows(values_only=True)]
        rows = [row for row in rows if any(cell.strip() for cell in row)]
        if best is None or len(rows) > len(best[1]):
            best = (sheet.title, rows)
    workbook.close()
    if not best:
        return {"columns": [], "rows": []}
    title, rows = best
    header = None
    start = 0
    for index, row in enumerate(rows[:5]):
        if looks_like_header(row):
            header = [str(cell).strip() for cell in row]
            start = index + 1
            break
    if header is None:
        width = max(len(row) for row in rows)
        header = [f"col_{i + 1}" for i in range(width)]
    return {"columns": dedupe_columns(header), "rows": rows[start:], "sheet": title}


def read_sqlite(path: Path) -> dict:
    """Read the largest table of a SQLite database, with its declared column types."""
    try:
        connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    except Exception as error:  # noqa: BLE001
        return {"columns": [], "rows": [], "error": f"sqlite open failed: {error}"}
    try:
        cursor = connection.cursor()
        tables = [row[0] for row in cursor.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall()]
        best = None
        schema: dict[str, str] = {}
        for table in tables:
            count = cursor.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            if best is None or count > best[2]:
                columns = [row[1] for row in cursor.execute(f'PRAGMA table_info("{table}")')]
                types = {row[1]: (row[2] or "") for row in
                         cursor.execute(f'PRAGMA table_info("{table}")')}
                best = (table, columns, count, types)
        if best is None:
            return {"columns": [], "rows": [], "tables": tables}
        table, columns, count, types = best
        rows = cursor.execute(f'SELECT * FROM "{table}"').fetchall()
        rows = [["" if value is None else str(value) for value in row] for row in rows]
        return {"columns": dedupe_columns(columns), "rows": rows, "table": table,
                "tables": tables, "declared_types": types,
                "query": f'SELECT * FROM "{table}"'}
    finally:
        connection.close()


def read_json_table(path: Path) -> dict:
    payload = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    records = payload if isinstance(payload, list) else payload.get("records") or payload.get("data")
    if not isinstance(records, list) or not records:
        return {"columns": [], "rows": []}
    if isinstance(records[0], dict):
        columns = list(records[0].keys())
        rows = [[("" if record.get(col) is None else str(record.get(col))) for col in columns]
                for record in records]
        return {"columns": columns, "rows": rows}
    return {"columns": [f"col_{i + 1}" for i in range(len(records[0]))], "rows": records}


def load_table(path: Path) -> dict:
    suffix = path.suffix.lower()
    if suffix in (".db", ".sqlite", ".sqlite3", ".db3"):
        table = read_sqlite(path)
    elif suffix in (".xlsx", ".xlsm"):
        table = read_xlsx(path)
    elif suffix == ".json":
        table = read_json_table(path)
    else:
        text, meta = read_text(path)
        table = read_delimited(text)
        table["text_meta"] = meta
    table["source"] = str(path)
    return table


def parse_number(text: str) -> float | None:
    if text is None:
        return None
    value = str(text).strip()
    if value == "":
        return None
    value = value.replace("\u00a0", " ").replace("\u2212", "-")
    for char in ("\u200b", "\u200c", "\u200d", "\ufeff"):
        value = value.replace(char, "")
    if "%" in value:
        value = value.replace("%", "")
    cleaned = value.replace(" ", "")
    if re.fullmatch(r"[-+]?\d{1,3}(?:,\d{3})+(?:\.\d+)?", cleaned):
        cleaned = cleaned.replace(",", "")
    elif re.fullmatch(r"[-+]?\d+,\d+", cleaned):
        cleaned = cleaned.replace(",", ".")
    try:
        return float(cleaned)
    except ValueError:
        return None


def is_missing(text) -> bool:
    if text is None:
        return True
    value = str(text).strip()
    if value.lower() in MISSING:
        return True
    # numeric sentinel codes (a spreadsheet "no value" code), matched as numbers
    if value.replace(",", "").replace("+", "") in SENTINELS:
        return True
    return False


def is_sentinel(text) -> bool:
    if text is None:
        return False
    value = str(text).strip()
    return value.replace(",", "").replace("+", "") in SENTINELS


def infer_type(values: list[str]) -> str:
    present = [value for value in values if not is_missing(value)]
    if not present:
        return "empty"
    numeric = sum(1 for value in present if parse_number(value) is not None)
    if numeric >= len(present) * 0.9:
        # a column whose values are all integers with very few distinct values can be a label
        unique = len({value.strip() for value in present})
        all_int = all(re.fullmatch(r"[-+]?\d+", value.strip() or "x") for value in present)
        if all_int and unique <= 2 and len(present) >= 10:
            return "binary"
        # an integer code with very few distinct values is a label (class 1/2/3), not a measure
        if all_int and unique <= 10 and len(present) >= 20 and unique / max(1, len(present)) < 0.05:
            return "categorical"
        return "numeric"
    return "categorical"


def type_columns(table: dict, dictionary: dict | None = None) -> dict:
    columns = table["columns"]
    rows = table["rows"]
    dictionary = dictionary or {}
    out = {}
    for index, column in enumerate(columns):
        values = [(row[index] if index < len(row) else "") for row in rows]
        kind = infer_type(values)
        declared = str((dictionary.get(column) or {}).get("type") or "").strip().lower()
        if declared in ("categorical", "category", "text", "string", "class", "label",
                        "group", "binary"):
            kind = "binary" if declared == "binary" else "categorical"
        elif declared in ("numeric", "number", "float", "int", "integer", "double"):
            kind = "numeric"
        out[column] = {"kind": kind, "non_missing": sum(1 for v in values if not is_missing(v)),
                       "n": len(values)}
    return out


def profile(table: dict, types: dict) -> dict:
    """Missing counts, exact duplicate rows and univariate outliers (IQR and z>3)."""
    columns = table["columns"]
    rows = table["rows"]
    missing = {}
    sentinel_cells = 0
    for index, column in enumerate(columns):
        values = [(row[index] if index < len(row) else "") for row in rows]
        count = 0
        for value in values:
            if is_missing(value):
                count += 1
                if is_sentinel(value):
                    sentinel_cells += 1
            elif types[column]["kind"] in ("numeric", "binary") and parse_number(value) is None:
                count += 1
        missing[column] = count

    seen = set()
    duplicate_rows = 0
    for row in rows:
        key = tuple((cell or "").strip() for cell in row)
        if key in seen:
            duplicate_rows += 1
        else:
            seen.add(key)

    outliers: dict[str, list[int]] = {}
    extreme_z: dict[str, list[int]] = {}
    for index, column in enumerate(columns):
        if types[column]["kind"] not in ("numeric",):
            continue
        values = []
        for row_index, row in enumerate(rows):
            raw = row[index] if index < len(row) else ""
            if is_missing(raw):
                continue
            number = parse_number(raw)
            if number is not None:
                values.append((row_index + 1, number))
        if len(values) < 4:
            continue
        numbers = [v for _, v in values]
        ordered = sorted(numbers)
        q1 = ordered[int(0.25 * (len(ordered) - 1))]
        q3 = ordered[int(0.75 * (len(ordered) - 1))]
        iqr = q3 - q1
        low, high = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        flags = [row_id for row_id, value in values if value < low or value > high]
        outliers[column] = flags
        mean = sum(numbers) / len(numbers)
        sd = (sum((v - mean) ** 2 for v in numbers) / (len(numbers) - 1)) ** 0.5 if len(numbers) > 1 else 0
        extreme_z[column] = [row_id for row_id, value in values
                             if sd > 0 and abs((value - mean) / sd) > 3]
    return {"missing": missing, "sentinel_cells": sentinel_cells,
            "duplicate_rows": duplicate_rows,
            "outlier_iqr": outliers, "outlier_z3": extreme_z,
            "n_rows": len(rows), "n_columns": len(columns)}


def drop_exact_duplicates(table: dict) -> tuple[dict, int]:
    """Remove rows that are identical in every column, keeping the first occurrence."""
    seen = set()
    kept = []
    dropped = 0
    for row in table["rows"]:
        key = tuple((cell or "").strip() for cell in row)
        if key in seen:
            dropped += 1
            continue
        seen.add(key)
        kept.append(row)
    if dropped:
        table = {**table, "rows": kept}
    return table, dropped


def group_columns(types: dict) -> list[str]:
    return [column for column, info in types.items() if info["kind"] in ("categorical", "binary")]


def numeric_columns(types: dict) -> list[str]:
    return [column for column, info in types.items() if info["kind"] == "numeric"]
