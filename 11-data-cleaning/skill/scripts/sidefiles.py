#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Find and read the side files a case ships: dictionary, QC rules and workorder.

Cases come with their own vocabulary, so nothing here hard-codes a dataset. A dictionary may
arrive as JSON, CSV or a markdown table; the parser accepts the common shapes and records
which file every rule came from, so a reviewer can check that rule against the source.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from parse_values import clean_string
from tableio import read_table

DICTIONARY_HINTS = ("dict", "dictionary", "codebook", "schema", "数据字典", "字段说明", "字段字典")
RULE_HINTS = ("rule", "rules", "qc", "constraint", "spec", "规则", "质控", "校验", "标准")
WORKORDER_HINTS = ("workorder", "work-order", "order", "ticket", "工单", "清洗要求", "任务书")
TABLE_SUFFIXES = {".csv", ".tsv", ".txt", ".tab", ".xlsx", ".xlsm", ".json"}

FIELD_ALIASES = {
    "field": "field", "字段": "field", "column": "field", "name": "field", "变量": "field",
    "unit": "unit", "单位": "unit", "units": "unit",
    "min": "min", "最小": "min", "最小值": "min", "lower": "min", "下界": "min",
    "max": "max", "最大": "max", "最大值": "max", "upper": "max", "上界": "max",
    "type": "type", "类型": "type", "kind": "type", "dtype": "type",
    "key": "primary_key", "primary_key": "primary_key", "主键": "primary_key",
    "missing": "missing", "missing_codes": "missing", "缺失标记": "missing",
    "description": "description", "说明": "description", "desc": "description",
    "allowed": "allowed", "allowed_values": "allowed", "允许值": "allowed",
    "sentinels": "sentinels", "哨兵值": "sentinels", "sentinel": "sentinels",
    "precision": "precision", "精度": "precision", "decimals": "precision",
}


def _alias(name: str) -> str | None:
    cleaned = (name or "").strip().lower()
    if cleaned in FIELD_ALIASES:
        return FIELD_ALIASES[cleaned]
    for key, value in FIELD_ALIASES.items():
        if key in cleaned:
            return value
    return None


def classify_files(input_dir: Path) -> dict:
    found = {"tables": [], "dictionaries": [], "rules": [], "workorders": [], "other": []}
    for path in sorted(input_dir.rglob("*")):
        if not path.is_file():
            continue
        name = path.name.lower()
        if path.suffix.lower() not in TABLE_SUFFIXES and path.suffix.lower() not in (".md", ".yaml", ".yml"):
            found["other"].append(path)
            continue
        if path.suffix.lower() in (".md", ".yaml", ".yml"):
            if any(hint in name for hint in RULE_HINTS):
                found["rules"].append(path)
            elif any(hint in name for hint in DICTIONARY_HINTS):
                found["dictionaries"].append(path)
            else:
                found["workorders"].append(path)
            continue
        if any(hint in name for hint in DICTIONARY_HINTS):
            found["dictionaries"].append(path)
        elif any(hint in name for hint in RULE_HINTS):
            found["rules"].append(path)
        elif any(hint in name for hint in WORKORDER_HINTS):
            found["workorders"].append(path)
        elif path.suffix.lower() == ".json":
            try:
                payload = json.loads(path.read_text(encoding="utf-8", errors="replace"))
            except Exception:  # noqa: BLE001
                found["other"].append(path)
                continue
            if isinstance(payload, dict) and any(k in payload for k in ("rules", "rules_summary", "primary_key")):
                found["rules"].append(path)
            else:
                found["tables"].append(path)
        else:
            found["tables"].append(path)
    return found


def parse_markdown_table(text: str) -> list[dict]:
    rows: list[list[str]] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|") or not stripped.endswith("|"):
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if all(set(cell) <= set("-: ") for cell in cells):
            continue
        rows.append(cells)
    if len(rows) < 2:
        return []
    header = [cell.lower() for cell in rows[0]]
    mapped = [_alias(cell) for cell in header]
    records = []
    for row in rows[1:]:
        record = {}
        for index, cell in enumerate(row):
            key = mapped[index] if index < len(mapped) else None
            if key:
                record[key] = cell
        if record:
            records.append(record)
    return records


def dictionary_from_records(records: list[dict]) -> dict:
    fields: dict[str, dict] = {}
    for record in records:
        name = clean_string(record.get("field") or "")
        if not name:
            continue
        spec = {"source_field": name}
        for key in ("unit", "type", "description", "primary_key", "missing", "allowed",
                    "sentinels", "precision"):
            value = record.get(key)
            if isinstance(value, str) and value.strip():
                spec[key] = value.strip()
        for key in ("min", "max"):
            value = record.get(key)
            if value is not None and str(value).strip() != "":
                try:
                    spec[key] = float(str(value).replace(",", ""))
                except ValueError:
                    spec[key] = str(value)
        fields[name] = spec
    return fields


