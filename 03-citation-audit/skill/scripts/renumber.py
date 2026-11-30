#!/usr/bin/env python3
"""Renumber numeric citations after merging and report every shift.

A numeric bibliography is a chain: if two entries merge, every later number moves, and every
in-text marker that pointed at the old number must move with it. This script builds that map
explicitly, flags a printed number that resolves to two different entries, and proves the
chain moves correctly with ``--selftest``.

Usage:
    python renumber.py --work WORK [--selftest]
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

NUMBER = re.compile(r"\d+")


def load(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def printed_numbers(marker: str) -> list[int]:
    """[13], [2,3], [5-7] all expand to the numbers the reader sees."""
    numbers: list[int] = []
    for chunk in re.split(r"[;,]", (marker or "").strip("[]() ")):
        chunk = chunk.strip()
        span = re.match(r"^(\d+)\s*[-–]\s*(\d+)$", chunk)
        if span:
            low, high = int(span.group(1)), int(span.group(2))
            if 0 < high - low < 60:
                numbers.extend(range(low, high + 1))
                continue
        found = NUMBER.findall(chunk)
        if found:
            numbers.append(int(found[0]))
    return numbers


def printed_of(ref: dict) -> int | None:
    """The number the reader sees: the one printed in front of the entry."""
    match = re.match(r"\s*\[\s*(\d+)\s*\]", ref.get("text") or "")
    return int(match.group(1)) if match else None


def build(refs: list[dict], citations: list[dict]) -> dict:
    order = [ref.get("id") or ref.get("key") for ref in refs]
    printed = [printed_of(ref) for ref in refs]

    seen: dict[int, str] = {}
    duplicates: list[dict] = []
    for ref_id, number in zip(order, printed):
        if number is None:
            continue
        if number in seen:
            duplicates.append({"printed": number, "entry": ref_id, "other": seen[number]})
        else:
            seen[number] = ref_id

    rows = []
    for index, (ref_id, ref) in enumerate(zip(order, refs), start=1):
        number = printed_of(ref)
        rows.append({"entry": ref_id, "new_number": index, "printed_number": number,
                     "shift": (index - number) if number else None,
                     "authors": (ref.get("authors") or "")[:60],
                     "year": ref.get("year"), "title": (ref.get("title") or "")[:70]})

    # an in-text number must point at the entry that carries that number
    mismatches: list[dict] = []
    by_ref = {ref_id: printed_of(ref) for ref_id, ref in zip(order, refs)}
    for row in citations:
        if (row.get("kind") or "") != "numeric":
            continue
        token = row.get("token") or {}
        number = token.get("number")
        ref_id = row.get("ref_id") or token.get("key")
        if number is None or ref_id not in by_ref:
            continue
        if by_ref[ref_id] is not None and by_ref[ref_id] != number:
            mismatches.append({"printed": number, "entry": ref_id,
                               "entry_number": by_ref[ref_id],
                               "anchor": row.get("anchor")})
        if not token.get("number") and row.get("inner", "").isdigit():
            number = int(row["inner"])
            if by_ref[ref_id] is not None and by_ref[ref_id] != number:
                mismatches.append({"printed": number, "entry": ref_id,
                                   "entry_number": by_ref[ref_id],
                                   "anchor": row.get("anchor")})

    shifted = [row for row in rows if row["shift"]]
    status = ("duplicate_number" if duplicates else
              "mismatch" if mismatches else
              "renumbered" if shifted else "stable")
    return {"schema": "citation-renumber/1.0", "entries": len(rows),
            "numbered_entries": sum(1 for row in rows if row["printed_number"] is not None),
            "shifted": len(shifted), "duplicates": duplicates,
            "mismatches": mismatches[:20], "mismatch_count": len(mismatches),
            "rows": rows, "status": status}


def render(report: dict) -> str:
    lines = ["# Citation renumbering", "",
             f"- entries: {report['entries']} (numbered in print: {report['numbered_entries']})",
             f"- entries whose number moves: {report['shifted']}",
             f"- duplicate printed numbers: {len(report['duplicates'])}",
             f"- in-text markers pointing at the wrong entry: {report['mismatch_count']}",
             f"- status: **{report['status']}**", ""]
    if report["duplicates"]:
        lines += ["## Two entries share a printed number", "",
                  "| printed | entry | also carried by |", "|---|---|---|"]
        for item in report["duplicates"]:
            lines.append(f"| {item['printed']} | {item['entry']} | {item['other']} |")
        lines.append("")
    if report["mismatches"]:
        lines += ["## In-text marker vs entry number", "",
                  "| marker number | entry | entry carries | anchor |", "|---|---|---|---|"]
        for item in report["mismatches"]:
            lines.append(f"| {item['printed']} | {item['entry']} | {item['entry_number']} | "
                         f"{item.get('anchor') or ''} |")
        lines.append("")
    lines += ["| printed | new | shift | entry | year |", "|---|---|---|---|---|"]
    for row in report["rows"]:
        lines.append(f"| {row['printed_number'] if row['printed_number'] is not None else '-'} | "
                     f"{row['new_number']} | {row['shift'] if row['shift'] is not None else '-'} | "
                     f"{row['entry']} | {row['year'] or ''} |")
    lines.append("")
    lines.append("A shift of 0 means the reader's number still points at the same entry. A "
                 "non-zero shift is the chain moving after a merge, and every in-text marker "
                 "must follow it.")
    return "\n".join(lines) + "\n"


def selftest(refs: list[dict], citations: list[dict]) -> int:
    """Drop one entry and prove that every later number moves by exactly one."""
    if len(refs) < 4:
        print("RENUMBER_SELFTEST " + json.dumps({"detected": 0, "total": 2}))
        return 1
    if not any(printed_of(ref) for ref in refs):
        print("RENUMBER_SELFTEST " + json.dumps(
            {"detected": 0, "total": 0, "note": "author-year list: no printed numbers to shift"},
            ensure_ascii=False))
        return 0
    trimmed = [ref for index, ref in enumerate(refs) if index != 1]
    probe = build(trimmed, citations)
    moved = sum(1 for row in probe["rows"] if row["shift"] == -1)
    monotone = all((row["shift"] or 0) == -1 for row in probe["rows"]
                   if (row["printed_number"] or 0) > 2)
    detected = int(moved > 0) + int(monotone)
    print("RENUMBER_SELFTEST " + json.dumps(
        {"detected": detected, "total": 2, "moved": moved}, ensure_ascii=False))
    return 0 if detected == 2 else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, default=Path("work"))
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)

    refs = load(args.work / "refs_parsed.json", [])
    citations = load(args.work / "citations_resolved.json", [])
    if isinstance(citations, dict):
        citations = citations.get("resolved") or citations.get("rows") or []
    if args.selftest:
        return selftest(refs, citations)

    report = build(refs, citations)
    (args.work / "renumbering.json").write_text(json.dumps(report, ensure_ascii=False, indent=1),
                                                encoding="utf-8")
    (args.work / "renumbering.md").write_text(render(report), encoding="utf-8")
    print("RENUMBER " + json.dumps({"status": report["status"], "entries": report["entries"],
                                    "shifted": report["shifted"],
                                    "duplicates": len(report["duplicates"]),
                                    "mismatches": report["mismatch_count"]},
                                   ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
