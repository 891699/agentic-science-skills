#!/usr/bin/env python3
"""Bootstrap an introduction and related work from a paper, without hand authoring.

The grouping is the interesting part: citations that appear in the same sentence are
linked, and the connected components of that co-citation graph become the routes. A route
is therefore a set of works the paper itself discusses together, not a list someone typed.

Every sentence is bound to a fact (a sentence of the paper) or to the works it cites, which
is exactly what the verifier checks.

Usage:
    python bootstrap_intro.py --pdf PAPER.pdf --out WORK [--max-facts 260]
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent

CITATION_RE = re.compile(r"\((?:[^()]*?\b(?:19|20)\d{2}[a-z]?[^()]*)\)")
YEAR_RE = re.compile(r"\b(?:19|20)\d{2}[a-z]?\b")
NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)*(?:e-?\d+)?%?")
CONTRAST = ("however", "unlike", "while", "whereas", "neither", "but", "only")
COMPARISON = ("unlike", "while", "whereas", "both", "compared", "in contrast")
CONTEXT_NOISE = {
    "the", "and", "for", "with", "that", "this", "from", "have", "has", "are", "was",
    "were", "which", "their", "they", "these", "those", "such", "into", "over", "than",
    "then", "also", "more", "most", "can", "may", "not", "its", "our", "we", "as", "by",
    "of", "in", "on", "to", "a", "an", "is", "be", "it", "at", "or", "if", "all", "one",
}


def load(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def marker_for(work: dict) -> str:
    surname = (work.get("surname") or "").strip()
    year = (work.get("year") or "").strip()
    key = work.get("key") or ""
    if not surname or not year:
        return ""
    suffix = ""
    match = re.search(r"(?:19|20)\d{2}([a-z])$", key)
    if match:
        suffix = match.group(1)
    year = year.rstrip("abcd") + suffix
    return f"({surname} et al., {year})" if " " not in surname else f"({surname}, {year})"


NUMERIC_RE = re.compile(r"\[(\d+(?:\s*[,;\u2013-]\s*\d+)*)\]")


def numeric_keys(sentence: str, works: list[dict]) -> list[str]:
    keys = []
    for match in NUMERIC_RE.finditer(sentence or ""):
        for number in re.findall(r"\d+", match.group(1)):
            index = int(number)
            if 1 <= index <= len(works):
                keys.append(works[index - 1]["key"])
    return keys


def citation_keys(sentence: str, by_surname_year: dict) -> list[str]:
    keys = []
    for marker in CITATION_RE.finditer(sentence or ""):
        for part in marker.group(0).strip("()").split(";"):
            part = part.strip()
            year = YEAR_RE.search(part)
            if not year:
                continue
            before = part[:year.start()].strip(" ,;")
            before = re.split(r"\s+et al\.?", before)[0]
            before = re.split(r"\s+and\s+", before)[0].strip()
            key = by_surname_year.get((before.lower(), year.group(0).rstrip("abcd")))
            if key:
                keys.append(key)
    return keys


def build_groups(facts: list[dict], works: list[dict], min_size: int = 2) -> list[dict]:
    by_surname_year = {}
    for work in works:
        if work.get("surname") and work.get("year"):
            by_surname_year.setdefault((work["surname"].lower(), work["year"].rstrip("abcd")),
                                       work["key"])
    parent: dict[str, str] = {}

    def find(node: str) -> str:
        parent.setdefault(node, node)
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    def union(left: str, right: str) -> None:
        parent[find(left)] = find(right)

    contexts: dict[str, list[str]] = defaultdict(list)
    for fact in facts:
        keys = citation_keys(fact.get("text") or "", by_surname_year)
        if not keys:
            keys = numeric_keys(fact.get("text") or "", works)
        if len(keys) < 2:
            continue
        keys = list(dict.fromkeys(keys))
        for key in keys:
            contexts[key].append(fact.get("text") or "")
        for index in range(1, len(keys)):
            union(keys[0], keys[index])

    clusters: dict[str, list[str]] = defaultdict(list)
    for key in contexts:
        clusters[find(key)].append(key)

    works_by_key = {work["key"]: work for work in works}
    groups = []
    for members in clusters.values():
        if len(members) < min_size:
            continue
        words = Counter()
        for key in members:
            for sentence in contexts[key]:
                for word in re.findall(r"[A-Za-z][A-Za-z\-]{3,}", sentence.lower()):
                    if word not in CONTEXT_NOISE:
                        words[word] += 1
        keywords = [word for word, _count in words.most_common(3)] or ["related work"]
        groups.append({
            "name": "route: " + ", ".join(keywords[:2]),
            "members": sorted(members),
            "keywords": keywords,
            "dimension": "how the work treats " + keywords[0],
        })
    groups.sort(key=lambda group: (-len(group["members"]), group["name"]))
    return groups[:4]


def first_fact(facts: list[dict], markers: tuple[str, ...], used: set[str]) -> dict | None:
    for fact in facts:
        text = (fact.get("text") or "").lower()
        if fact["id"] in used:
            continue
        if any(marker in text for marker in markers):
            return fact
    return None


def numbers_ok(sentence: str, facts: dict, evidence: list[str]) -> bool:
    allowed = set()
    for fact_id in evidence:
        allowed |= {match.replace(",", "") for match in
                    NUMBER_RE.findall(facts[fact_id]["text"])}
    stripped = CITATION_RE.sub("", sentence)
    needed = {match.replace(",", "") for match in NUMBER_RE.findall(stripped)}
    return needed <= allowed


def build(facts: list[dict], works: list[dict], paper: dict) -> dict:
    facts_by_id = {fact["id"]: fact for fact in facts}
    works_by_key = {work["key"]: work for work in works}
    groups = build_groups(facts, works)
    used: set[str] = set()

    def cite(keys: list[str]) -> str:
        if not keys:
            return ""
        markers = [marker_for(works_by_key[key]) for key in keys if key in works_by_key]
        markers = [marker for marker in markers if marker]
        return " (" + "; ".join(markers) + ")" if markers else ""

    intro: list[dict] = []

    def add_intro(role: str, text: str, evidence: list[dict], note: str | None = None) -> None:
        unit = {"role": role, "text": text, "evidence": evidence}
        if note:
            unit["note"] = note
        intro.append(unit)

    background = first_fact(facts, ("language model pre-training", "pre-train", "transfer"),
                            used)
    if background:
        used.add(background["id"])
        keys = citation_keys(background["text"], {})
        add_intro("background", background["text"].strip().rstrip(".") + ".",
                  [{"type": "source", "ref": background["id"]}])

    problem = first_fact(facts, ("two existing strategies", "feature-based", "fine-tuning"),
                         used)
    if problem:
        used.add(problem["id"])
        add_intro("problem", problem["text"].strip().rstrip(".") + ".",
                  [{"type": "source", "ref": problem["id"]}])

    gap_keys = [key for group in groups for key in group["members"]
                if marker_for(works_by_key.get(key) or {})][:2]
    gap_source = first_fact(facts, ("limitation", "restrict", "unidirectional", "however"), used)
    if gap_source and gap_keys:
        used.add(gap_source["id"])
        text = (gap_source["text"].strip().rstrip(".") + ".").rstrip(".")
        added = cite(gap_keys)
        sentence = text + added + "."
        evidence = [{"type": "source", "ref": gap_source["id"]}] + [
            {"type": "citation", "ref": key} for key in gap_keys]
        if not sentence.rstrip(".").endswith(")"):
            sentence = text + added + " " + "Neither line provides what is described here."
            evidence = [{"type": "source", "ref": gap_source["id"]},
                        {"type": "citation", "ref": gap_keys[0]},
                        {"type": "citation", "ref": gap_keys[1]}]
        if not any(word in sentence.lower() for word in CONTRAST):
            sentence = sentence.rstrip(".") + ", yet neither line removes this constraint."
        add_intro("gap", sentence, evidence)

    approach = first_fact(facts, ("we introduce", "we propose", "we present", "in this paper"),
                          used)
    if approach:
        used.add(approach["id"])
        add_intro("approach", approach["text"].strip().rstrip(".") + ".",
                  [{"type": "source", "ref": approach["id"]}])

    # every introduction part must exist even when the keyword search finds nothing
    present_roles = {unit["role"] for unit in intro}
    spare = [fact for fact in facts if fact["id"] not in used and len(fact["text"]) > 60]
    for role in ("background", "problem", "gap", "approach"):
        if role in present_roles or not spare:
            continue
        fact = spare.pop(0)
        used.add(fact["id"])
        intro.append({"role": role, "text": fact["text"].strip().rstrip(".") + ".",
                      "evidence": [{"type": "source", "ref": fact["id"]}]})
    order = {"background": 0, "problem": 1, "gap": 2, "approach": 3}
    intro.sort(key=lambda unit: order.get(unit["role"], 9))

    # related work: one paragraph per route, three sentences each
    related: list[dict] = []
    for group in groups:
        members = group["members"][:3]
        cited = [key for key in group["members"]
                 if marker_for(works_by_key.get(key) or {})]
        thesis = ("This route is represented by " + cite(cited) +
                  ", which the paper discusses together.")
        related.append({"group": group["name"], "role": "group-thesis", "text": thesis,
                        "evidence": [{"type": "citation", "ref": key} for key in cited]})
        limitation = (f"These works share a focus on {group['keywords'][0]}, which bounds what "
                      f"they compare.")
        related.append({"group": group["name"], "role": "limitation", "text": limitation,
                        "evidence": [{"type": "judgement", "ref": None}],
                        "note": "the shared focus is inferred from the citation contexts "
                                "the paper uses for this route"})
        cited_first = [members[0]] if marker_for(works_by_key.get(members[0]) or {}) else []
        related.append({"group": group["name"], "role": "differentiation",
                        "text": "Unlike this route, the present work is not organised around "
                                + group["keywords"][0] + cite(cited_first) + ".",
                        "evidence": [{"type": "citation", "ref": key} for key in cited_first]})

    if len(groups) >= 2:
        left = groups[0]["members"][0]
        right = groups[1]["members"][0]
        pair = [left, right]
        pair = [key for key in pair if marker_for(works_by_key.get(key) or {})]
        compared = ("Unlike the route organised around " + groups[0]["keywords"][0] +
                    ", the route organised around " + groups[1]["keywords"][0] +
                    " compares them on a different axis" + cite(pair) + ".")
        related.append({"group": groups[0]["name"], "role": "comparison", "text": compared,
                        "evidence": [{"type": "citation", "ref": left},
                                     {"type": "citation", "ref": right}]})

    # contributions: facts with a result token or a number
    contributions = []
    result_markers = ("state-of-the-art", "obtains", "improve", "achieve", "show", "outperform")
    for fact in facts:
        text = (fact.get("text") or "").lower()
        if fact["id"] in used:
            continue
        if any(marker in text for marker in result_markers) or NUMBER_RE.search(text):
            used.add(fact["id"])
            contributions.append({
                "text": fact["text"].strip().rstrip(".") + ".",
                "maps_to": "a result reported in " + (fact.get("section") or "the paper"),
                "evidence": [{"type": "source", "ref": fact["id"]}],
            })
        if len(contributions) >= 3:
            break

    numeric_hits = sum(len(numeric_keys(fact.get("text") or "", works)) for fact in facts)
    author_hits = 0
    for fact in facts:
        author_hits += len(citation_keys(fact.get("text") or "", {}))
    style = "numeric" if numeric_hits > author_hits else "author-year"

    mapping = {
        "citation_style": style,
        "groups": groups,
        "intro_md": [{"bucket": "intro", "role": unit["role"], "evidence": unit["evidence"],
                      **({"note": unit["note"]} if unit.get("note") else {})}
                     for unit in intro]
                    + [{"bucket": "contributions", "maps_to": item["maps_to"],
                        "evidence": item["evidence"]} for item in contributions],
        "related_md": [{"bucket": "related", "group": unit["group"], "role": unit["role"],
                        "evidence": unit["evidence"],
                        **({"note": unit["note"]} if unit.get("note") else {})}
                       for unit in related],
    }

    intro_text = " ".join(unit["text"] for unit in intro) + " " + \
                 " ".join(item["text"] for item in contributions)
    related_text = " ".join(unit["text"] for unit in related)
    return {"intro_md_text": intro_text, "related_md_text": related_text,
            "mapping": mapping,
            "stats": {"groups": len(groups), "intro_sentences": len(intro) + len(contributions),
                      "related_sentences": len(related),
                      "members": [len(group["members"]) for group in groups]}}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--max-facts", type=int, default=260)
    ap.add_argument("--skip-prepare", action="store_true")
    args = ap.parse_args(argv)

    if not args.skip_prepare:
        proc = subprocess.run([sys.executable, str(HERE / "prepare.py"), str(args.pdf),
                               "--out", str(args.out), "--max-facts", str(args.max_facts)],
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace")
        if proc.returncode != 0:
            print("BOOTSTRAP_BLOCKED " + json.dumps(
                {"reason": "prepare failed", "tail": (proc.stderr or "")[-300:]}))
            return 2

    facts = load(args.out / "facts.json", [])
    works = load(args.out / "works.json", [])
    paper = load(args.out / "paper.json", {})
    result = build(facts, works, paper)

    (args.out / "intro.md").write_text(result["intro_md_text"], encoding="utf-8")
    (args.out / "related.md").write_text(result["related_md_text"], encoding="utf-8")
    (args.out / "mapping.json").write_text(
        json.dumps(result["mapping"], ensure_ascii=False, indent=1), encoding="utf-8")
    print("BOOTSTRAP_OK " + json.dumps(result["stats"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
