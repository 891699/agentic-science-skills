#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build an editable PPTX deck from slide_plan.json, a paper.json and a template.

Usage:
    python build_deck.py <slide_plan.json> <paper.json> <template.pptx|none> <out_dir>

The template's layouts, placeholders and theme are reused; only text is written into
placeholders and pictures are placed inside the content area, so the deck stays editable and
keeps the template's fonts/colours. Speaker notes are written to the notes page.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def norm(text: str) -> str:
    return " ".join((text or "").split())


def _placeholder(slide, kinds):
    for shape in slide.placeholders:
        if shape.placeholder_format.type in kinds:
            return shape
    return None


def _content_placeholders(slide):
    from pptx.enum.shapes import PP_PLACEHOLDER  # type: ignore
    body_types = {PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT, PP_PLACEHOLDER.SUBTITLE}
    out = []
    for shape in slide.placeholders:
        if shape.placeholder_format.type in body_types and shape != slide.shapes.title:
            out.append(shape)
    return out


def _find_layout(prs, name: str | None, fallback_index: int):
    if name:
        for layout in prs.slide_layouts:
            if name.lower() in layout.name.lower():
                return layout
        for layout in prs.slide_layouts:
            if layout.name.lower() in name.lower():
                return layout
    try:
        return prs.slide_layouts[fallback_index]
    except IndexError:
        return prs.slide_layouts[len(prs.slide_layouts) - 1]


def _fill_paragraphs(text_frame, bullets) -> None:
    from pptx.util import Pt  # type: ignore
    text_frame.clear()
    text_frame.word_wrap = True
    first = True
    for item in bullets or []:
        if isinstance(item, str):
            text, level = item, 0
        else:
            text, level = item.get("text", ""), int(item.get("level", 0))
        paragraph = text_frame.paragraphs[0] if first else text_frame.add_paragraph()
        first = False
        paragraph.text = str(text)
        paragraph.level = level


def _fit_bullets(text_frame, bullets) -> None:
    try:
        from pptx.enum.text import MSO_AUTO_SIZE  # type: ignore
        text_frame.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    except Exception:  # noqa: BLE001
        pass


def _fit_title(title_shape, text: str) -> None:
    title_shape.text_frame.clear()
    title_shape.text_frame.word_wrap = True
    title_shape.text_frame.text = text
    try:
        from pptx.enum.text import MSO_AUTO_SIZE  # type: ignore
        title_shape.text_frame.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    except Exception:  # noqa: BLE001
        pass
    if len(text) > 80:
        from pptx.util import Pt  # type: ignore
        for paragraph in title_shape.text_frame.paragraphs:
            for run in paragraph.runs:
                run.font.size = Pt(24)


