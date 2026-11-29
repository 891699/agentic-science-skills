#!/usr/bin/env python3
"""Declare what the notes do not cover.

A note that silently skips half the paper reads as if it covered everything. This script
compares the parsed paper with the note, writes the uncovered sections, the card fields that
carry no quote, and the claims the author marked as inference into ``notes.json`` under
``uncertainty``, and renders the same list as ``uncertainty.md``.

Usage:
    python uncertainty.py --work WORK
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

SKIP = ("references", "acknowledg", "appendix", "supplementary")


def load(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def evaluate(parse: dict, notes: dict) -> dict:
    sections = notes.get("sections") or []
    noted = set()
    if isinstance(sections, dict):
        noted = {str(name).strip().lower() for name in sections}
    else:
        noted = {str(item.get("section") or "").strip().lower()
                 for item in sections if isinstance(item, dict)}
    missing = []
    for section in parse.get("sections") or []:
        title = (section.get("title") or "").strip()
        if not title or title == "(front matter)":
            continue
        lowered = title.lower()
        if any(word in lowered for word in SKIP):
            continue
        if lowered not in noted:
            missing.append({"section": title,
                            "reason": "no note was written for this section"})

    ungrounded = []
    for field, payload in (notes.get("card") or {}).items():
        if isinstance(payload, dict) and not payload.get("quote_id"):
            ungrounded.append({"field": field, "reason": "the claim carries no quote"})

    inferred = []
    groups = (notes.get("sections") or [])
    if isinstance(groups, dict):
        groups = [{"section": name, "notes": items} for name, items in groups.items()]
    for group in groups:
        if not isinstance(group, dict):
            continue
        for item in group.get("notes") or []:
            if isinstance(item, dict) and (item.get("kind") or "").lower() == "inferred":
                inferred.append({"section": group.get("section"),
                                 "claim": (item.get("claim") or "")[:100],
                                 "reason": "the author marked this claim as an inference"})

    return {"schema": "paper-note/uncertainty/1.0",
            "uncovered_sections": missing, "ungrounded_fields": ungrounded,
            "inferred_claims": inferred,
            "status": "declared" if (missing or ungrounded or inferred) else "complete"}


def render(report: dict) -> str:
    lines = ["## Uncertainty and open questions", "",
             "What this note does not cover, so a reader knows where to look.", ""]
    if report["uncovered_sections"]:
        lines.append("**Sections without notes**")
        lines.append("")
        for item in report["uncovered_sections"]:
            lines.append(f"- {item['section']} — {item['reason']}")
        lines.append("")
    if report["ungrounded_fields"]:
        lines.append("**Card fields without a quote**")
        lines.append("")
        for item in report["ungrounded_fields"]:
            lines.append(f"- {item['field']} — {item['reason']}")
        lines.append("")
    if report["inferred_claims"]:
        lines.append("**Claims marked as inference**")
        lines.append("")
        for item in report["inferred_claims"]:
            lines.append(f"- [{item['section']}] {item['claim']} — {item['reason']}")
        lines.append("")
    if report["status"] == "complete":
        lines.append("Every parsed section carries a note and every card field carries a quote.")
        lines.append("")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, default=Path("work"))
    ap.add_argument("--selftest", action="store_true",
                    help="inject a gap and prove the report names it")
    args = ap.parse_args(argv)

    parse = load(args.work / "parse.json", {})
    notes = load(args.work / "notes.json", {})
    report = evaluate(parse, notes)

    if args.selftest:
        import copy
        probe_parse = copy.deepcopy(parse)
        probe_parse.setdefault("sections", []).append({"title": "A Section Nobody Noted"})
        probe_notes = copy.deepcopy(notes)
        if isinstance(probe_notes.get("card"), dict):
            probe_notes["card"]["unquoted"] = {"claim": "a claim with no quote"}
        probe = evaluate(probe_parse, probe_notes)
        uncovered = any(item["section"] == "A Section Nobody Noted"
                        for item in probe["uncovered_sections"])
        unquoted = any(item["field"] == "unquoted" for item in probe["ungrounded_fields"])
        detected = int(uncovered) + int(unquoted)
        print("UNCERTAINTY_SELFTEST " + json.dumps(
            {"detected": detected, "total": 2}, ensure_ascii=False))
        return 0 if detected == 2 else 1

    notes["uncertainty"] = report
    (args.work / "notes.json").write_text(json.dumps(notes, ensure_ascii=False, indent=1),
                                          encoding="utf-8")
    (args.work / "uncertainty.json").write_text(json.dumps(report, ensure_ascii=False, indent=1),
                                                encoding="utf-8")
    (args.work / "uncertainty.md").write_text(render(report), encoding="utf-8")
    print("UNCERTAINTY " + json.dumps({
        "status": report["status"],
        "uncovered_sections": len(report["uncovered_sections"]),
        "ungrounded_fields": len(report["ungrounded_fields"]),
        "inferred_claims": len(report["inferred_claims"])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
