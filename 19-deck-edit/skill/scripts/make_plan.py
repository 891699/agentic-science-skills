#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Draft a slide plan from the extracted paper (when the case has no plan / for a baseline).

Usage:
    python make_plan.py <paper.json> <out_dir> [--figures figures.json] [--max-slides 10]

Rules: one claim per slide taken from the section's own first sentence; bullets are the
following sentences (trimmed, verbatim prefixes); every slide carries a verbatim page quote
as evidence; a section's figure (when extract_figures.py cropped one on that page) is
attached with its label; notes give the transition and the backup evidence. Nothing is
invented — all text comes from the extracted paper.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

SKIP_SECTIONS = ("references", "bibliography", "acknowledg", "参考文献", "致谢", "front matter")
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9“\"'(])|(?<=[。！？])")


def sentences(text: str) -> list[str]:
    parts = []
    for chunk in SENTENCE_RE.split(text or ""):
        chunk = " ".join(chunk.split())
        if chunk:
            parts.append(chunk)
    return parts


def trim(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def figure_for_page(figures: list[dict], page: int, used: set) -> dict | None:
    for figure in figures:
        if figure.get("path") and int(figure.get("page") or 0) == page and \
                figure.get("label") not in used:
            return figure
    return None


def build(paper: dict, figures: list[dict], max_slides: int) -> dict:
    title = paper.get("title") or "Paper presentation"
    sections = []
    for section in paper.get("sections") or []:
        name = (section.get("title") or "").strip()
        text = section.get("text") or ""
        if len(text) < 120:
            continue
        if any(name.lower().startswith(prefix) or prefix in name.lower()
               for prefix in SKIP_SECTIONS):
            continue
        sections.append(section)
    slides: list[dict] = []
    abstract = next((s for s in paper.get("sections") or []
                     if (s.get("title") or "").strip().lower() in ("abstract", "摘要")), None)
    first_quote = ""
    if abstract and abstract.get("text"):
        first_quote = sentences(abstract["text"])[0][:220]
    else:
        for page in paper.get("pages") or []:
            text = (page.get("text") or "").strip()
            if len(text) > 120:
                first_quote = sentences(text)[1 if len(sentences(text)) > 1 else 0][:220]
                break
    slides.append({"id": "S1", "layout": "Title Slide", "title": title,
                   "subtitle": "Paper presentation",
                   "notes": "Introduce the paper: what problem it addresses and what the "
                            "audience should take away. The next slide states the gap.",
                   "evidence": ([{"type": "text", "page": 1, "quote": first_quote}]
                                if first_quote else [])})
    budget = max(1, max_slides - 2)
    used_figures: set = set()
    for index, section in enumerate(sections[:budget]):
        text = section["text"]
        sents = sentences(text)
        claim = trim(sents[0], 110) if sents else (section.get("title") or "Section")
        bullets = [trim(item, 110) for item in sents[1:4]]
        if not bullets:
            bullets = [trim(f"Section {section.get('title')} (p.{section.get('page')})", 110)]
        evidence = []
        if sents:
            quote = sents[0][:220]
            if quote in text:
                evidence.append({"type": "text", "page": section.get("page") or 1,
                                 "quote": quote})
        figure = figure_for_page(figures, int(section.get("page") or 0), used_figures)
        entry: dict = {"id": f"S{index + 2}", "layout": "Title and Content",
                       "title": claim, "bullets": bullets,
                       "notes": ""}
        next_title = ""
        if index + 1 < len(sections):
            next_text = sections[index + 1].get("text") or ""
            next_sents = sentences(next_text)
            next_title = trim(next_sents[0], 80) if next_sents else \
                (sections[index + 1].get("title") or "")
        entry["notes"] = (f"Section \"{section.get('title')}\" (p.{section.get('page')}). "
                          f"Emphasise: {trim(claim, 120)} "
                          + (f"Backup evidence: {figure.get('label')}." if figure else "")
                          + (f" Transition: next slide covers {next_title}." if next_title
                             else " Close the section and summarise the take-home."))
        if figure:
            entry["figure"] = {"path": figure["path"], "label": figure.get("label")}
            used_figures.add(figure.get("label"))
            evidence.append({"type": "figure", "label": figure.get("label")})
        if not evidence:
            evidence.append({"type": "text", "page": section.get("page") or 1,
                             "quote": trim(sents[0] if sents else section.get("title") or "",
                                           220)})
        entry["evidence"] = evidence
        slides.append(entry)
    if len(slides) < max_slides and sections:
        last = sections[-1]
        sents = sentences(last.get("text") or "")
        if sents:
            claim = trim(sents[-1], 110)
            slides.append({"id": f"S{len(slides) + 1}", "layout": "Title and Content",
                           "title": claim,
                           "bullets": ["Take-home: " + trim(claim, 100),
                                       "Limit to discuss: see the authors' limitations"],
                           "notes": "Close on the paper's own concluding sentence and invite "
                                    "questions about its limitations.",
                           "evidence": [{"type": "text", "page": last.get("page") or 1,
                                         "quote": sents[-1][:220]}]})
    return {"deck": {"title": title, "language": "en", "max_slides": max_slides,
                     "file_name": "deck.pptx",
                     "note": "auto-drafted from paper.json; edit claims/evidence as needed"},
            "slides": slides[:max_slides],
            "_auto": True,
            "_note": "auto-drafted skeleton: claims are the sections' own sentences; every slide "
                     "has a verbatim quote; figures come from extract_figures.py"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("paper_json", type=Path)
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("--figures", type=Path, default=None)
    parser.add_argument("--max-slides", type=int, default=10)
    args = parser.parse_args(argv)
    paper = json.loads(args.paper_json.read_text(encoding="utf-8"))
    figures = []
    figures_path = args.figures or (args.out_dir / "figures.json")
    if figures_path.exists():
        try:
            figures = json.loads(figures_path.read_text(encoding="utf-8")).get("figures") or []
        except Exception:  # noqa: BLE001
            figures = []
    plan = build(paper, figures, args.max_slides)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    target = args.out_dir / "slide_plan.auto.json"
    target.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"slides": len(plan["slides"]), "file": target.name,
                      "figures_attached": sum(1 for s in plan["slides"] if s.get("figure"))},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
