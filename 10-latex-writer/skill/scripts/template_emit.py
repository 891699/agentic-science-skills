#!/usr/bin/env python3
"""Emit a LaTeX project from a supplied template.

The template is a .tex file with placeholders ({{title}}, {{authors}}, {{abstract}},
{{body}}); any .cls / .sty / .bst next to it is copied into the project so the template's
own class is used. This keeps the emitter's own layout untouched and lets a challenge
supply its house style.

Usage:
    python template_emit.py --content content.json --template template.tex --out PROJECT
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

SPECIALS = {
    "\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#",
    "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}


UNICODE_MATH = {
    "\u2217": r"$\ast$", "\u2212": r"$-$", "\u221a": r"$\surd$", "\u00b1": r"$\pm$",
    "\u00d7": r"$\times$", "\u00b7": r"$\cdot$", "\u221e": r"$\infty$",
    "\u2248": r"$\approx$", "\u2260": r"$\ne$", "\u2264": r"$\le$",
    "\u2265": r"$\ge$", "\u2192": r"$\to$", "\u2190": r"$\leftarrow$",
    "\u2208": r"$\in$", "\u2211": r"$\sum$", "\u220f": r"$\prod$",
    "\u221d": r"$\propto$", "\u2032": r"$'$", "\u2033": r"$''$",
    "\ufb01": "fi", "\ufb02": "fl", "\u00a0": " ", "\u00ad": "",
}


UNICODE_MATH = {
    "\u2217": r"$\ast$", "\u2212": r"$-$", "\u221a": r"$\surd$", "\u00b1": r"$\pm$",
    "\u00d7": r"$\times$", "\u00b7": r"$\cdot$", "\u221e": r"$\infty$",
    "\u2248": r"$\approx$", "\u2260": r"$\ne$", "\u2264": r"$\le$", "\u2265": r"$\ge$",
    "\u226a": r"$\ll$", "\u226b": r"$\gg$", "\u2192": r"$\to$", "\u2190": r"$\leftarrow$",
    "\u2194": r"$\leftrightarrow$", "\u2208": r"$\in$", "\u2209": r"$\notin$",
    "\u2211": r"$\sum$", "\u220f": r"$\prod$", "\u222b": r"$\int$", "\u2202": r"$\partial$",
    "\u2207": r"$\nabla$", "\u2205": r"$\varnothing$", "\u2286": r"$\subseteq$",
    "\u2287": r"$\supseteq$", "\u222a": r"$\cup$", "\u2229": r"$\cap$",
    "\u2227": r"$\wedge$", "\u2228": r"$\vee$", "\u00ac": r"$\neg$", "\u2200": r"$\forall$",
    "\u2203": r"$\exists$", "\u223c": r"$\sim$", "\u221d": r"$\propto$", "\u22a4": r"$\top$",
    "\u22a5": r"$\bot$", "\u2329": r"$\langle$", "\u232a": r"$\rangle$",
    "\u2218": r"$\circ$", "\u2295": r"$\oplus$", "\u2297": r"$\otimes$",
    "\u2216": r"$\setminus$", "\u22ef": r"$\cdots$", "\u2026": r"\ldots{}",
    "\u2032": r"$'$", "\u2033": r"$''$", "\u2013": "--", "\u2014": "---",
    "\u2018": "`", "\u2019": "'", "\u201c": "``", "\u201d": "''",
    "\ufb01": "fi", "\ufb02": "fl", "\u00a0": " ", "\u00ad": "",
}
GREEK = {
    "\u03b1": r"$\alpha$", "\u03b2": r"$\beta$", "\u03b3": r"$\gamma$", "\u03b4": r"$\delta$",
    "\u03b5": r"$\epsilon$", "\u03b6": r"$\zeta$", "\u03b7": r"$\eta$", "\u03b8": r"$\theta$",
    "\u03b9": r"$\iota$", "\u03ba": r"$\kappa$", "\u03bb": r"$\lambda$", "\u03bc": r"$\mu$",
    "\u03bd": r"$\nu$", "\u03be": r"$\xi$", "\u03c0": r"$\pi$", "\u03c1": r"$\rho$",
    "\u03c3": r"$\sigma$", "\u03c4": r"$\tau$", "\u03c5": r"$\upsilon$",
    "\u03c6": r"$\phi$", "\u03c7": r"$\chi$", "\u03c8": r"$\psi$", "\u03c9": r"$\omega$",
    "\u0394": r"$\Delta$", "\u03a3": r"$\Sigma$", "\u03a9": r"$\Omega$", "\u03a6": r"$\Phi$",
    "\u0398": r"$\Theta$", "\u039b": r"$\Lambda$",
}
SANITIZE_STATS = {"mapped": 0, "dropped": 0, "dropped_chars": []}


def _is_latin(char: str) -> bool:
    code = ord(char)
    return 0x80 <= code <= 0x24F


def sanitize(text: str) -> str:
    """Replace characters pdflatex cannot typeset; count whatever had to be dropped."""
    out = []
    for char in text or "":
        if ord(char) < 128:
            out.append(char)
        elif char in UNICODE_MATH:
            out.append(UNICODE_MATH[char])
            SANITIZE_STATS["mapped"] += 1
        elif char in GREEK:
            out.append(GREEK[char])
            SANITIZE_STATS["mapped"] += 1
        elif _is_latin(char):
            out.append(char)
        else:
            SANITIZE_STATS["dropped"] += 1
            if char not in SANITIZE_STATS["dropped_chars"]:
                SANITIZE_STATS["dropped_chars"].append(char)
    return "".join(out)


def escape(text: str) -> str:
    """Sanitize first, then escape the remaining LaTeX specials."""
    protected: dict[str, str] = {}
    text = sanitize(text)
    for index, token in enumerate(("$",)):
        pass
    out = []
    index = 0
    while index < len(text):
        char = text[index]
        if char == "$":
            end = text.find("$", index + 1)
            if end != -1:
                out.append(text[index:end + 1])
                index = end + 1
                continue
        out.append(SPECIALS.get(char, char))
        index += 1
    return "".join(out)
def slug(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return cleaned or "section"


def render_table(table: dict) -> str:
    columns = table.get("columns") or []
    rows = table.get("rows") or []
    spec = "l" + "r" * (len(columns) - 1)
    lines = ["\\begin{table}[t]", "  \\centering",
             "  \\caption{" + escape(table.get("caption", "")) + "}",
             "  \\label{tab:" + slug(table.get("label", "table")) + "}",
             "  \\begin{tabular}{" + spec + "}", "    \\toprule",
             "    " + " & ".join(escape(c) for c in columns) + " \\\\", "    \\midrule"]
    for row in rows:
        lines.append("    " + " & ".join(escape(str(cell)) for cell in row) + " \\\\")
    lines += ["    \\bottomrule", "  \\end{tabular}", "\\end{table}", ""]
    return "\n".join(lines)


def render_equation(equation: dict) -> str:
    return "\n".join(["\\begin{equation}",
                      "  \\label{eq:" + slug(equation.get("label", "eq")) + "}",
                      "  " + equation.get("latex", ""), "\\end{equation}", ""])


def render_body(content: dict) -> str:
    parts: list[str] = []
    for index, section in enumerate(content.get("sections") or [], start=1):
        heading = section.get("heading", f"Section {index}")
        parts.append("\\section{" + escape(heading) + "}")
        parts.append("\\label{sec:" + slug(heading) + "}")
        if section.get("table"):
            parts.append(render_table(section["table"]))
        if section.get("equation"):
            parts.append(render_equation(section["equation"]))
        for paragraph in section.get("paragraphs") or []:
            value = paragraph if isinstance(paragraph, str) else paragraph.get("text", "")
            cites = [] if isinstance(paragraph, str) else (paragraph.get("cites") or [])
            rendered = escape(value)
            if cites:
                rendered += " \\cite{" + ",".join(cites) + "}"
            parts.append(rendered)
            parts.append("")
    return "\n".join(parts)


def render_bib(content: dict) -> str:
    lines: list[str] = []
    for entry in content.get("references") or []:
        lines.append("@misc{" + entry["key"] + ",")
        lines.append("  title = {" + entry.get("title", "") + "},")
        lines.append("  author = {" + entry.get("authors", "") + "},")
        lines.append("  year = {" + str(entry.get("year", "n.d.")) + "},")
        lines.append("}")
        lines.append("")
    return "\n".join(lines)


def build(content: dict, template: Path) -> dict[str, str]:
    SANITIZE_STATS.update({"mapped": 0, "dropped": 0, "dropped_chars": []})
    text = template.read_text(encoding="utf-8")
    body = render_body(content)
    if content.get("nocite_all"):
        body = body + "\n\\nocite{*}\n"
    filled = (text
              .replace("{{title}}", escape(content.get("title", "Untitled")))
              .replace("{{authors}}", escape(content.get("authors", "")))
              .replace("{{abstract}}", escape((content.get("abstract") or "").strip()))
              .replace("{{body}}", body))
    if not content.get("references"):
        filled = re.sub(r"\\bibliographystyle\{[^}]*\}\s*", "", filled)
        filled = re.sub(r"\\bibliography\{[^}]*\}\s*", "", filled)
    missing = [name for name in ("{{title}}", "{{authors}}", "{{body}}")
               if name in filled]
    files = {"main.tex": filled, "refs.bib": render_bib(content),
             "template_report.json": json.dumps({
                 "template": str(template),
                 "placeholders": ["title", "authors", "abstract", "body"],
                 "unfilled": missing,
                 "class_files": sorted(p.name for p in template.parent.iterdir()
                                       if p.suffix.lower() in (".cls", ".sty", ".bst")),
                 "sanitized": {"mapped": SANITIZE_STATS["mapped"],
                                "dropped": SANITIZE_STATS["dropped"],
                                "dropped_chars": SANITIZE_STATS["dropped_chars"]},
             }, ensure_ascii=False, indent=1)}
    for sibling in template.parent.iterdir():
        if sibling.suffix.lower() in (".cls", ".sty", ".bst"):
            files[sibling.name] = sibling.read_text(encoding="utf-8", errors="replace")
    return files


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--content", type=Path, required=True)
    ap.add_argument("--template", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)

    content = json.loads(args.content.read_text(encoding="utf-8"))
    files = build(content, args.template)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "sections").mkdir(exist_ok=True)
    for name, text in files.items():
        target = args.out / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    print("TEMPLATE_EMIT_OK " + json.dumps({
        "files": sorted(files),
        "class_files": [n for n in files if n.endswith((".cls", ".sty"))],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
