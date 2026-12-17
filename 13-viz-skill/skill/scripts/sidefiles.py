#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Find the side files a case ships: data, dictionary and analysis rules."""

from __future__ import annotations

import json
import re
from pathlib import Path

DATA_SUFFIXES = {".csv", ".tsv", ".txt", ".tab", ".dat", ".xlsx", ".xlsm", ".json",
                 ".db", ".sqlite", ".sqlite3", ".db3"}

DICTIONARY_HINTS = ("dict", "dictionary", "codebook", "schema", "数据字典", "字段", "变量说明")
RULE_HINTS = ("rule", "rules", "spec", "analysis", "plan", "统计方案", "分析", "规则")
WORKORDER_HINTS = ("workorder", "order", "task", "readme", "工单", "任务书", "说明")


def classify_files(input_dir: Path) -> dict:
    found = {"data": [], "dictionaries": [], "rules": [], "workorders": []}
    if not input_dir.exists():
        return found
    for path in sorted(input_dir.rglob("*")):
        if not path.is_file():
            continue
        name = path.name.lower()
        suffix = path.suffix.lower()
        if suffix in (".md", ".yaml", ".yml"):
            if any(hint in name for hint in DICTIONARY_HINTS):
                found["dictionaries"].append(path)
            elif any(hint in name for hint in RULE_HINTS):
                found["rules"].append(path)
            else:
                found["workorders"].append(path)
        elif suffix in DATA_SUFFIXES:
            if any(hint in name for hint in DICTIONARY_HINTS):
                found["dictionaries"].append(path)
            elif any(hint in name for hint in RULE_HINTS):
                found["rules"].append(path)
            elif path.name.lower() in ("case.json", "task.json", "metadata.json"):
                found["workorders"].append(path)
            else:
                found["data"].append(path)
    return found


def load_dictionary(path: Path) -> dict:
    """Read a dictionary in JSON, CSV or markdown-table form into {field: {...}}."""
    suffix = path.suffix.lower()
    fields: dict[str, dict] = {}
    if suffix == ".json":
        payload = json.loads(path.read_text(encoding="utf-8", errors="replace"))
        if isinstance(payload, dict):
            payload = payload.get("fields") or payload
        if isinstance(payload, dict):
            for name, value in payload.items():
                if isinstance(value, dict):
                    fields[name] = value
        elif isinstance(payload, list):
            for item in payload:
                if isinstance(item, dict):
                    name = item.get("field") or item.get("name") or item.get("column")
                    if name:
                        fields[str(name)] = item
        return fields
    if suffix == ".md":
        rows = []
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line.startswith("|"):
                continue
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            if all(set(cell) <= set("-: ") for cell in cells):
                continue
            rows.append(cells)
        if len(rows) >= 2:
            header = [cell.lower() for cell in rows[0]]
            for row in rows[1:]:
                record = {header[i]: row[i] for i in range(min(len(header), len(row)))}
                name = record.get("field") or record.get("字段") or record.get("column")
                if name:
                    fields[name] = record
        return fields
    # CSV/TSV
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return fields
    delimiter = "\t" if "\t" in lines[0] else ","
    header = [cell.strip().lower() for cell in lines[0].split(delimiter)]
    for line in lines[1:]:
        cells = [cell.strip() for cell in line.split(delimiter)]
        record = {header[i]: cells[i] for i in range(min(len(header), len(cells)))}
        name = record.get("field") or record.get("字段") or record.get("column")
        if name:
            fields[name] = record
    return fields


def load_rules(path: Path, task_text: str = "") -> dict:
    suffix = path.suffix.lower()
    config: dict = {}
    if suffix == ".json":
        try:
            payload = json.loads(path.read_text(encoding="utf-8", errors="replace"))
            if isinstance(payload, dict):
                config.update(payload)
        except Exception:  # noqa: BLE001
            pass
        return config
    text = path.read_text(encoding="utf-8", errors="replace")
    return parse_rules_text(text)


def parse_rules_text(text: str) -> dict:
    config: dict = {}
    match = re.search(r"(?:group|分组|组别)\s*[:：=]\s*([A-Za-z_][\w\-. ]{1,40})", text, re.I)
    if match:
        config["group"] = match.group(1).strip()
    match = re.search(r"(?:target|outcome|目标|因变量|响应)\s*[:：=]\s*([A-Za-z_][\w\-. ]{1,40})",
                      text, re.I)
    if match:
        config["target"] = match.group(1).strip()
    match = re.search(r"(?:alpha|α|显著性水平)\s*[:：=]?\s*(0?\.\d+)", text, re.I)
    if match:
        try:
            config["alpha"] = float(match.group(1))
        except ValueError:
            pass
    if re.search(r"配对|paired", text, re.I):
        config["paired"] = True
    return config
