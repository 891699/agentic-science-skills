#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read a table out of whatever a lab actually exported: CSV, TSV, pasted text or Excel."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

from textnorm import read_text

DELIMITERS = (",", ";", "\t", "|")
TABLE_SUFFIXES = {".csv", ".tsv", ".txt", ".tab", ".dat", ".xlsx", ".xls", ".json"}


def sniff_delimiter(text: str) -> str:
    """Pick the delimiter that gives the most consistent column count."""
    lines = [line for line in text.splitlines()[:40] if line.strip()]
    if not lines:
        return ","
    best = ","
    best_score = -1
    for delimiter in DELIMITERS:
        counts = [line.count(delimiter) for line in lines]
        if not any(counts):
            continue
        common = sorted(counts)[len(counts) // 2]
        consistency = counts.count(common) / len(counts)
        score = common * consistency
        if score > best_score:
            best_score, best = score, delimiter
    return best


def is_numeric_like(text: str) -> bool:
    value = (text or "").strip().replace(",", "").replace("%", "")
    if not value:
        return False
    try:
        float(value)
        return True
    except ValueError:
        return False


def looks_like_header(row: list[str]) -> bool:
    cells = [cell for cell in row if (cell or "").strip()]
    if len(cells) < 2:
        return False
    numeric = sum(1 for cell in cells if is_numeric_like(cell))
    return numeric <= len(cells) * 0.3


def split_blocks(rows: list[list[str]]) -> list[list[list[str]]]:
    blocks: list[list[list[str]]] = []
    current: list[list[str]] = []
    for row in rows:
        if any((cell or "").strip() for cell in row):
            current.append(row)
        elif current:
            blocks.append(current)
            current = []
    if current:
        blocks.append(current)
    return blocks


def read_delimited(text: str) -> dict:
    delimiter = sniff_delimiter(text)
    reader = csv.reader(io.StringIO(text), delimiter=delimiter, quotechar='"')
    raw_rows = [row for row in reader]
    blocks = split_blocks(raw_rows)
    if not blocks:
        return {"columns": [], "rows": [], "delimiter": delimiter, "blocks": 0}
    main = max(blocks, key=len)
    header = None
    start = 0
    for index, row in enumerate(main[:5]):
        if looks_like_header(row):
            header = [cell.strip() for cell in row]
            start = index + 1
            break
    if header is None:
        width = max(len(row) for row in main)
        header = [f"col_{i + 1}" for i in range(width)]
        start = 0
    body = main[start:]
    return {"columns": dedupe_columns(header), "rows": body, "delimiter": delimiter,
            "blocks": len(blocks), "header_row": start - 1 if start else None,
            "extra_blocks": max(0, len(blocks) - 1)}


def dedupe_columns(columns: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    out: list[str] = []
    for index, name in enumerate(columns):
        clean = (name or "").strip() or f"col_{index + 1}"
        if clean in seen:
            seen[clean] += 1
            clean = f"{clean}_{seen[clean]}"
        else:
            seen[clean] = 1
        out.append(clean)
    return out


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
    return {"columns": dedupe_columns(header), "rows": rows[start:], "sheet": title,
            "sheet_count": len(workbook.sheetnames) if hasattr(workbook, "sheetnames") else None}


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


def read_table(path: Path) -> dict:
    suffix = path.suffix.lower()
    if suffix in (".xlsx", ".xlsm"):
        table = read_xlsx(path)
        table["source"] = str(path)
        return table
    if suffix == ".json":
        table = read_json_table(path)
        table["source"] = str(path)
        return table
    if suffix in (".xlsx", ".xls"):
        table = read_xlsx(path)
        table["source"] = str(path)
        if not table.get("rows"):
            table["error"] = "xls is not readable without a converter; export to xlsx"
        return table
    text, meta = read_text(path)
    table = read_delimited(text)
    table["source"] = str(path)
    table["text_meta"] = meta
    return table
