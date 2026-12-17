#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Extract a paper into a structured outline: pages, sections, figure/table captions.

Usage:
    python extract_paper.py <paper.pdf|paper.docx|paper.md|paper.txt> <output_dir>

Writes ``paper.json`` (pages with text, detected sections, figure/table captions, page-level
text) and ``paper.md`` (a readable outline) into the output directory. Nothing is invented:
the claim text for slides is written by the agent from this extraction and is verified later
against these pages.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

FIGURE_RE = re.compile(
    r"(?:^|\n)\s*((?:Figure|Fig\.?|FIGURE|图)\s*[0-9]+[A-Za-z]?)"
    r"\s*[.:：]?\s*(.{5,400}?)(?=\n\s*\n|\n\s*(?:Figure|Fig\.?|Table|TABLE|表|图)\s*[0-9]|\n\s*\d+(?:\.\d+)*[.)]?\s+[A-Z]|$)")
TABLE_RE = re.compile(
    r"(?:^|\n)\s*((?:Table|TABLE|表)\s*[0-9]+[A-Za-z]?)"
    r"\s*[.:：]?\s*(.{5,400}?)(?=\n\s*\n|\n\s*(?:Figure|Fig\.?|Table|TABLE|表|图)\s*[0-9]|\n\s*\d+(?:\.\d+)*[.)]?\s+[A-Z]|$)")
SECTION_RE = re.compile(
    r"^\s*(?:\d+(?:\.\d+)*)[.)]?\s+([A-Z][A-Za-z0-9 ,;:\-]{2,70})\s*$|"
    r"^\s*(Abstract|Introduction|Background|Methods?|Materials? and Methods|Results?|Discussion|"
    r"Conclusions?|Limitations|References|Acknowledg(e)?ments|摘要|引言|方法|结果|讨论|结论|"
    r"参考文献|致谢)\s*$", re.IGNORECASE)


def load_pages(path: Path) -> list[dict]:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        try:
            import fitz  # type: ignore
        except Exception:  # noqa: BLE001
            import pymupdf as fitz  # type: ignore
        document = fitz.open(str(path))
        pages = []
        for index, page in enumerate(document):
            pages.append({"page": index + 1, "text": page.get_text("text") or "",
                          "width": page.rect.width, "height": page.rect.height})
        document.close()
        return pages
    if suffix in (".docx", ".doc"):
        from docx import Document
        document = Document(str(path))
        text = "\n".join(paragraph.text for paragraph in document.paragraphs)
        return [{"page": 1, "text": text, "width": None, "height": None}]
    text = path.read_text(encoding="utf-8", errors="replace")
    if suffix == ".md":
        text = re.sub(r"^#+\s*", "", text, flags=re.M)
    # split into pseudo-pages of ~3000 characters on paragraph boundaries
    pages, current, size = [], [], 0
    for paragraph in text.split("\n"):
        current.append(paragraph)
        size += len(paragraph)
        if size >= 3000:
            pages.append({"page": len(pages) + 1, "text": "\n".join(current), "width": None,
                          "height": None})
            current, size = [], 0
    if current:
        pages.append({"page": len(pages) + 1, "text": "\n".join(current), "width": None,
                      "height": None})
    return pages


def detect_title(pages: list[dict]) -> str:
    if not pages:
        return ""
    for line in pages[0]["text"].splitlines():
        candidate = line.strip()
        if 8 <= len(candidate) <= 200 and not candidate.lower().startswith(("abstract", "摘要")):
            return candidate
    return ""


def detect_sections(pages: list[dict]) -> list[dict]:
    sections: list[dict] = []
    current = {"title": "Front matter", "page": 1, "lines": []}
    for page in pages:
        for line in page["text"].splitlines():
            match = SECTION_RE.match(line.strip())
            if match and len(line.strip()) <= 80:
                if current["lines"] and any(item.strip() for item in current["lines"]):
                    sections.append({"title": current["title"], "page": current["page"],
                                     "text": "\n".join(current["lines"]).strip()})
                title = (match.group(1) or match.group(0) or "").strip()
                current = {"title": title or "Section", "page": page["page"], "lines": []}
            else:
                current["lines"].append(line)
    if current["lines"] and any(item.strip() for item in current["lines"]):
        sections.append({"title": current["title"], "page": current["page"],
                         "text": "\n".join(current["lines"]).strip()})
    return sections


def detect_captions(pages: list[dict], pattern, kind: str) -> list[dict]:
    found = []
    for page in pages:
        for match in pattern.finditer(page["text"]):
            label = re.sub(r"\s+", " ", match.group(1)).strip()
            caption = re.sub(r"\s+", " ", match.group(2)).strip()
            found.append({"kind": kind, "label": label, "caption": caption,
                          "page": page["page"]})
    return found


def main(argv: list[str] | None = None) -> int:
    argv = argv or sys.argv[1:]
    if len(argv) < 2:
        print("usage: extract_paper.py <paper> <output_dir>", file=sys.stderr)
        return 2
    paper_path, out_dir = Path(argv[0]), Path(argv[1])
    out_dir.mkdir(parents=True, exist_ok=True)
    pages = load_pages(paper_path)
    title = detect_title(pages)
    sections = detect_sections(pages)
    figures = detect_captions(pages, FIGURE_RE, "figure")
    tables = detect_captions(pages, TABLE_RE, "table")
    payload = {"source": paper_path.name, "title": title, "n_pages": len(pages),
               "pages": pages, "sections": sections, "figures": figures, "tables": tables,
               "words": sum(len(page["text"].split()) for page in pages)}
    (out_dir / "paper.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1),
                                        encoding="utf-8")
    lines = [f"# {title or paper_path.stem}", ""]
    for section in sections:
        lines.append(f"## {section['title']} (p.{section['page']})")
        lines.append("")
        lines.append(section["text"][:4000])
        lines.append("")
    if figures or tables:
        lines.append("## Captions")
        for item in figures + tables:
            lines.append(f"- {item['label']} (p.{item['page']}): {item['caption'][:300]}")
    (out_dir / "paper.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"pages": len(pages), "sections": len(sections),
                      "figures": len(figures), "tables": len(tables), "words": payload["words"],
                      "title": title[:80]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
