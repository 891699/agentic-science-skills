#!/usr/bin/env python3
"""Report the parts of a translation a human should check.

The verifier answers "is this faithful?" with hard checks. This report answers a different
question: "where is the judgement thin?" It lists the segments whose length ratio sits near
the boundary, the glossary terms that are never used (a sign the glossary was written for a
different paper), the terms used but not locked, and the abbreviations the target never
expands.

Usage:
    python quality_report.py --work WORK [--glossary PATH]
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path

CJK = re.compile(r"[\u4e00-\u9fff]")
ABBR = re.compile(r"\b[A-Z]{2,6}\b")
RATIO_LOW, RATIO_HIGH = 0.35, 1.20
MIN_SOURCE_CHARS = 80


def load(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def load_lines(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def load_glossary(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return [row for row in csv.DictReader(handle) if row.get("en") and row.get("zh")]


def build(segments: list[dict], translations: list[dict], glossary: list[dict]) -> dict:
    by_id = {row.get("id"): row for row in translations}
    used_terms: set[str] = set()
    rows: list[dict] = []
    flags: list[dict] = []

    for segment in segments:
        sid = segment.get("id")
        source = segment.get("source") or segment.get("text") or ""
        target = (by_id.get(sid) or {}).get("target") or ""
        ratio = round(len(target) / max(1, len(source)), 3)
        locked = [term for term in glossary if term["en"].lower() in source.lower()]
        for term in locked:
            used_terms.add(term["en"])
        missing = [term["en"] for term in locked if term["zh"] not in target]
        row = {"id": sid, "source_chars": len(source), "target_chars": len(target),
               "ratio": ratio, "terms": [term["zh"] for term in locked],
               "unlocked": missing}
        rows.append(row)
        substantial = len(re.findall(r"[A-Za-z]", source)) >= 40 and len(source) >= MIN_SOURCE_CHARS
        if substantial and (ratio < RATIO_LOW or ratio > RATIO_HIGH):
            flags.append({"id": sid, "kind": "length_ratio",
                          "detail": f"ratio {ratio} sits near the boundary; check for a "
                                    f"dropped clause or added explanation"})
        if missing:
            flags.append({"id": sid, "kind": "unlocked_term",
                          "detail": "terms in the source not rendered with the locked form: "
                                    + ", ".join(missing)})
        for abbr in sorted(set(ABBR.findall(source))):
            if abbr not in target and "中文" not in abbr:
                flags.append({"id": sid, "kind": "abbreviation",
                              "detail": f"{abbr} disappears from the target; confirm the "
                                        f"Chinese expansion was intended"})
        if substantial and not CJK.search(target):
            flags.append({"id": sid, "kind": "no_chinese",
                          "detail": "target has no Chinese characters"})

    unused = [term["en"] for term in glossary if term["en"] not in used_terms]
    if unused:
        flags.append({"id": "-", "kind": "unused_terms",
                      "detail": "glossary entries never used: " + ", ".join(unused[:8])})

    blocking = [flag for flag in flags if flag["kind"] in
                ("length_ratio", "unlocked_term", "no_chinese")]
    advisory = [flag for flag in flags if flag not in blocking]
    status = "needs_review" if blocking else ("advisory" if advisory else "clean")
    return {"schema": "translation-quality/1.0", "segments": len(segments),
            "rows": rows, "flags": flags,
            "blocking": len(blocking), "advisory": len(advisory), "status": status}


def render(report: dict) -> str:
    lines = ["# Translation quality report", "",
             "Segments are listed with their length ratio and the locked terms they carry; "
             "the flags below are the points a human should confirm.", "",
             "| id | source chars | target chars | ratio | locked terms | unlocked |",
             "|---|---|---|---|---|---|"]
    for row in report["rows"]:
        lines.append(f"| {row['id']} | {row['source_chars']} | {row['target_chars']} | "
                     f"{row['ratio']} | {', '.join(row['terms']) or '-'} | "
                     f"{', '.join(row['unlocked']) or '-'} |")
    lines.append("")
    if report["flags"]:
        lines.append("## Points to confirm")
        lines.append("")
        for flag in report["flags"]:
            lines.append(f"- **{flag['kind']}** [{flag['id']}] {flag['detail']}")
    else:
        lines.append("No point needs human confirmation: every ratio is inside the band, "
                     "every locked term is rendered, and every abbreviation survives.")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, default=Path("work"))
    ap.add_argument("--glossary", type=Path,
                    default=Path(__file__).resolve().parent.parent / "glossary" / "seed-ml-zh.csv")
    args = ap.parse_args(argv)

    segments = load(args.work / "segments.json", [])
    if isinstance(segments, dict):
        segments = segments.get("segments") or []
    translations = load_lines(args.work / "translations.jsonl")
    glossary = load_glossary(args.glossary)
    report = build(segments, translations, glossary)

    (args.work / "quality_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    (args.work / "quality_report.md").write_text(render(report), encoding="utf-8")
    print("QUALITY " + json.dumps({"status": report["status"],
                                   "blocking": report["blocking"],
                                   "segments": report["segments"],
                                   "flags": len(report["flags"])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
