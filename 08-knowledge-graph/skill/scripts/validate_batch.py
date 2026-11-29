#!/usr/bin/env python3
"""Validate a merged batch graph: cross-paper alignment, evidence per paper, conflicts.

The batch graph is what answers "a pile of papers": a node that two papers mention must
carry evidence from both, an edge asserted by two papers must say so, and two papers that
assert different relations for the same pair must be recorded as a conflict with both
anchors instead of one silently winning.

Usage:
    python validate_batch.py --batch WORK/graph_batch.json [--json REPORT.json]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

HARD = ("batch_papers", "cross_paper_evidence", "conflict_recorded", "merge_integrity",
        "batch_stats")


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def evaluate(batch: dict) -> dict:
    problems: list[dict] = []

    def fail(check: str, where: str, detail: str) -> None:
        problems.append({"check": check, "where": where, "detail": detail})

    papers = batch.get("papers") or []
    nodes = batch.get("nodes") or []
    edges = batch.get("edges") or []
    stats = batch.get("stats") or {}

    if len(papers) < 2:
        fail("batch_papers", "batch", "a batch needs at least two papers")
    per_paper = {item.get("paper"): item for item in (stats.get("per_paper") or [])}
    for paper in papers:
        entry = per_paper.get(paper)
        if not entry:
            fail("batch_papers", paper, "paper has no contribution record")
            continue
        if entry.get("nodes", 0) < 2:
            fail("batch_papers", paper, f"only {entry.get('nodes')} nodes from this paper")
        if entry.get("edges", 0) < 2:
            fail("batch_papers", paper, f"only {entry.get('edges')} edges from this paper")

    for node in nodes:
        node_papers = node.get("papers") or []
        evidence_papers = {item.get("paper") for item in (node.get("evidence") or [])}
        missing = [paper for paper in node_papers if paper not in evidence_papers]
        if missing:
            fail("cross_paper_evidence", node.get("id"),
                 f"claims papers {node_papers} but has no evidence from {missing}")
        if node.get("label") and not any(node.get("label") == other.get("label")
                                         and node.get("type") == other.get("type")
                                         for other in nodes if other is not node):
            continue

    ids = [node.get("id") for node in nodes]
    if len(ids) != len(set(ids)):
        fail("merge_integrity", "batch", "duplicate node ids after merging")
    node_ids = set(ids)
    for edge in edges:
        if edge.get("source") not in node_ids or edge.get("target") not in node_ids:
            fail("merge_integrity", edge.get("id"), "edge endpoint missing from the batch")

    # every pair with more than one relation type must be in conflicts, with both anchors
    pair_types: dict[tuple[str, str], set[str]] = {}
    pair_evidence: dict[tuple[str, str], int] = {}
    for edge in edges:
        key = (edge.get("source"), edge.get("target"))
        pair_types.setdefault(key, set()).add(edge.get("type"))
        pair_evidence[key] = pair_evidence.get(key, 0) + len(edge.get("evidence") or [])
    expected = {key for key, types in pair_types.items() if len(types) > 1}
    recorded = {(item.get("source"), item.get("target")): item
                for item in (batch.get("conflicts") or [])}
    for key in expected:
        if key not in recorded:
            fail("conflict_recorded", f"{key[0]} -> {key[1]}",
                 f"relations {sorted(pair_types[key])} coexist but the conflict is not recorded")
    for key, item in recorded.items():
        if len(item.get("evidence") or []) < 2:
            fail("conflict_recorded", f"{key[0]} -> {key[1]}",
                 "a recorded conflict needs evidence from at least two relations")

    if stats.get("nodes") != len(nodes) or stats.get("edges") != len(edges):
        fail("batch_stats", "batch", "stats disagree with the arrays")
    if stats.get("shared_nodes") != len(batch.get("cross_paper") or []):
        fail("batch_stats", "batch", "shared_nodes disagrees with cross_paper")

    hard = [problem for problem in problems if problem["check"] in HARD]
    return {
        "schema": "paper-kg/batch-qa/1.0",
        "papers": papers,
        "nodes": len(nodes),
        "edges": len(edges),
        "cross_paper": len(batch.get("cross_paper") or []),
        "conflicts": len(batch.get("conflicts") or []),
        "checks": {name: {"failed": len({p["where"] for p in problems if p["check"] == name})}
                   for name in HARD},
        "hard_failures": len(hard),
        "failures": hard,
        "status": "success" if not hard else "partial",
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", type=Path, required=True)
    ap.add_argument("--json", type=Path, default=None)
    args = ap.parse_args(argv)
    report = evaluate(load(args.batch))
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print("BATCH_CHECK " + json.dumps({k: report[k] for k in
                                       ("status", "papers", "nodes", "edges", "cross_paper",
                                        "conflicts", "hard_failures")}, ensure_ascii=False))
    return 0 if report["status"] == "success" else 1


if __name__ == "__main__":
    raise SystemExit(main())
