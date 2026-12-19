#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Verify a built deck: slide count, evidence resolution, numbers, notes, template use, render.

Usage:
    python verify_deck.py <deck.pptx> <paper.json> <slide_plan.json> <out_dir>

Every slide of slide_plan.json is matched to the deck by order; its evidence references are
resolved against paper.json (page text / figure and table captions); numbers on the slides
are checked against the paper; speaker notes are checked to be present and different from the
slide text. If LibreOffice is installed the deck is exported to PDF and pages to PNG; if not,
that is recorded as a limit rather than claimed.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

NUMBER_RE = re.compile(r"\d+(?:\.\d+)?%?")


LIGATURES = {"\ufb01": "fi", "\ufb02": "fl", "\ufb00": "ff", "\ufb03": "ffi",
             "\ufb04": "ffl"}
HYPHEN_RE = re.compile(r"(\w)-\s*\n\s*(\w)")


def norm_quote(text: str) -> str:
    """Normalise text for quote matching: ligatures, soft hyphens, line-break hyphenation,
    whitespace and case."""
    value = text or ""
    for source, target in LIGATURES.items():
        value = value.replace(source, target)
    value = value.replace("\u00ad", "")
    value = re.sub(r"-\s*\n\s*", "", value)
    value = value.replace("\u2212", "-").replace("\u2013", "-").replace("\u2014", "-")
    return " ".join(value.split()).lower()


def norm(text: str) -> str:
    return " ".join((text or "").replace("\u00a0", " ").split())


def paper_text(paper: dict) -> str:
    parts = [page.get("text", "") for page in paper.get("pages") or []]
    parts += [f"{f.get('label')} {f.get('caption')}" for f in paper.get("figures") or []]
    parts += [f"{t.get('label')} {t.get('caption')}" for t in paper.get("tables") or []]
    return "\n".join(parts)


def resolve_evidence(paper: dict, evidence: list[dict]) -> list[dict]:
    pages = {int(page["page"]): norm(page.get("text", "")) for page in paper.get("pages") or []}
    labels = {norm((item.get("label") or "").lower()): item
              for item in (paper.get("figures") or []) + (paper.get("tables") or [])}
    out = []
    for item in evidence or []:
        kind = (item.get("type") or "text").lower()
        record = {"type": kind, "given": item}
        if kind in ("figure", "table"):
            label = norm((item.get("label") or "").lower())
            match = labels.get(label)
            if match is None:
                # loose match: "Fig. 2" vs "Figure 2"
                numbers = re.findall(r"\d+", label)
                if numbers:
                    match = next((entry for key, entry in labels.items()
                                  if numbers[0] in re.findall(r"\d+", key) and
                                  (kind == "table") == ("table" in key or "表" in key)), None)
            record["resolved"] = match is not None
            record["source"] = ({"label": match.get("label"), "caption": match.get("caption"),
                                 "page": match.get("page")} if match else None)
            if item.get("page") and match and int(item["page"]) != int(match.get("page")):
                record["resolved"] = False
                record["note"] = "page mismatch"
        else:
            if item.get("page") is not None:
                page = int(item["page"])
            elif item.get("pages"):
                page = int(item["pages"][0])
            else:
                page = 1
            quote = norm(item.get("quote") or "")
            text = pages.get(page, "")
            probe = quote[:80] if quote else ""
            ok = bool(probe) and probe in text
            if not ok and quote:
                # paragraph may break across pages: check the whole paper
                ok = norm(quote)[:80] in norm(paper_text(paper))
            record["resolved"] = ok
            record["source"] = {"page": page, "quote": quote[:200]}
        out.append(record)
    return out


def slide_texts(slide) -> tuple[str, str, int, str]:
    title = ""
    if slide.shapes.title is not None and slide.shapes.title.has_text_frame:
        title = norm(slide.shapes.title.text_frame.text)
    texts = []
    pictures = 0
    for shape in slide.shapes:
        if shape.shape_type == 13 or getattr(shape, "image", None) is not None:
            pictures += 1
        if shape.has_text_frame and shape != slide.shapes.title:
            value = norm(shape.text_frame.text)
            if value:
                texts.append(value)
    return title, "\n".join(texts), pictures, ""


def render(deck_path: Path, out_dir: Path) -> dict:
    """Export PDF/PNG only when a real renderer is installed."""
    office = shutil.which("soffice") or shutil.which("libreoffice")
    if not office:
        return {"ok": False, "renderer": None,
                "reason": "LibreOffice not installed; PDF/PNG preview not produced"}
    render_dir = out_dir / "render"
    render_dir.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run([office, "--headless", "--convert-to", "pdf", "--outdir",
                        str(render_dir), str(deck_path)], check=True, capture_output=True,
                       timeout=300)
        pdf = render_dir / (deck_path.stem + ".pdf")
        if not pdf.exists():
            return {"ok": False, "renderer": Path(office).name, "reason": "conversion produced no PDF"}
        pngs = []
        try:
            import fitz  # type: ignore
            document = fitz.open(str(pdf))
            for index, page in enumerate(document):
                png = render_dir / f"slide-{index + 1:02d}.png"
                page.get_pixmap(dpi=110).save(str(png))
                pngs.append(png.name)
            document.close()
        except Exception as error:  # noqa: BLE001
            return {"ok": True, "renderer": Path(office).name, "pdf": pdf.name,
                    "pngs": [], "png_error": str(error)[:200]}
        return {"ok": True, "renderer": Path(office).name, "pdf": pdf.name, "pngs": pngs}
    except Exception as error:  # noqa: BLE001
        return {"ok": False, "renderer": Path(office).name, "reason": str(error)[:200]}