def load_dictionary(path: Path) -> dict:
    suffix = path.suffix.lower()
    if suffix == ".json":
        payload = json.loads(path.read_text(encoding="utf-8", errors="replace"))
        if isinstance(payload, dict):
            payload = payload.get("fields") or payload.get("dictionary") or payload
        if isinstance(payload, dict):
            records = [{"field": name, **value} for name, value in payload.items()
                       if isinstance(value, dict)]
        else:
            records = payload
        return {"fields": dictionary_from_records(records or []), "file": str(path)}
    if suffix in (".md", ".txt"):
        text = path.read_text(encoding="utf-8", errors="replace")
        records = parse_markdown_table(text)
        if records:
            return {"fields": dictionary_from_records(records), "file": str(path)}
        if suffix == ".txt":
            table = read_table(path)
            records = [{"field": row[0], "unit": row[1] if len(row) > 1 else ""}
                       for row in table.get("rows") or [] if row and row[0].strip()]
            return {"fields": dictionary_from_records(records), "file": str(path)}
        return {"fields": {}, "file": str(path), "note": "no table found in the markdown"}
    table = read_table(path)
    header = [str(cell).lower() for cell in table.get("columns") or []]
    records = []
    for row in table.get("rows") or []:
        record = {}
        for index, cell in enumerate(row):
            if index < len(header):
                key = _alias(header[index])
                if key:
                    record[key] = cell
        if record:
            records.append(record)
    return {"fields": dictionary_from_records(records), "file": str(path),
            "columns": table.get("columns")}


def load_rules(path: Path) -> dict:
    suffix = path.suffix.lower()
    if suffix == ".json":
        payload = json.loads(path.read_text(encoding="utf-8", errors="replace"))
        return {"config": payload if isinstance(payload, dict) else {"rules": payload},
                "file": str(path), "text": ""}
    text = path.read_text(encoding="utf-8", errors="replace")
    config = parse_rules_from_text(text)
    return {"config": config, "file": str(path), "text": text}


def parse_rules_from_text(text: str) -> dict:
    """Pull the machine-readable parts out of a markdown workorder or QC note."""
    config: dict = {}
    sentinels: list[str] = []
    for match in re.finditer(r"(?:sentinel|哨兵|缺失码|missing code|missing_codes)[^0-9\-]{0,20}"
                             r"([-0-9.,，、 ]{2,60})", text, flags=re.I):
        for token in re.split(r"[,，、\s]+", match.group(1)):
            token = token.strip()
            if token and re.fullmatch(r"-?\d+(?:\.\d+)?", token):
                sentinels.append(token)
    if sentinels:
        config["sentinels"] = sorted(set(sentinels))
    keys = re.search(r"(?:primary key|主键|唯一键|key\s*[:：])\s*[:：]?\s*([\w\- ,，、;；]+)",
                     text, flags=re.I)
    if keys:
        parts = [part.strip() for part in re.split(r"[,，、;；]+", keys.group(1))
                 if part.strip() and not part.strip().lower().startswith(("and", "或", "or"))]
        if parts:
            config["primary_key"] = parts[:4]
    # "field unit = X" or "unit: X" lines
    units: dict[str, str] = {}
    for match in re.finditer(r"([A-Za-z_][\w .\-]{1,30})[^.\n]{0,30}?(?:unit|单位)\s*[:=：]\s*"
                             r"([A-Za-zµμ%/°]+[\wµμ°/.\-]*)", text, flags=re.I):
        units[match.group(1).strip()] = match.group(2).strip()
    if units:
        config["units"] = units
    ranges: dict[str, dict] = {}
    for match in re.finditer(r"([A-Za-z_][\w .\-]{1,30})[^.\n]{0,40}?"
                             r"(?:range|范围|bounds|允许)\s*[:=：]?\s*"
                             r"[\[\(]?\s*(-?[\d.]+)\s*[,，~–-]\s*(-?[\d.]+)\s*[\]\)]?", text,
                             flags=re.I):
        ranges[match.group(1).strip()] = {"min": float(match.group(2)),
                                         "max": float(match.group(3))}
    if ranges:
        config["ranges"] = ranges
    if re.search(r"[Dd]o not impute|不得插补|不要插补|禁止插补|no imputation", text):
        config["impute"] = False
    if re.search(r"unit conversion|单位换算|convert.*unit", text, flags=re.I):
        config["convert_units"] = True
    return config
