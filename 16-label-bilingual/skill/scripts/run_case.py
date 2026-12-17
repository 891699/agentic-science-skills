#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Entry point: correct figure labels and typeset the requested language version.

    read case → resolve text (glossary, no invention) → edit labels (raster or SVG) →
    reflow (wrap, fit, bilingual lines) → verify → report

Only the label boxes (or the target <text> nodes) change; the rest of the figure is proven
untouched. The label check lists every label: old text, new text, language, lines, size,
fit and status.

Usage:
    python run_case.py --input /input --out /app/output [--language zh|en|bilingual]
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import case_io  # noqa: E402
import edit_image  # noqa: E402
import edit_svg  # noqa: E402
import text_layout  # noqa: E402

CONTRACT_HINTS = [
    ("image", "updated/"), ("figure", "updated/"), ("图", "updated/"), ("image", "updated/"),
    ("label", "label_check.json"), ("check", "label_check.json"), ("核对", "label_check.json"),
    ("text", "label_check.json"), ("report", "report.md"), ("报告", "report.md"),
    ("valid", "validation.json"), ("校验", "validation.json"),
    ("log", "run.log"), ("raw", "raw/"),
]


def jsonable(value):
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    return value


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def map_contract(fields: list[str]) -> dict:
    out = {}
    for field in fields:
        lowered = field.lower()
        target = "report.md"
        for hint, artifact in CONTRACT_HINTS:
            if hint in lowered:
                target = artifact
                break
        out[field] = {"file": target, "note": f"produced by the label-correction skill ({field})"}
    return out


def resolve_text(edit: dict, glossary: dict, language: str) -> dict:
    """Fill zh/en from the confirmed table; never invent a translation."""
    zh = edit.get("zh") or ""
    en = edit.get("en") or ""
    new = edit.get("new") or ""
    if new:
        if text_layout.contains_cjk(new):
            zh = zh or new
        else:
            en = en or new
    unresolved = []
    if zh and not en:
        if zh in glossary:
            en = glossary[zh]
        else:
            for key, value in glossary.items():
                if key.strip().lower() == zh.strip().lower():
                    en = value
                    break
    if en and not zh:
        reverse = {value.strip().lower(): key for key, value in glossary.items()}
        if en.strip().lower() in reverse:
            zh = reverse[en.strip().lower()]
    if language == "zh" and not zh:
        unresolved.append("no Chinese text and no glossary entry")
    if language == "en" and not en:
        unresolved.append("no English text and no glossary entry")
    if language == "bilingual" and (not zh or not en):
        unresolved.append("bilingual requested but one language is missing (no glossary match)")
    return {"new": zh or en, "zh": zh, "en": en, "unresolved": unresolved}