def build(plan: dict, paper: dict, template: Path | None, out_dir: Path) -> dict:
    from pptx import Presentation  # type: ignore
    from pptx.util import Inches  # type: ignore

    if template and Path(template).exists():
        prs = Presentation(str(template))
        template_used = Path(template).name
    else:
        prs = Presentation()
        template_used = None
    width = prs.slide_width
    height = prs.slide_height
    max_slides = int((plan.get("deck") or {}).get("max_slides") or 12)
    slides = plan.get("slides") or []
    truncated = max(0, len(slides) - max_slides)
    records = []
    for index, spec in enumerate(slides[:max_slides]):
        is_title = index == 0 and (spec.get("layout") or spec.get("kind") or "").lower() in (
            "title", "title slide", "封面", "")
        layout_name = spec.get("layout") or spec.get("kind")
        layout = _find_layout(prs, layout_name, 0 if is_title else 1)
        slide = prs.slides.add_slide(layout)
        title_shape = slide.shapes.title
        if title_shape is not None:
            _fit_title(title_shape, str(spec.get("title") or ""))
        holders = _content_placeholders(slide)
        subtitle_text = spec.get("subtitle")
        bullets = spec.get("bullets") or []
        figure = spec.get("figure") or {}
        picture_done = False
        if subtitle_text and holders:
            _fill_paragraphs(holders[0].text_frame, [subtitle_text])
            records.append({"slide": index + 1, "title": spec.get("title"), "subtitle": True})
            if not bullets and not figure:
                _write_notes(slide, spec.get("notes"))
                continue
            holders = holders[1:]
        if figure and figure.get("path"):
            path = Path(figure["path"])
            if not path.is_absolute():
                path = Path(plan.get("_base_dir", ".")) / path
            if path.exists():
                if len(holders) >= 2:
                    target = holders[1]
                    place = (target.left, target.top, target.width, target.height)
                    target._element.getparent().remove(target._element)
                    if bullets:
                        _fill_paragraphs(holders[0].text_frame, bullets)
                        _fit_bullets(holders[0].text_frame, bullets)
                elif holders:
                    source = holders[0]
                    full_left, full_top = source.left, source.top
                    full_width, full_height = source.width, source.height
                    if bullets:
                        source.left, source.top = full_left, full_top
                        source.width = int(full_width * 0.48)
                        source.height = full_height
                        _fill_paragraphs(source.text_frame, bullets)
                        _fit_bullets(source.text_frame, bullets)
                    else:
                        source._element.getparent().remove(source._element)
                    place = (full_left + int(full_width * 0.52), full_top,
                             int(full_width * 0.48), full_height)
                else:
                    top = int(height * 0.22)
                    place = (int(width * 0.08), top, int(width * 0.84),
                             int(height * 0.68))
                left, top, box_w, box_h = place
                picture = slide.shapes.add_picture(str(path), left, top, width=box_w)
                if picture.height > box_h:
                    ratio = box_h / picture.height
                    picture.height = int(picture.height * ratio)
                    picture.width = int(picture.width * ratio)
                crop = figure.get("crop")
                if isinstance(crop, (list, tuple)) and len(crop) == 4:
                    picture.crop_left, picture.crop_top = float(crop[0]), float(crop[1])
                    picture.crop_right = 1.0 - float(crop[2])
                    picture.crop_bottom = 1.0 - float(crop[3])
                picture_done = True
        elif bullets and holders:
            _fill_paragraphs(holders[0].text_frame, bullets)
            _fit_bullets(holders[0].text_frame, bullets)
        _write_notes(slide, spec.get("notes"))
        records.append({"slide": index + 1, "title": spec.get("title"),
                        "layout": layout.name, "bullets": len(bullets),
                        "figure": bool(picture_done)})
    out_dir.mkdir(parents=True, exist_ok=True)
    deck_path = out_dir / (plan.get("deck", {}).get("file_name") or "deck.pptx")
    prs.save(str(deck_path))
    notes_lines = ["# Speaker notes", ""]
    for index, spec in enumerate(slides[:max_slides]):
        notes_lines.append(f"## Slide {index + 1}: {spec.get('title') or ''}")
        notes_lines.append("")
        notes_lines.append(spec.get("notes") or "")
        notes_lines.append("")
    (out_dir / "speaker_notes.md").write_text("\n".join(notes_lines) + "\n", encoding="utf-8")
    return {"deck": deck_path.name, "slides_built": len(records), "slides_planned": len(slides),
            "truncated": truncated, "template": template_used, "records": records}


def _write_notes(slide, notes) -> None:
    if not notes:
        return
    try:
        frame = slide.notes_slide.notes_text_frame
        frame.text = str(notes)
    except Exception:  # noqa: BLE001
        pass


def main(argv: list[str] | None = None) -> int:
    argv = argv or sys.argv[1:]
    if len(argv) < 4:
        print("usage: build_deck.py <slide_plan.json> <paper.json> <template.pptx|none> <out_dir>",
              file=sys.stderr)
        return 2
    plan_path, paper_path = Path(argv[0]), Path(argv[1])
    template = None if argv[2].lower() in ("none", "-", "") else Path(argv[2])
    out_dir = Path(argv[3])
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    plan["_base_dir"] = str(plan_path.parent)
    paper = json.loads(paper_path.read_text(encoding="utf-8"))
    result = build(plan, paper, template, out_dir)
    (out_dir / "build_report.json").write_text(json.dumps(result, ensure_ascii=False, indent=1),
                                               encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("deck", "slides_built", "template", "truncated")},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
