#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read a label-correction case: figures, label edits, glossary, target language, fonts.

A case gives the original figure, the target labels with their location or object
description, the confirmed replacement text (or a zh-en glossary), the target language
version and the font requirement. Nothing here invents text: a label without a confirmed
replacement is reported as unresolved, not guessed.
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

CASE_KEYS = ("labels", "label_edits", "edits", "targets", "labels_zh_en", "label_table")
LANG_ALIASES = {
    "zh": "zh", "cn": "zh", "chinese": "zh", "中文": "zh", "汉语": "zh", "中": "zh",
    "en": "en", "english": "en", "英文": "en", "英语": "en", "英": "en",
    "bilingual": "bilingual", "zh-en": "bilingual", "zh_en": "bilingual",
    "双语": "bilingual", "中英": "bilingual", "中英双语": "bilingual",
}
TEXT_EXT = (".json", ".csv", ".tsv", ".md", ".txt", ".yaml", ".yml")


def parse_language(value) -> str:
    if not value:
        return "zh"
    text = str(value).strip().lower()
    for key, target in LANG_ALIASES.items():
        if key in text:
            return target
    return "bilingual" if ("zh" in text and "en" in text) else "zh"


def discover(input_dir: Path) -> dict:
    figures, label_files, glossary_files, style_files = [], [], [], []
    for path in sorted(input_dir.rglob("*")):
        if not path.is_file():
            continue
        name = path.name.lower()
        suffix = path.suffix.lower()
        relative = path.relative_to(input_dir).as_posix()
        if suffix in (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".svg", ".pdf"):
            figures.append(path)
            continue
        if suffix not in TEXT_EXT:
            continue
        if any(hint in name for hint in ("glossary", "term", "术语", "对照表", "翻译")):
            glossary_files.append(path)
        elif any(hint in name for hint in ("label", "文本", "文字", "标签", "text", "edit")):
            label_files.append(path)
        elif any(hint in name for hint in ("style", "font", "字体", "样式", "格式")):
            style_files.append(path)
    spec = None
    for candidate in ("labels.json", "label_edits.json", "label_table.json", "labels.csv",
                      "label_edits.csv"):
        path = input_dir / candidate
        if path.exists():
            spec = path
            break
    return {"figures": figures, "labels": label_files, "glossary": glossary_files,
            "style": style_files, "label_table": spec, "relative": relative}


def _norm_bbox(value, image_size: tuple[int, int]) -> list[float]:
    """Accept [x, y, w, h] or {x,y,w,h} or {"bbox":[...]}; normalise to pixel ints."""
    if value is None:
        return []
    if isinstance(value, dict):
        if "bbox" in value:
            value = value["bbox"]
        elif all(k in value for k in ("x", "y", "w", "h")):
            value = [value["x"], value["y"], value["w"], value["h"]]
        elif all(k in value for k in ("x", "y", "width", "height")):
            value = [value["x"], value["y"], value["width"], value["height"]]
        else:
            return []
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        return []
    numbers = [float(item) for item in value]
    if max(numbers) <= 1.0001:
        width, height = image_size
        return [round(numbers[0] * width), round(numbers[1] * height),
                round(numbers[2] * width), round(numbers[3] * height)]
    return [round(item) for item in numbers]