def language_check(record: dict, language: str) -> dict:
    lines = record.get("lines") or []
    joined = " ".join(lines)
    problems = []
    if language == "zh":
        if not text_layout.contains_cjk(joined):
            problems.append("Chinese version contains no Chinese characters")
        if record.get("en") and not record.get("zh"):
            problems.append("only English text available")
    elif language == "en":
        if text_layout.contains_cjk(joined):
            problems.append("English version contains Chinese characters")
        if record.get("zh") and not record.get("en"):
            problems.append("only Chinese text available")
    else:
        if not text_layout.contains_cjk(joined):
            problems.append("bilingual version has no Chinese line")
        if len(lines) < 2:
            problems.append("bilingual version has fewer than two lines")
    return {"ok": not problems, "problems": problems}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=Path("/input"))
    parser.add_argument("--out", type=Path, default=Path("/app/output"))
    parser.add_argument("--language", default=None)
    parser.add_argument("--font", default=None)
    args = parser.parse_args(argv)

    started = time.time()
    input_dir = args.input if args.input.exists() else Path("/app/input")
    out_dir = args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    log_lines: list[str] = []

    def log(message: str) -> None:
        stamp = dt.datetime.now().strftime("%H:%M:%S")
        log_lines.append(f"{stamp} {message}")
        print(f"[label] {message}", file=sys.stderr)

    case = case_io.load_case(input_dir)
    case_id = str(case.get("case_id") or case.get("id") or input_dir.name or "case")
    language = case_io.parse_language(args.language or case.get("_language") or "zh")
    log(f"case_id={case_id} language={language} input={input_dir}")

    figures = [Path(item) for item in case["_figures"]]
    image_size = (1000, 1000)
    if figures and figures[0].suffix.lower() in (".png", ".jpg", ".jpeg", ".tif", ".tiff"):
        try:
            from PIL import Image  # type: ignore
            with Image.open(figures[0]) as image:
                image_size = image.size
        except Exception:  # noqa: BLE001
            pass
    edits = case_io.load_labels(input_dir, case, image_size)
    glossary = case_io.load_glossary(input_dir, case)
    log(f"labels={len(edits)} glossary={len(glossary)} figures={[p.name for p in figures]}")

    font_required = None
    for key in ("font", "font_family", "font_requirement"):
        if isinstance(case.get(key), str) and case[key].strip():
            font_required = case[key].strip()
            break
    needs_cjk = language in ("zh", "bilingual")
    font_path = args.font or text_layout.find_font("cjk" if needs_cjk else "latin",
                                                   [font_required] if font_required else None)
    if needs_cjk and font_path and not text_layout.contains_cjk("中"):
        font_path = text_layout.find_font("cjk", [font_required] if font_required else None)
    font_file = Path(font_path).name if font_path else None
    log(f"font={font_file}")

    raw_dir = out_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    sources = []
    for path in figures:
        shutil.copyfile(path, raw_dir / path.name)
        sources.append({"name": path.name, "sha256": sha256_of(path),
                        "bytes": path.stat().st_size})
    updated_dir = out_dir / "updated"
    updated_dir.mkdir(parents=True, exist_ok=True)

    resolved = []
    for edit in edits:
        update = resolve_text(edit, glossary, language)
        edit.update(update)
        resolved.append(edit)

    limits: list[str] = []
    figure_records = []
    for path in figures:
        out_path = updated_dir / (path.stem + ".corrected" +
                                  (".svg" if path.suffix.lower() == ".svg" else ".png"))
        if path.suffix.lower() == ".svg":
            result = edit_svg.edit_svg(path, resolved, language, font_required, out_path)
            figure_records.append({"figure": path.name, "output": out_path.name,
                                   "result": result, "kind": "svg"})
            log(f"svg {path.name}: {sum(1 for r in result['records'] if r.get('status') == 'edited')} "
                f"labels edited, unchanged={result.get('unchanged')}")
        elif path.suffix.lower() in (".png", ".jpg", ".jpeg", ".tif", ".tiff"):
            if not font_path:
                limits.append(f"{path.name}: no usable font found, labels not drawn")
                figure_records.append({"figure": path.name, "output": None,
                                       "records": [], "kind": "raster", "error": "no font"})
                continue
            result = edit_image.edit_raster(path, resolved, language, font_path, out_path)
            figure_records.append({"figure": path.name, "output": out_path.name,
                                   "result": result, "kind": "raster"})
            log(f"raster {path.name}: edited={sum(1 for r in result['records'] if r.get('status') == 'edited')} "
                f"changed={result['changed_pixels']} outside={result['changed_outside_boxes']}")
        else:
            limits.append(f"{path.name}: unsupported figure format")
            log(f"unsupported {path.name}")

    # label check table + validation
    label_rows = []
    seen = set()
    for record in figure_records:
        items = (record.get("result") or {}).get("records") or []
        for item in items:
            if item.get("id") in seen:
                continue
            seen.add(item.get("id"))
            lang = language_check(item, language)
            label_rows.append({
                "id": item.get("id"), "old": item.get("old"), "new": item.get("new"),
                "zh": next((e.get("zh") for e in resolved if e.get("id") == item.get("id")), ""),
                "en": next((e.get("en") for e in resolved if e.get("id") == item.get("id")), ""),
                "language": language, "status": item.get("status"),
                "lines": item.get("lines"), "font_size": item.get("font_size"),
                "fit": item.get("fit"), "object": item.get("object"),
                "language_ok": lang["ok"], "language_problems": lang["problems"],
                "note": item.get("reason") or
                        ("; ".join(next((e.get("unresolved") for e in resolved
                                          if e.get("id") == item.get("id")), []) or []))})
    (out_dir / "label_check.json").write_text(json.dumps(jsonable(label_rows), ensure_ascii=False,
                                                         indent=1), encoding="utf-8")
    edited_ok = [row for row in label_rows if row["status"] == "edited" and row["language_ok"]
                 and row.get("fit") is not False]
    unresolved = [row for row in label_rows if row["status"] != "edited" or
                  not row["language_ok"] or row.get("fit") is False]
    fits = all(row.get("fit") is not False for row in label_rows if row["status"] == "edited")
    preserved = all((record.get("result") or {}).get("changed_outside_boxes", 0) == 0 and
                    (record.get("result") or {}).get("unchanged", True)
                    for record in figure_records if record.get("result"))
    validation = {
        "labels_total": len(label_rows), "labels_edited_ok": len(edited_ok),
        "unresolved": unresolved, "all_fit": fits, "content_preserved": preserved,
        "language": language, "font": font_file,
        "ok": bool(label_rows) and not unresolved and fits and preserved,
    }
    (out_dir / "validation.json").write_text(json.dumps(jsonable(validation), ensure_ascii=False,
                                                        indent=1), encoding="utf-8")

    report_lines = ["# 标签修正与排版报告", "",
                    "## 1. 输入", "",
                    f"- 图稿：{', '.join(p.name for p in figures) or '无'}",
                    f"- 语言版本：{language}",
                    f"- 字体：{font_file}",
                    f"- 术语表条目：{len(glossary)}",
                    "", "## 2. 标签核对", "",
                    "| id | 原文字 | 新文字 | 行数 | 字号 | 状态 |",
                    "|---|---|---|---|---|---|"]
    for row in label_rows:
        new_text = " / ".join(row.get("lines") or [row.get("new") or ""])
        report_lines.append(f"| {row['id']} | {row.get('old')} | {new_text} | "
                            f"{len(row.get('lines') or [])} | {row.get('font_size')} | "
                            f"{row['status']}{'' if row['language_ok'] else ' (语言不符)'} |")
    report_lines += ["", "## 3. 校验", "",
                     f"- 标签总数 {validation['labels_total']}，正确编辑 {validation['labels_edited_ok']}，"
                     f"未解决 {len(unresolved)}",
                     f"- 全部排版适配：{fits}；非目标区域未改动：{preserved}",
                     "", "## 4. 限制", ""]
    for item in limits:
        report_lines.append(f"- {item}")
    if unresolved:
        report_lines.append(f"- 未解决标签：{', '.join(str(r['id']) for r in unresolved)}")
    if language == "bilingual" and not glossary:
        report_lines.append("- 未提供术语表：双语版本只能使用案例中已给出的中英文本")
    (out_dir / "report.md").write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    contract = case.get("output_contract") or {}
    fields = list(contract.keys()) if isinstance(contract, dict) else (
        [str(item) for item in contract] if isinstance(contract, list) else [])
    results = map_contract(fields) if fields else {}
    results.update({"updated": "updated/", "label_check": "label_check.json",
                    "validation": "validation.json", "report": "report.md", "raw": "raw/",
                    "log": "run.log"})
    status = "success" if validation["ok"] else ("partial" if label_rows else "failed")
    output = {"schema": "label-correction/result/1.0", "case_id": case_id, "status": status,
              "output_contract": case.get("output_contract"), "results": results,
              "language": language, "font": font_file,
              "figures": [{"input": item["figure"], "output": item.get("output")}
                          for item in figure_records],
              "labels": label_rows, "validation": validation, "sources": sources,
              "limits": limits,
              "run": {"started": dt.datetime.now().isoformat(),
                      "wall_s": round(time.time() - started, 2), "tool": "label-skill/1.0"}}
    (out_dir / "result.json").write_text(json.dumps(jsonable(output), ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    (out_dir / "run.log").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    log(f"done status={status} edited={len(edited_ok)}/{len(label_rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
