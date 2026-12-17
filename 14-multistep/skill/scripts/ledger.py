#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A ledger for every number that reaches the report.

The report is not written from memory of the analysis: each number is added to the ledger
with the field it came from, and the text is placed by asking the ledger for its formatted
string. Afterwards the report is scanned again and any number that is not in the ledger is
listed, so a hand-typed number or an outdated table cannot slip into the text.
"""

from __future__ import annotations

import csv
import re

NUMBER_RE = re.compile(r"[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")
HEADING_RE = re.compile(r"^\s*#")
HEX_RE = re.compile(r"\b[0-9a-fA-F]{8,}\b")
VERSION_RE = re.compile(r"\b\d+\.\d+(?:\.\d+)+\b")
IDENT_RE = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*[0-9][A-Za-z0-9_]*\b")


def normalise(text: str) -> str:
    text = str(text).strip().rstrip("%")
    text = text.replace("−", "-").replace(",", "")
    try:
        value = float(text)
    except ValueError:
        return text
    if value == int(value) and abs(value) < 1e15:
        return str(int(value))
    return f"{value:.6g}"


class Ledger:
    def __init__(self):
        self.rows: list[dict] = []

    def add(self, key: str, value, source: str, fmt: str = "{:.4g}",
            stage: str = "", note: str = "") -> str:
        if isinstance(value, bool) or value is None:
            text = str(value)
        elif isinstance(value, (int, float)):
            try:
                text = fmt.format(value)
            except Exception:  # noqa: BLE001
                text = str(value)
        else:
            text = str(value)
        self.rows.append({"key": key, "value": value, "text": text, "source": source,
                          "stage": stage, "note": note})
        return text

    def text(self, key: str) -> str:
        for row in self.rows:
            if row["key"] == key:
                return row["text"]
        return "n/a"

    def add_from_text(self, text: str, source: str, stage: str = "", note: str = "") -> int:
        """Register every number that appears in generated text (captions, sentences)."""
        added = 0
        for token in NUMBER_RE.findall(text or ""):
            key = f"{source}:{normalise(token)}"
            if any(row["key"] == key for row in self.rows):
                continue
            try:
                value = float(token.replace(",", ""))
            except ValueError:
                value = token
            self.rows.append({"key": key, "value": value, "text": token,
                              "source": source, "stage": stage, "note": note})
            added += 1
        return added

    def values(self) -> set[str]:
        return {normalise(row["text"]) for row in self.rows}

    def to_json(self) -> list[dict]:
        return [{"key": row["key"], "value": row["value"], "text": row["text"],
                 "source": row["source"], "stage": row["stage"], "note": row["note"]}
                for row in self.rows]

    def to_csv(self, path) -> None:
        with open(path, "w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["key", "value", "text", "source", "stage", "note"])
            for row in self.rows:
                writer.writerow([row["key"], row["value"], row["text"], row["source"],
                                 row["stage"], row["note"]])


DEFAULT_ALLOWED = {"95", "300", "20250101", "256"}


def verify(report_text: str, ledger: Ledger, allow: set[str] | None = None) -> dict:
    """Every number in the report must come from the ledger (or a known constant)."""
    allowed = set(DEFAULT_ALLOWED)
    if allow:
        allowed |= {normalise(item) for item in allow}
    allowed |= ledger.values()
    body = "\n".join(line for line in report_text.splitlines() if not HEADING_RE.match(line))
    # hashes and long hex runs are identifiers, not numbers to trace
    body = HEX_RE.sub(" ", body)
    body = VERSION_RE.sub(" ", body)
    body = IDENT_RE.sub(" ", body)
    found = NUMBER_RE.findall(body)
    unsourced = []
    for token in found:
        norm = normalise(token)
        if norm in allowed:
            continue
        unsourced.append(token)
    counted = {
        "numbers_in_report": len(found),
        "ledger_entries": len(ledger.rows),
        "unsourced": unsourced[:40],
        "unsourced_count": len(unsourced),
    }
    return {"status": "pass" if not unsourced else "fail",
            "checked": counted,
            "note": "numbers matching the ledger (or the allow-list of fixed constants) are "
                    "considered traced"}