def main(argv: list[str] | None = None) -> int:
    argv = argv or sys.argv[1:]
    if len(argv) < 4:
        print("usage: verify_deck.py <deck.pptx> <paper.json> <slide_plan.json> <out_dir>",
              file=sys.stderr)
        return 2
    deck_path, paper_path, plan_path, out_dir = (Path(argv[0]), Path(argv[1]),
                                                 Path(argv[2]), Path(argv[3]))
    out_dir.mkdir(parents=True, exist_ok=True)
    from pptx import Presentation  # type: ignore
    prs = Presentation(str(deck_path))
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    paper = json.loads(paper_path.read_text(encoding="utf-8"))
    specs = plan.get("slides") or []
    max_slides = int((plan.get("deck") or {}).get("max_slides") or len(specs) or 12)
    all_paper = norm(paper_text(paper))
    paper_numbers = set(NUMBER_RE.findall(all_paper))
    slides = list(prs.slides)
    per_slide = []
    failures = []
    for index, slide in enumerate(slides):
        title, body, pictures, _ = slide_texts(slide)
        spec = specs[index] if index < len(specs) else {}
        notes = ""
        try:
            if slide.has_notes_slide:
                notes = norm(slide.notes_slide.notes_text_frame.text)
        except Exception:  # noqa: BLE001
            notes = ""
        evidence = resolve_evidence(paper, spec.get("evidence") or [])
        slide_numbers = set(NUMBER_RE.findall(title + " " + body))
        unknown = sorted(slide_numbers - paper_numbers)
        notes_ok = bool(notes) and len(notes) >= 20 and notes != norm(body)[:len(notes)]
        entry = {"slide": index + 1, "title": title, "bullets_chars": len(body),
                 "pictures": pictures, "notes_chars": len(notes),
                 "notes_ok": notes_ok, "evidence": evidence,
                 "evidence_ok": bool(evidence) and all(item["resolved"] for item in evidence),
                 "numbers_unknown": unknown, "numbers_ok": not unknown,
                 "layout": slide.slide_layout.name}
        per_slide.append(entry)
        if not title:
            failures.append(f"slide {index + 1}: no title text")
        if not entry["evidence_ok"]:
            failures.append(f"slide {index + 1}: evidence not resolved")
        if not notes_ok:
            failures.append(f"slide {index + 1}: speaker notes missing or too short")
        if unknown:
            failures.append(f"slide {index + 1}: numbers not found in paper: {unknown[:6]}")
    if len(slides) > max_slides:
        failures.append(f"slide count {len(slides)} exceeds max_slides {max_slides}")
    if len(slides) != min(len(specs), max_slides) and specs:
        failures.append(f"built {len(slides)} slides but plan has {len(specs)}")
    rendered = render(deck_path, out_dir)
    validation = {
        "deck": deck_path.name, "n_slides": len(slides), "max_slides": max_slides,
        "template_layouts_used": sorted({entry["layout"] for entry in per_slide}),
        "all_evidence_resolved": all(entry["evidence_ok"] for entry in per_slide),
        "all_numbers_in_paper": all(entry["numbers_ok"] for entry in per_slide),
        "all_notes_present": all(entry["notes_ok"] for entry in per_slide),
        "render": rendered, "failures": failures,
        "ok": not failures and len(slides) > 0,
    }
    evidence_map = {"deck": deck_path.name, "source": paper.get("source"),
                    "slides": per_slide}
    (out_dir / "evidence_map.json").write_text(json.dumps(evidence_map, ensure_ascii=False,
                                                          indent=1), encoding="utf-8")
    (out_dir / "validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=1),
                                             encoding="utf-8")
    lines = ["# Deck validation", "", f"Deck: {deck_path.name}", f"Slides: {len(slides)} / {max_slides}",
             f"Overall: {'OK' if validation['ok'] else 'ISSUES'}", "", "| # | title | evidence | notes | numbers |",
             "|---|---|---|---|---|"]
    for entry in per_slide:
        lines.append(f"| {entry['slide']} | {entry['title'][:50]} | "
                     f"{'ok' if entry['evidence_ok'] else 'FAIL'} | "
                     f"{'ok' if entry['notes_ok'] else 'FAIL'} | "
                     f"{'ok' if entry['numbers_ok'] else 'FAIL'} |")
    if failures:
        lines += ["", "## Failures", ""] + [f"- {item}" for item in failures]
    lines += ["", "## Render", "", json.dumps(rendered, ensure_ascii=False)]
    (out_dir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"slides": len(slides), "ok": validation["ok"],
                      "failures": failures[:8],
                      "render": rendered.get("renderer") or "none",
                      "render_ok": rendered.get("ok")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
