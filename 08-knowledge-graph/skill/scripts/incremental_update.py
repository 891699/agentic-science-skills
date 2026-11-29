#!/usr/bin/env python3
"""Add one paper to an existing batch graph without rebuilding the batch.

The update is additive and idempotent: nodes are aligned on (type, normalised label), a
node that already exists gains one evidence entry for the new paper, an edge asserted by
both papers is marked corroborated, and a new conflicting relation is recorded rather than
resolved. Applying the same paper twice must report zero changes; that is checked, not
assumed.

Usage:
    python incremental_update.py --batch GRAPH_BATCH.json --graph PAPER_ID=graph.json \
        --out WORK [--expect-no-change]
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


def apply_update(batch: dict, paper_id: str, graph: dict) -> tuple[dict, dict]:
    nodes = {node["id"]: dict(node) for node in batch.get("nodes") or []}
    by_key = {(node.get("type"), norm(node.get("label"))): node["id"] for node in nodes.values()}
    edges = {(edge["source"], edge["target"], edge["type"]): dict(edge)
             for edge in batch.get("edges") or []}
    conflicts = [dict(item) for item in batch.get("conflicts") or []]
    added_nodes, merged_nodes, added_edges, corroborated = [], [], [], []

    new_id_for: dict[str, str] = {}
    for node in graph.get("nodes") or []:
        key = (node.get("type"), norm(node.get("label")))
        evidence = (node.get("evidence") or [{}])[0]
        entry = {"paper": paper_id, "anchor": evidence.get("anchor"),
                 "quote": evidence.get("quote"), "node_id": node.get("id")}
        if key in by_key:
            target = nodes[by_key[key]]
            if paper_id not in (target.get("papers") or []):
                target.setdefault("papers", []).append(paper_id)
                target.setdefault("evidence", []).append(entry)
                merged_nodes.append(target["id"])
            new_id_for[node["id"]] = target["id"]
        else:
            identifier = f"kg:{paper_id}:{node.get('key')}"
            nodes[identifier] = {"id": identifier, "type": node.get("type"),
                                 "label": node.get("label"),
                                 "aliases": list(node.get("aliases") or []),
                                 "papers": [paper_id], "evidence": [entry]}
            by_key[key] = identifier
            new_id_for[node["id"]] = identifier
            added_nodes.append(identifier)

    for edge in graph.get("edges") or []:
        source = new_id_for.get(edge.get("source"))
        target = new_id_for.get(edge.get("target"))
        if not source or not target:
            continue
        key = (source, target, edge.get("type"))
        evidence = (edge.get("evidence") or [{}])[0]
        anchor = {"paper": paper_id, "anchor": evidence.get("anchor"),
                  "quote": evidence.get("quote")}
        if key in edges:
            current = edges[key]
            if paper_id not in (current.get("papers") or []):
                current.setdefault("papers", []).append(paper_id)
                current.setdefault("evidence", []).append(anchor)
                corroborated.append(current["id"])
        else:
            identifier = f"kg:edge:{len(edges) + 1:03d}"
            edges[key] = {"id": identifier, "source": source, "target": target,
                          "type": edge.get("type"), "papers": [paper_id],
                          "evidence": [anchor]}
            added_edges.append(identifier)

    # a pair that now carries two relations is a recorded conflict, not a silent winner
    pair_types: dict[tuple[str, str], set[str]] = {}
    pair_evidence: dict[tuple[str, str], list[dict]] = {}
    for edge in edges.values():
        pair = (edge["source"], edge["target"])
        pair_types.setdefault(pair, set()).add(edge["type"])
        pair_evidence.setdefault(pair, []).extend(edge.get("evidence") or [])
    known = {(item.get("source"), item.get("target")) for item in conflicts}
    for pair, types in pair_types.items():
        if len(types) > 1 and pair not in known:
            conflicts.append({"source": pair[0], "target": pair[1], "types": sorted(types),
                              "evidence": pair_evidence[pair],
                              "note": "the same pair carries different relations; both are kept"})

    papers = list(dict.fromkeys((batch.get("papers") or []) + [paper_id]))
    per_paper = list((batch.get("stats") or {}).get("per_paper") or [])
    if not any(item.get("paper") == paper_id for item in per_paper):
        paper_node = next((node for node in graph.get("nodes") or []
                           if node.get("type") == "Paper"), None)
        per_paper.append({"paper": paper_id,
                          "nodes": len(graph.get("nodes") or []),
                          "edges": len(graph.get("edges") or []),
                          "paper_node": new_id_for.get((paper_node or {}).get("id"))})
    node_list = sorted(nodes.values(), key=lambda node: node["id"])
    edge_list = sorted(edges.values(), key=lambda edge: edge["id"])
    cross = [{"node": node["id"], "label": node.get("label"), "papers": node.get("papers"),
              "evidence": node.get("evidence")}
             for node in node_list if len(node.get("papers") or []) > 1]
    digest = hashlib.sha256(
        json.dumps([papers, [node["id"] for node in node_list],
                    sorted(f"{edge['source']}|{edge['target']}|{edge['type']}"
                           for edge in edge_list)]).encode()).hexdigest()[:16]
    updated = {
        "schema": "paper-kg/batch/1.0",
        "batch_id": f"batch:{digest}",
        "papers": papers,
        "nodes": node_list,
        "edges": edge_list,
        "cross_paper": cross,
        "conflicts": conflicts,
        "stats": {"papers": len(papers), "nodes": len(node_list), "edges": len(edge_list),
                  "shared_nodes": len(cross), "conflicts": len(conflicts),
                  "per_paper": per_paper},
    }
    report = {
        "applied_paper": paper_id,
        "previous_batch": batch.get("batch_id"),
        "batch_id": updated["batch_id"],
        "added_nodes": len(added_nodes),
        "merged_nodes": len(merged_nodes),
        "added_edges": len(added_edges),
        "corroborated_edges": len(corroborated),
        "conflicts": len(conflicts),
        "changed": bool(added_nodes or merged_nodes or added_edges or corroborated),
        "papers": papers,
    }
    return updated, report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", type=Path, required=True)
    ap.add_argument("--graph", required=True, help="PAPER_ID=path/to/graph.json")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--expect-no-change", action="store_true",
                    help="fail unless the update changes nothing (idempotency check)")
    args = ap.parse_args(argv)

    paper_id, _, path = args.graph.partition("=")
    batch = load(args.batch)
    graph = load(Path(path))
    updated, report = apply_update(batch, paper_id, graph)

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "graph_batch.json").write_text(
        json.dumps(updated, ensure_ascii=False, indent=1), encoding="utf-8")
    (args.out / "update_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

    if args.expect_no_change and report["changed"]:
        print("UPDATE_NOT_IDEMPOTENT " + json.dumps(report, ensure_ascii=False))
        return 1
    print("UPDATE_OK " + json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
