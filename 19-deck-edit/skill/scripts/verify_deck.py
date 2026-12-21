#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Verify an edited deck: template integrity, placeholders, overflow risk, fonts, evidence,
numbers, notes, slide count and (if LibreOffice is installed) a real PDF/PNG render.

Usage:
    python verify_deck.py <deck.pptx> <paper.json|none> <slide_plan.json|none> <out_dir>
                          [--template template.pptx]

What is checked
  * template: slide size and every slideMaster / slideLayout XML part identical to the
    template; theme fonts reported (major/minor latin and east-asian);
  * each slide: title text present, content placeholder or body text present, pictures;
  * overflow risk: text-frame height vs estimated wrapped lines (font metrics), per shape;
  * evidence (when a slide plan has evidence items): page quotes / figure / table labels
    resolved against paper.json;
  * numbers on slides must occur in paper.json (when a paper is given);
  * speaker notes: present, not a copy of the slide text;
  * render: LibreOffice -> PDF -> per-slide PNG, or an explicit limit when not installed.
"""

from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

NUMBER_RE = re.compile(r"\d+(?:\.\d+)?%?")
EMU_PER_PT = 12700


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
            if match is None and re.findall(r"\d+", label):
                numbers = re.findall(r"\d+", label)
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
            probe = quote[:80] if quote else ""
            ok = bool(probe) and probe in pages.get(page, "")
            if not ok and quote:
                ok = probe in norm(paper_text(paper))
            record["resolved"] = ok
            record["source"] = {"page": page, "quote": quote[:200]}
        out.append(record)
    return out


def _installed_font_names() -> set[str]:
    names: set[str] = set()
    try:
        from matplotlib import font_manager  # type: ignore
        names |= {font.name for font in font_manager.fontManager.ttflist}
    except Exception:  # noqa: BLE001
        pass
    for tool in ("fc-list",):
        executable = shutil.which(tool)
        if executable:
            try:
                out = subprocess.run([executable, ":", "family"], capture_output=True, text=True,
                                     timeout=30).stdout
                for line in out.splitlines():
                    names.add(line.split(",")[0].strip())
            except Exception:  # noqa: BLE001
                pass
    return names


def template_audit(template: Path, deck: Path) -> dict:
    from pptx import Presentation  # type: ignore
    audit: dict = {"template": template.name if template else None}
    if template and template.exists():
        with zipfile.ZipFile(template) as z_template, zipfile.ZipFile(deck) as z_deck:
            def part_hashes(zf):
                out = {}
                for name in zf.namelist():
                    if name.startswith("ppt/slideMasters/") or name.startswith("ppt/slideLayouts/") \
                            or name.startswith("ppt/theme/"):
                        out[name] = __import__("hashlib").sha256(zf.read(name)).hexdigest()
                return out
            template_parts = part_hashes(z_template)
            deck_parts = part_hashes(z_deck)
            master_names = [n for n in template_parts if n.startswith("ppt/slideMasters/")]
            layout_names = [n for n in template_parts if n.startswith("ppt/slideLayouts/")]
            theme_names = [n for n in template_parts if n.startswith("ppt/theme/")]
            audit["masters_unchanged"] = all(template_parts[n] == deck_parts.get(n)
                                             for n in master_names)
            audit["layouts_unchanged"] = all(template_parts[n] == deck_parts.get(n)
                                             for n in layout_names)
            audit["theme_unchanged"] = all(template_parts[n] == deck_parts.get(n)
                                           for n in theme_names)
            audit["layout_count_template"] = len(layout_names)
        try:
            a, b = Presentation(str(template)), Presentation(str(deck))
            audit["slide_size_matches"] = (a.slide_width == b.slide_width and
                                           a.slide_height == b.slide_height)
            audit["slide_size_in"] = [round(b.slide_width / 914400, 2),
                                      round(b.slide_height / 914400, 2)]
            audit["layouts_used_exist_in_template"] = all(
                any(slide.slide_layout.name == layout.name for layout in a.slide_layouts)
                for slide in b.slides)
        except Exception as error:  # noqa: BLE001
            audit["error"] = str(error)[:200]
    # fonts actually used: major/minor latin typefaces from the theme plus explicit run fonts
    theme_fonts: set[str] = set()
    with zipfile.ZipFile(deck) as z_deck:
        for name in z_deck.namelist():
            if name.startswith("ppt/theme/theme") and name.endswith(".xml"):
                xml = z_deck.read(name).decode("utf-8", errors="replace")
                for group in ("majorFont", "minorFont"):
                    match = re.search(rf"<a:{group}>.*?<a:latin typeface=\"([^\"]*)\"",
                                      xml, re.S)
                    if match and match.group(1):
                        theme_fonts.add(match.group(1))
    theme_fonts.discard("")
    explicit: set[str] = set()
    try:
        prs = Presentation(str(deck))
        for slide in prs.slides:
            for shape in slide.shapes:
                if not shape.has_text_frame:
                    continue
                for paragraph in shape.text_frame.paragraphs:
                    for run in paragraph.runs:
                        if run.font.name:
                            explicit.add(run.font.name)
    except Exception:  # noqa: BLE001
        pass
    installed = _installed_font_names()
    audit["theme_fonts"] = sorted(theme_fonts)
    missing = sorted(f for f in theme_fonts | explicit if f and f not in installed)
    audit["theme_fonts_missing"] = missing
    audit["explicit_run_fonts"] = sorted(explicit)
    return audit


def _font_file(name_hint: str | None):
    try:
        from matplotlib import font_manager  # type: ignore
        if name_hint:
            try:
                path = font_manager.findfont(font_manager.FontProperties(family=name_hint),
                                             fallback_to_default=False)
                if path and Path(path).exists():
                    return path
            except Exception:  # noqa: BLE001
                pass
        return font_manager.findfont(font_manager.FontProperties())
    except Exception:  # noqa: BLE001
        return None




def _deck_font_name(deck_path) -> str | None:
    try:
        import re
        import zipfile
        with zipfile.ZipFile(deck_path) as zf:
            for name in zf.namelist():
                if name.startswith("ppt/theme/theme") and name.endswith(".xml"):
                    xml = zf.read(name).decode("utf-8", errors="replace")
                    match = re.search(r'<a:majorFont>.*?<a:latin typeface="([^"]*)"', xml, re.S)
                    if match and match.group(1):
                        return match.group(1)
    except Exception:  # noqa: BLE001
        pass
    return None



def overflow_audit(slide, default_size: float = 18.0, font_name: str | None = None) -> list[dict]:
    """Estimate whether a text frame can hold its text (font-metric heuristic)."""
    from PIL import ImageFont  # type: ignore
    issues = []
    for shape in slide.shapes:
        if not shape.has_text_frame:
            continue
        text = shape.text_frame.text or ""
        if not text.strip():
            continue
        size = None
        for paragraph in shape.text_frame.paragraphs:
            if paragraph.font.size is not None:
                size = paragraph.font.size.pt
                break
            for run in paragraph.runs:
                if run.font.size is not None:
                    size = run.font.size.pt
                    break
            if size:
                break
        size = size or default_size
        font_path = _font_file(font_name)
        if not font_path:
            continue
        try:
            font = ImageFont.truetype(font_path, int(round(size)))
        except Exception:  # noqa: BLE001
            continue
        width_pt = max(1.0, shape.width / EMU_PER_PT - 14.0)
        height_pt = max(1.0, shape.height / EMU_PER_PT - 10.0)
        lines = 0
        for paragraph in text.splitlines() or [""]:
            if not paragraph:
                lines += 1
                continue
            words = paragraph.split(" ")
            current = ""
            count = 1
            for word in words:
                candidate = (current + " " + word).strip()
                if font.getlength(candidate) <= width_pt or not current:
                    current = candidate
                else:
                    count += 1
                    current = word
            lines += count
        required = lines * size * 1.25
        issues.append({"shape": shape.name, "chars": len(text), "font_pt": size,
                       "estimated_lines": lines, "required_pt": round(required, 1),
                       "frame_pt": round(height_pt, 1),
                       "overflow_risk": required > height_pt * 1.02})
    return issues


def slide_info(slide) -> dict:
    title = ""
    if slide.shapes.title is not None and slide.shapes.title.has_text_frame:
        title = norm(slide.shapes.title.text_frame.text)
    texts, pictures, text_boxes, placeholders = [], 0, 0, 0
    skip_kinds = ("FOOTER", "SLIDE_NUMBER", "DATE")
    for shape in slide.shapes:
        kind = getattr(shape.placeholder_format.type, "name", "") if shape.is_placeholder else ""
        if kind in skip_kinds:
            placeholders += 1
            continue
        if shape.shape_type == 13 or getattr(shape, "image", None) is not None:
            pictures += 1
        if shape.is_placeholder:
            placeholders += 1
        elif shape.has_text_frame and norm(shape.text_frame.text):
            text_boxes += 1
        if shape.has_text_frame and shape != slide.shapes.title:
            value = norm(shape.text_frame.text)
            if value:
                texts.append(value)
    notes = ""
    try:
        if slide.has_notes_slide:
            notes = norm(slide.notes_slide.notes_text_frame.text)
    except Exception:  # noqa: BLE001
        notes = ""
    return {"title": title, "body": "\n".join(texts), "pictures": pictures,
            "notes": notes, "text_boxes": text_boxes, "placeholders": placeholders,
            "layout": slide.slide_layout.name}


def render(deck_path: Path, out_dir: Path) -> dict:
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
            return {"ok": False, "renderer": Path(office).name,
                    "reason": "conversion produced no PDF"}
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
            return {"ok": True, "renderer": Path(office).name, "pdf": pdf.name, "pngs": [],
                    "png_error": str(error)[:200]}
        return {"ok": True, "renderer": Path(office).name, "pdf": pdf.name, "pngs": pngs}
    except Exception as error:  # noqa: BLE001
        return {"ok": False, "renderer": Path(office).name, "reason": str(error)[:200]}


def main(argv: list[str] | None = None) -> int:
    argv = argv or sys.argv[1:]
    if len(argv) < 4:
        print("usage: verify_deck.py <deck.pptx> <paper.json|none> <slide_plan.json|none> "
              "<out_dir> [--template t.pptx]", file=sys.stderr)
        return 2
    deck_path, paper_path, plan_path, out_dir = (Path(argv[0]), Path(argv[1]),
                                                 Path(argv[2]), Path(argv[3]))
    template = None
    if "--template" in argv:
        template = Path(argv[argv.index("--template") + 1])
    out_dir.mkdir(parents=True, exist_ok=True)
    from pptx import Presentation  # type: ignore
    prs = Presentation(str(deck_path))
    paper = {}
    plan = {}
    if str(paper_path).lower() not in ("none", "-", "") and paper_path.exists():
        paper = json.loads(paper_path.read_text(encoding="utf-8"))
    if str(plan_path).lower() not in ("none", "-", "") and plan_path.exists():
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
    specs = plan.get("slides") or []
    max_slides = int((plan.get("deck") or {}).get("max_slides") or len(prs.slides) or 12)
    paper_numbers = set(NUMBER_RE.findall(norm(paper_text(paper)))) if paper else set()
    theme_font = _deck_font_name(deck_path)
    slides = list(prs.slides)
    per_slide = []
    failures = []
    for index, slide in enumerate(slides):
        info = slide_info(slide)
        spec = specs[index] if index < len(specs) else {}
        evidence = resolve_evidence(paper, spec.get("evidence") or []) if paper else []
        overflow = overflow_audit(slide, font_name=theme_font)
        overflow_slides = [item for item in overflow if item.get("overflow_risk")]
        slide_numbers = set(NUMBER_RE.findall(info["title"] + " " + info["body"]))
        unknown = sorted(slide_numbers - paper_numbers) if paper else []
        notes_ok = bool(info["notes"]) and len(info["notes"]) >= 20 and \
            info["notes"] != info["body"][:len(info["notes"])]
        entry = {"slide": index + 1, **{k: info[k] for k in
                                        ("title", "pictures", "text_boxes", "placeholders",
                                         "layout")},
                 "notes_chars": len(info["notes"]), "notes_ok": notes_ok,
                 "evidence": evidence,
                 "evidence_ok": (bool(evidence) and all(item["resolved"] for item in evidence))
                 if paper and specs else None,
                 "numbers_unknown": unknown, "numbers_ok": (not unknown) if paper else None,
                 "overflow_risk": bool(overflow_slides),
                 "overflow_detail": overflow_slides[:3]}
        per_slide.append(entry)
        if not info["title"]:
            failures.append(f"slide {index + 1}: no title text")
        if not notes_ok:
            failures.append(f"slide {index + 1}: speaker notes missing, too short, or copied "
                            f"from the slide text")
        if unknown:
            failures.append(f"slide {index + 1}: numbers not in paper: {unknown[:6]}")
        if paper and specs and not entry["evidence_ok"]:
            failures.append(f"slide {index + 1}: evidence not resolved")
        if overflow_slides:
            failures.append(f"slide {index + 1}: overflow risk in {len(overflow_slides)} text "
                            f"frame(s)")
    if len(slides) > max_slides:
        failures.append(f"slide count {len(slides)} exceeds max_slides {max_slides}")
    audit = template_audit(template, deck_path) if template else \
        {"template": None, "note": "no template given; template integrity not checked"}
    if template and not audit.get("masters_unchanged", True):
        failures.append("slide master XML differs from the template")
    if template and not audit.get("layouts_unchanged", True):
        failures.append("slide layouts XML differs from the template")
    if audit.get("theme_fonts_missing"):
        failures.append("fonts missing on this machine: " +
                        ", ".join(audit["theme_fonts_missing"]))
    rendered = render(deck_path, out_dir)
    validation = {
        "deck": deck_path.name, "n_slides": len(slides), "max_slides": max_slides,
        "layouts_used": sorted({item["layout"] for item in per_slide}),
        "template_audit": audit,
        "all_evidence_resolved": all(item["evidence_ok"] for item in per_slide
                                     if item["evidence_ok"] is not None),
        "all_numbers_in_paper": all(item["numbers_ok"] for item in per_slide
                                    if item["numbers_ok"] is not None),
        "all_notes_present": all(item["notes_ok"] for item in per_slide),
        "overflow_slides": [item["slide"] for item in per_slide if item["overflow_risk"]],
        "render": rendered, "failures": failures,
        "ok": not failures and len(slides) > 0,
    }
    evidence_map = {"deck": deck_path.name, "source": paper.get("source"), "slides": per_slide}
    (out_dir / "evidence_map.json").write_text(json.dumps(evidence_map, ensure_ascii=False,
                                                          indent=1), encoding="utf-8")
    (out_dir / "validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=1),
                                             encoding="utf-8")
    lines = ["# Deck validation", "", f"Deck: {deck_path.name}",
             f"Slides: {len(slides)} / {max_slides}",
             f"Overall: {'OK' if validation['ok'] else 'ISSUES'}", "",
             "| # | title | evidence | notes | numbers | overflow |",
             "|---|---|---|---|---|---|"]
    for entry in per_slide:
        def mark(value):
            return "-" if value is None else ("ok" if value else "FAIL")
        lines.append(f"| {entry['slide']} | {entry['title'][:50]} | {mark(entry['evidence_ok'])} | "
                     f"{mark(entry['notes_ok'])} | {mark(entry['numbers_ok'])} | "
                     f"{'risk' if entry['overflow_risk'] else 'ok'} |")
    lines += ["", "## Template audit", "", json.dumps(audit, ensure_ascii=False, indent=1)]
    if failures:
        lines += ["", "## Failures", ""] + [f"- {item}" for item in failures]
    lines += ["", "## Render", "", json.dumps(rendered, ensure_ascii=False)]
    (out_dir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"slides": len(slides), "ok": validation["ok"],
                      "failures": failures[:8], "render": rendered.get("renderer") or "none",
                      "render_ok": rendered.get("ok"),
                      "template": audit.get("template")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
