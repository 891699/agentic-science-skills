#!/usr/bin/env python3
"""Turn a PDF straight into a template-filled LaTeX project, without hand authoring.

This is the zero-authoring path: parse the paper, take its title, authors, abstract and
sections, fill the supplied template, and hand the project to the compile loop. It exists
because a case gives you a paper and a template, not a content JSON.

Usage:
    python emit_from_pdf.py --pdf PAPER.pdf --template template/main.tex --out PROJECT \
        [--max-sections 8]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from pdf_evidence_parser import PdfEvidenceParser  # noqa: E402
import template_emit  # noqa: E402

SKIP_SECTIONS = ("references", "acknowledg", "appendix", "supplementary")
NUMBERED = re.compile(r"^\s*(?:\d+(?:\.\d+)*)\s+")


def clean_heading(title: str) -> str:
    return NUMBERED.sub("", (title or "").strip()).strip(" .:：—-") or "Section"


def build_content(pdf: Path, max_sections: int) -> dict:
    parse = PdfEvidenceParser(pdf).parse()
    title = None
    authors = None
    abstract_parts: list[str] = []
    sections: list[dict] = []

    for section in parse["sections"]:
        heading = (section.get("title") or "").strip()
        lowered = heading.lower()
        if not heading or heading == "(front matter)":
            continue
        if title is None and section.get("level") == 1:
            title = heading
        paragraphs = [p for p in section.get("paragraphs") or []
                      if p.get("kind") in ("paragraph", "caption")]
        if any(word in lowered for word in SKIP_SECTIONS):
            continue
        if lowered.startswith("abstract"):
            abstract_parts = [p["text"].strip() for p in paragraphs]
            continue
        texts = []
        for paragraph in paragraphs:
            text = (paragraph.get("text") or "").strip()
            if len(text) < 40:
                continue
            texts.append(text)
        if not texts:
            continue
        sections.append({"heading": clean_heading(heading), "paragraphs": texts})
        if len(sections) >= max_sections:
            break

    for section in parse["sections"]:
        for paragraph in section.get("paragraphs") or []:
            if paragraph.get("kind") == "byline" and not authors:
                authors = (paragraph.get("text") or "").strip()

    if not title:
        title = pdf.stem
    if not abstract_parts:
        abstract_parts = [f"This document was generated from {pdf.name}." ]

    bibliography = []
    for index, entry in enumerate((parse.get("references") or {}).get("entries") or [], start=1):
        text = (entry.get("text") or "").strip()
        if not text:
            continue
        year = re.search(r"\b(19|20)\d{2}\b", text)
        authors = text[:year.start()].strip(" .,;") if year else text[:80]
        title_guess = text[year.end():].strip(" .,;") if year else text
        title_guess = re.split(r"\.\s+", title_guess, maxsplit=1)[0][:180]
        bibliography.append({
            "key": f"ref{index:03d}",
            "title": title_guess,
            "authors": authors[:180],
            "year": year.group(0) if year else "n.d.",
        })

    return {
        "title": title,
        "authors": authors or "",
        "abstract": " ".join(abstract_parts)[:1200],
        "sections": sections,
        "references": bibliography,
        "nocite_all": bool(bibliography),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", type=Path, required=True)
    ap.add_argument("--template", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--max-sections", type=int, default=8)
    ap.add_argument("--content-out", type=Path, default=None)
    args = ap.parse_args(argv)

    content = build_content(args.pdf, args.max_sections)
    if args.content_out:
        args.content_out.parent.mkdir(parents=True, exist_ok=True)
        args.content_out.write_text(json.dumps(content, ensure_ascii=False, indent=1),
                                    encoding="utf-8")
    files = template_emit.build(content, args.template)
    args.out.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        target = args.out / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    summary = {"pdf": args.pdf.name, "title": content["title"],
               "sections": len(content["sections"]),
               "abstract_chars": len(content["abstract"]),
               "files": sorted(files),
               "class_files": [name for name in files if name.endswith((".cls", ".sty"))]}
    print("PDF_EMIT_OK " + json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
