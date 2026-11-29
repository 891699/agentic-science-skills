#!/usr/bin/env python3
"""Merge several per-paper graphs into one batch graph with cross-paper alignment.

Alignment is on (type, normalised label): two mentions of the same concept from different
papers become one node that keeps the evidence of every paper it came from. Edges keep
their paper of origin; an edge asserted by two papers is recorded once and marked as
corroborated, and two papers that assert different relations for the same ordered pair are
recorded as a conflict with both anchors, never silently resolved.

Usage:
    python merge_graphs.py --out WORK --graph PAPER_ID=graph.json [--graph ...]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path


def norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def merge(entries: list[tuple[str, dict]]) -> dict:
    nodes: dict[tuple[str, str], dict] = {}
    edges: dict[tuple[str, str, str], dict] = {}
    cross_paper: list[dict] = []
    conflicts: list[dict] = []
    pair_types: dict[tuple[str, str], list[dict]] = {}
    per_paper = []

    for paper_id, graph in entries:
        paper_node_id = None
        for node in graph.get("nodes") or []:
            key = (node.get("type") or "", norm(node.get("label")))
            evidence = [{"paper": paper_id, **(node.get("evidence") or [{}])[0]}
                        for _ in [0]]
            if key not in nodes:
                nodes[key] = {
                    "id": f"kg:{paper_id}:{node.get('key')}",
                    "type": node.get("type"),
                    "label": node.get("label"),
                    "aliases": list(node.get("aliases") or []),
                    "papers": [paper_id],
                    "evidence": [{"paper": paper_id, "anchor": (node.get("evidence") or [{}])[0].get("anchor"),
                                  "quote": (node.get("evidence") or [{}])[0].get("quote"),
                                  "node_id": node.get("id")}],
                }
            else:
                merged = nodes[key]
                if paper_id not in merged["papers"]:
                    merged["papers"].append(paper_id)
                    merged["evidence"].append({
                        "paper": paper_id,
                        "anchor": (node.get("evidence") or [{}])[0].get("anchor"),
                        "quote": (node.get("evidence") or [{}])[0].get("quote"),
                        "node_id": node.get("id"),
                    })
                for alias in node.get("aliases") or []:
                    if alias not in merged["aliases"]:
                        merged["aliases"].append(alias)
            if node.get("type") == "Paper":
                paper_node_id = nodes[key]["id"]
        per_paper.append({"paper": paper_id,
                          "nodes": len(graph.get("nodes") or []),
                          "edges": len(graph.get("edges") or []),
                          "paper_node": paper_node_id})

        key_of = {}
        for node in graph.get("nodes") or []:
            key_of[node["id"]] = nodes[(node.get("type") or "", norm(node.get("label")))]["id"]

        for edge in graph.get("edges") or []:
            source = key_of.get(edge.get("source"))
            target = key_of.get(edge.get("target"))
            if not source or not target:
                continue
            edge_key = (source, target, edge.get("type"))
            anchor = {"paper": paper_id,
                      "anchor": (edge.get("evidence") or [{}])[0].get("anchor"),
                      "quote": (edge.get("evidence") or [{}])[0].get("quote")}
            if edge_key not in edges:
                edges[edge_key] = {
                    "id": f"kg:edge:{len(edges) + 1:03d}",
                    "source": source, "target": target, "type": edge.get("type"),
                    "papers": [paper_id], "evidence": [anchor],
                }
            else:
                if paper_id not in edges[edge_key]["papers"]:
                    edges[edge_key]["papers"].append(paper_id)
                    edges[edge_key]["evidence"].append(anchor)
            pair_types.setdefault((source, target), []).append(
                {"type": edge.get("type"), "paper": paper_id, **anchor})

    for (source, target), items in pair_types.items():
        types = {item["type"] for item in items}
        if len(types) > 1:
            conflicts.append({"source": source, "target": target,
                              "types": sorted(types), "evidence": items,
                              "note": "the same pair carries different relations; both are kept"})

    for key, node in nodes.items():
        if len(node["papers"]) > 1:
            cross_paper.append({"node": node["id"], "label": node["label"],
                                "papers": node["papers"],
                                "evidence": node["evidence"]})

    digest = hashlib.sha256(
        json.dumps([sorted(nodes), sorted(edges)], ensure_ascii=False).encode()).hexdigest()[:16]
    return {
        "schema": "paper-kg/batch/1.0",
        "batch_id": f"batch:{digest}",
        "papers": [paper_id for paper_id, _ in entries],
        "nodes": list(nodes.values()),
        "edges": list(edges.values()),
        "cross_paper": cross_paper,
        "conflicts": conflicts,
        "stats": {
            "papers": len(entries),
            "nodes": len(nodes),
            "edges": len(edges),
            "shared_nodes": len(cross_paper),
            "conflicts": len(conflicts),
            "per_paper": per_paper,
        },
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--graph", action="append", default=[],
                    help="PAPER_ID=path/to/graph.json, repeatable")
    args = ap.parse_args(argv)

    entries = []
    for spec in args.graph:
        paper_id, _, path = spec.partition("=")
        entries.append((paper_id, load(Path(path))))
    if len(entries) < 2:
        print("MERGE_BLOCKED " + json.dumps({"reason": "at least two graphs are needed"}))
        return 2

    batch = merge(entries)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "graph_batch.json").write_text(
        json.dumps(batch, ensure_ascii=False, indent=1), encoding="utf-8")
    (args.out / "batch_report.json").write_text(
        json.dumps({"batch_id": batch["batch_id"], "stats": batch["stats"],
                    "cross_paper": [item["label"] for item in batch["cross_paper"]],
                    "conflicts": batch["conflicts"]}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    print("MERGE_OK " + json.dumps(batch["stats"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
