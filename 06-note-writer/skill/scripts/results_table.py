#!/usr/bin/env python3
"""Pull the headline results into a table, with the sentence that states each one.

A note that lists the method but not the numbers leaves the reader to re-read the paper. This
script scans the candidate sentences for result statements ("achieves 80.5%", "improves ...
to 86.7", "F1 of 93.2"), writes them as a table with the anchor of the sentence, and marks
the tasks the paper reports without a number.

Usage:
    python results_table.py --work WORK
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

TASKS = ("GLUE", "MultiNLI", "MNLI", "SQuAD v1.1", "SQuAD v2.0", "SQuAD", "SWAG", "CoLA",
         "SST-2", "QQP", "QNLI", "RTE", "MRPC", "STS-B", "WNLI")
METRICS = ("accuracy", "F1", "score", "EM", "BLEU")
VALUE = r"(?P<value>\d{1,3}(?:\.\d+)?)"
# "GLUE score to 80.5%", "MultiNLI accuracy to 86.7", "Test F1 to 93.2"
PAIR = re.compile(r"(?P<task>" + "|".join(re.escape(task) for task in TASKS) + r")"
                  r"(?:\s+(?:(?:Test|Dev|dev|test)\s+)?(?P<metric>accuracy|score|F1|EM|BLEU))?\s+"
                  r"(?:to|of|at|=|:|reaches|achieves)\s+" + VALUE +
                  r"\s?(?P<unit>%|points?)?")
DELTA = re.compile(r"\(\s*(?P<delta>\d+(?:\.\d+)?)\s?%?\s*(?:absolute|point)?"
                   r"\s*(?:improvement|increase)?\s*\)")
RESULT_WORDS = ("achiev", "improve", "increase", "raise", "reach", "obtain", "outperform",
                "gain", "exceed", "report")
# "the Dev F1 score to 91.0" names no benchmark: keep it, but flag that the task is implicit
IMPLICIT = re.compile(r"(?P<metric>accuracy|F1|score)\s+(?:to|of|at)\s+" + VALUE +
                      r"\s?(?P<unit>%|points?)?")


def load(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def extract(candidates: list[dict]) -> tuple[list[dict], list[str]]:
    rows: list[dict] = []
    tasks_without_number: list[str] = []
    seen: set[tuple] = set()
    for cand in candidates:
        text = (cand.get("text") or "").strip()
        lowered = text.lower()
        if not any(word in lowered for word in RESULT_WORDS):
            continue
        pairs = list(PAIR.finditer(text))
        for match in pairs:
            task = match.group("task").strip()
            metric = (match.group("metric") or "").strip()
            value = match.group("value")
            unit = (match.group("unit") or "").strip()
            key = (task.lower(), metric.lower(), value)
            if key in seen:
                continue
            seen.add(key)
            tail = text[match.end():match.end() + 60]
            delta = DELTA.search(tail)
            rows.append({"task": task, "metric": metric or "-", "value": value,
                         "unit": unit or "-",
                         "delta": (delta.group("delta") if delta else ""),
                         "anchor": cand.get("id"), "quote": text[:240]})
        if not pairs:
            implicit = IMPLICIT.search(text)
            if implicit and any(task.lower() in lowered for task in TASKS):
                task = next(task for task in TASKS if task.lower() in lowered)
                window = text[max(0, implicit.start() - 40):implicit.start()].lower()
                metric = implicit.group("metric")
                for candidate in ("f1", "em", "bleu", "accuracy"):
                    if candidate in window:
                        metric = candidate.upper() if candidate != "accuracy" else "accuracy"
                        break
                key = (task.lower(), metric.lower(), implicit.group("value"))
                if key not in seen:
                    seen.add(key)
                    rows.append({"task": task, "metric": metric,
                                 "value": implicit.group("value"),
                                 "unit": ("-" if metric.upper() in ("F1", "EM", "BLEU")
                                      else ((implicit.group("unit") or "-").strip() or "-")),
                                 "delta": "", "anchor": cand.get("id"),
                                 "quote": text[:240]})
        if not PAIR.search(text) and not IMPLICIT.search(text):
            for task in TASKS:
                if task.lower() in lowered and task not in tasks_without_number:
                    tasks_without_number.append(task)
    covered = {row["task"].lower() for row in rows}
    missing = [task for task in tasks_without_number if task.lower() not in covered]
    return rows, missing


def render(rows: list[dict], missing: list[str]) -> str:
    lines = ["# Results at a glance", "",
             "Every row is a number the paper states, with the anchor of the sentence that "
             "states it. `delta` is the improvement the same sentence reports, when it says "
             "one.", "",
             "| task | metric | value | unit | delta | anchor |",
             "|---|---|---|---|---|---|"]
    for row in rows:
        lines.append(f"| {row['task']} | {row['metric']} | {row['value']} | {row['unit']} | "
                     f"{row['delta'] or '-'} | {row['anchor']} |")
    lines.append("")
    if missing:
        lines.append("## Tasks discussed without a stated value")
        lines.append("")
        for task in missing:
            lines.append(f"- {task}: the text discusses it but states no value in a sentence; "
                         f"read the tables before quoting a number.")
        lines.append("")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, default=Path("work"))
    args = ap.parse_args(argv)

    candidates = load(args.work / "candidates.json", {})
    if isinstance(candidates, dict):
        candidates = candidates.get("candidates") or []
    rows, missing = extract(candidates)
    report = {"schema": "paper-note/results/1.0", "rows": rows,
              "tasks_without_number": missing, "count": len(rows)}
    (args.work / "results.json").write_text(json.dumps(report, ensure_ascii=False, indent=1),
                                            encoding="utf-8")
    (args.work / "results.md").write_text(render(rows, missing), encoding="utf-8")
    print("RESULTS " + json.dumps({"rows": len(rows), "without_number": len(missing)},
                                  ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