def load_labels(input_dir: Path, case: dict, image_size: tuple[int, int] = (1000, 1000)) -> list[dict]:
    """Collect label edits from case.json, a label file or a label table."""
    raw: list = []
    for key in CASE_KEYS:
        if isinstance(case.get(key), list):
            raw = list(case[key])
            break
        if isinstance(case.get(key), dict) and all(
                isinstance(value, dict) for value in case[key].values()):
            raw = [dict(value, id=key_name) for key_name, value in case[key].items()]
            break
    if not raw:
        for path in [case.get("_label_table")] if case.get("_label_table") else \
                [item for item in (case.get("_label_files") or [])]:
            if not path:
                continue
            path = Path(path)
            try:
                if path.suffix.lower() in (".json",):
                    payload = json.loads(path.read_text(encoding="utf-8", errors="replace"))
                    if isinstance(payload, dict):
                        for key in CASE_KEYS:
                            if isinstance(payload.get(key), list):
                                raw = payload[key]
                                break
                        else:
                            raw = payload.get("labels") or []
                    elif isinstance(payload, list):
                        raw = payload
                elif path.suffix.lower() in (".csv", ".tsv"):
                    delimiter = "\t" if path.suffix.lower() == ".tsv" else ","
                    with path.open(encoding="utf-8-sig", newline="") as handle:
                        raw = list(csv.DictReader(handle, delimiter=delimiter))
            except Exception:  # noqa: BLE001
                continue
            if raw:
                break
    edits = []
    for index, item in enumerate(raw or []):
        if not isinstance(item, dict):
            continue
        old = item.get("old") or item.get("original") or item.get("old_text") or \
            item.get("原文字") or item.get("旧文字") or item.get("text") or ""
        new = item.get("new") or item.get("correct") or item.get("new_text") or \
            item.get("替换文字") or item.get("新文字") or item.get("correct_text") or ""
        zh = item.get("zh") or item.get("cn") or item.get("中文") or ""
        en = item.get("en") or item.get("english") or item.get("英文") or ""
        if isinstance(new, dict):
            zh = zh or new.get("zh") or new.get("cn") or ""
            en = en or new.get("en") or new.get("english") or ""
            new = zh or en or ""
        edits.append({
            "id": item.get("id") or item.get("label_id") or f"L{index + 1}",
            "old": str(old).strip(),
            "new": str(new).strip(),
            "zh": str(zh).strip(),
            "en": str(en).strip(),
            "bbox": _norm_bbox(item.get("bbox") or item.get("position") or item.get("box"),
                               image_size),
            "object": item.get("object") or item.get("描述") or item.get("location") or "",
            "anchor": item.get("anchor") or item.get("align") or "center",
            "font_size": item.get("font_size") or item.get("size"),
            "color": item.get("color") or item.get("colour"),
            "background": item.get("background"),
            "language": parse_language(item.get("language") or item.get("lang") or ""),
            "note": item.get("note") or "",
        })
    return edits


def load_glossary(input_dir: Path, case: dict) -> dict:
    payload: dict = {}
    for key in ("glossary", "terms", "zh_en", "translations"):
        if isinstance(case.get(key), dict):
            payload.update({str(k).strip(): str(v).strip() for k, v in case[key].items()})
    for path in case.get("_glossary_files") or []:
        path = Path(path)
        try:
            if path.suffix.lower() == ".json":
                data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
                if isinstance(data, dict):
                    for key in ("glossary", "terms", "zh_en"):
                        if isinstance(data.get(key), dict):
                            data = data[key]
                            break
                    payload.update({str(k): str(v) for k, v in data.items()
                                    if isinstance(v, (str, int, float))})
                elif isinstance(data, list):
                    for row in data:
                        if isinstance(row, dict):
                            zh = row.get("zh") or row.get("cn") or row.get("中文")
                            en = row.get("en") or row.get("english") or row.get("英文")
                            if zh and en:
                                payload[str(zh)] = str(en)
            elif path.suffix.lower() in (".csv", ".tsv"):
                with path.open(encoding="utf-8-sig", newline="") as handle:
                    reader = csv.DictReader(handle, delimiter="\t" if path.suffix.lower() == ".tsv"
                                            else ",")
                    for row in reader:
                        zh = row.get("zh") or row.get("cn") or row.get("中文")
                        en = row.get("en") or row.get("english") or row.get("英文")
                        if zh and en:
                            payload[str(zh).strip()] = str(en).strip()
            else:
                text = path.read_text(encoding="utf-8", errors="replace")
                for match in re.finditer(r"([^\s|,:：]+)\s*[\|,，:：]\s*([A-Za-z][^\n|]*)", text):
                    payload[match.group(1).strip()] = match.group(2).strip()
        except Exception:  # noqa: BLE001
            continue
    return payload


def load_case(input_dir: Path) -> dict:
    case = {}
    case_path = input_dir / "case.json"
    if case_path.exists():
        try:
            case = json.loads(case_path.read_text(encoding="utf-8", errors="replace"))
        except Exception:  # noqa: BLE001
            case = {}
    task_text = ""
    for name in ("task.md", "task.txt"):
        path = input_dir / name
        if path.exists():
            task_text += path.read_text(encoding="utf-8", errors="replace")
    found = discover(input_dir)
    case["_label_files"] = [str(item) for item in found["labels"]]
    case["_label_table"] = str(found["label_table"]) if found["label_table"] else None
    case["_glossary_files"] = [str(item) for item in found["glossary"]]
    case["_figures"] = [str(item) for item in found["figures"]]
    case["_style_files"] = [str(item) for item in found["style"]]
    case["_task_text"] = task_text
    case["_language"] = parse_language(
        case.get("language") or case.get("target_language") or case.get("lang") or
        (re.search(r"语言[^。\n]{0,6}(中文|英文|双语)", task_text).group(1)
         if re.search(r"语言[^。\n]{0,6}(中文|英文|双语)", task_text) else ""))
    return case
