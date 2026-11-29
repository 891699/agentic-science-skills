#!/usr/bin/env python3
"""Emit the bilingual deliverable: polished English and its Chinese rendering, side by side.

The polish task often asks for a bilingual comparison. This script pairs the polished
English with an authored Chinese translation, checks that every locked glossary term is
rendered the same way everywhere, and writes a table a reviewer can read in one pass.

Usage:
    python bilingual.py --work WORK [--glossary submission/glossary/seed-ml-zh.csv]
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path


def load(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def load_glossary(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return [row for row in csv.DictReader(handle) if row.get("en") and row.get("zh")]


def norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


def evaluate(segments: list[dict], polished: list[dict], translations: dict[str, str],
             glossary: list[dict]) -> dict:
    problems: list[dict] = []
    rows: list[dict] = []
    polished_by_id = {row["id"]: row.get("polished") or "" for row in polished}

    def fail(check: str, where: str, detail: str) -> None:
        problems.append({"check": check, "where": where, "detail": detail})

    for segment in segments:
        sid = segment["id"]
        english = polished_by_id.get(sid, "")
        chinese = (translations.get(sid) or "").strip()
        if not chinese:
            fail("bilingual_coverage", sid, "no Chinese rendering for this segment")
            rows.append({"id": sid, "en": english, "zh": "", "terms": [], "status": "missing"})
            continue
        terms = []
        for term in glossary:
            if term["en"].lower() in english.lower():
                terms.append(term)
                if term["zh"] not in chinese:
                    fail("term_locked", sid,
                         f"{term['en']!r} should be rendered {term['zh']!r} in this segment")
        rows.append({"id": sid, "en": english, "zh": chinese,
                     "terms": [term["zh"] for term in terms],
                     "status": "ok" if all(term["zh"] in chinese for term in terms) else "term_miss"})

    # the same English term must not get two Chinese renderings in different segments
    seen: dict[str, set] = {}
    for term in glossary:
        seen[term["en"]] = {row["zh"] for row in glossary if row["en"] == term["en"]}
    for term, renderings in seen.items():
        if len(renderings) > 1:
            fail("term_consistency", term, f"glossary holds several renderings: {sorted(renderings)}")

    hard = [problem for problem in problems if problem["check"] in
            ("bilingual_coverage", "term_locked", "term_consistency")]
    return {
        "schema": "polish-bilingual/1.0",
        "segments": len(segments),
        "translated": sum(1 for row in rows if row["status"] != "missing"),
        "terms_locked": sum(len(row["terms"]) for row in rows),
        "rows": rows,
        "failures": hard,
        "status": "success" if not hard else "partial",
    }


def render(report: dict) -> str:
    lines = ["# Bilingual comparison", "",
             "Polished English on the left, the Chinese rendering on the right. Term column "
             "lists the locked glossary renderings that appear in both.", "",
             "| id | polished English | 中文 | locked terms |", "|---|---|---|---|"]
    for row in report["rows"]:
        english = (row["en"] or "").replace("|", "/")
        chinese = (row["zh"] or "").replace("|", "/")
        terms = ", ".join(row["terms"]) or "—"
        lines.append(f"| {row['id']} | {english} | {chinese} | {terms} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, default=Path("work"))
    ap.add_argument("--glossary", type=Path,
                    default=Path(__file__).resolve().parent.parent / "glossary" / "seed-ml-zh.csv")
    ap.add_argument("--translations", type=Path, default=None)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args(argv)

    work = args.work
    segments = load(work / "segments.json", {})
    segments = segments.get("segments") if isinstance(segments, dict) else segments
    polished = [row for row in (load(work / "polished.jsonl", []) or [])] if False else [
        json.loads(line) for line in
        (work / "polished.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    translations = load(args.translations or (work / "bilingual-zh.json"), {})
    glossary = load_glossary(args.glossary)

    report = evaluate(segments or [], polished, translations, glossary)
    out = args.out or work
    (out / "bilingual.md").write_text(render(report), encoding="utf-8")
    (out / "bilingual_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print("BILINGUAL " + json.dumps({
        "status": report["status"], "segments": report["segments"],
        "translated": report["translated"], "terms_locked": report["terms_locked"],
        "failures": len(report["failures"])}, ensure_ascii=False))
    return 0 if report["status"] == "success" else 1


if __name__ == "__main__":
    raise SystemExit(main())
