#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Adapt slide content into a target template: layouts, placeholders, size ladder, figures.

Usage:
    python adapt_template.py <slide_plan.json> <template.pptx> <profile.json|none> <out_dir>

The content (title, bullets, notes, figures) comes from slide_plan.json; every visual
property — slide size, layouts, placeholders, theme fonts and colours — comes from the
template. Titles and bodies are fitted with a font-size ladder down to a floor (title 20 pt,
body 16 pt) by measuring wrapped text against the placeholder geometry; figure containers
keep the image aspect ratio (no stretching) and multi-figure slides split the content area.
Footer and slide-number placeholders of the layout are cloned into the slide when the
template provides them. A layout_report.json records every decision.
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

EMU_PER_INCH = 914400
EMU_PER_PT = 12700
TITLE_SIZES = [40, 36, 32, 28, 24, 20]
BODY_SIZES = [28, 24, 22, 20, 18, 16]
INSET_PT = 7.2  # 0.1 inch default left/right text inset




def _kind(shape) -> str:
    """Placeholder kind as a plain name (TITLE, BODY, OBJECT, FOOTER, SLIDE_NUMBER, ...)."""
    kind = shape.placeholder_format.type
    name = getattr(kind, "name", None)
    if name:
        return str(name)
    text = str(kind)
    return text.split(" (")[0].split(".")[-1]



def _font_paths(profile: dict) -> dict:
    paths = {"latin": None, "ea": None}
    try:
        from matplotlib import font_manager  # type: ignore
        for key in ("latin", "ea"):
            name = (profile.get("theme", {}).get("major", {}) or {}).get(key)
            if name:
                try:
                    candidate = font_manager.findfont(font_manager.FontProperties(family=name),
                                                      fallback_to_default=False)
                    if candidate and Path(candidate).exists():
                        paths[key] = candidate
                except Exception:  # noqa: BLE001
                    pass
        fallback = font_manager.findfont(font_manager.FontProperties())
        paths["latin"] = paths["latin"] or fallback
        paths["ea"] = paths["ea"] or paths["latin"]
    except Exception:  # noqa: BLE001
        pass
    return paths


def _measure_lines(lines: list[str], font_path: str, size: float, width_pt: float) -> int:
    from PIL import ImageFont  # type: ignore
    if not font_path:
        return sum(max(1, int(len(line) / max(20, width_pt / (size * 0.55)))) for line in lines)
    try:
        font = ImageFont.truetype(font_path, max(6, int(round(size))))
    except Exception:  # noqa: BLE001
        return len(lines)
    total = 0
    for line in lines:
        if not line.strip():
            total += 1
            continue
        words = line.split(" ")
        current, count = "", 1
        for word in words:
            candidate = (current + " " + word).strip()
            if font.getlength(candidate) <= width_pt or not current:
                current = candidate
            else:
                count += 1
                current = word
        total += count
    return total


def fit_size(texts: list[str], font_path: str, width_in: float, height_in: float,
             sizes: list[float]) -> dict:
    width_pt = max(20.0, width_in * 72.0 - 2 * INSET_PT)
    height_pt = max(10.0, height_in * 72.0 - 10.0)
    best = None
    for size in sizes:
        lines = _measure_lines(texts, font_path, size, width_pt)
        required = lines * size * 1.25
        best = {"font_pt": size, "est_lines": lines, "required_pt": round(required, 1),
                "height_pt": round(height_pt, 1), "fits": required <= height_pt}
        if best["fits"]:
            return best
    return best or {"font_pt": sizes[-1], "fits": False}


def _clone_placeholder(slide, layout_shape, text: str) -> bool:
    from pptx.util import Pt  # type: ignore
    try:
        element = copy.deepcopy(layout_shape._element)
        sp_tree = slide.shapes._spTree
        max_id = 1
        for node in sp_tree.iter():
            if node.tag.endswith("}cNvPr") and node.get("id"):
                try:
                    max_id = max(max_id, int(node.get("id")))
                except ValueError:
                    continue
        for node in element.iter():
            if node.tag.endswith("}cNvPr"):
                node.set("id", str(max_id + 1))
                break
        sp_tree.append(element)
        shape = slide.shapes[-1]
        shape.text_frame.text = text
        for paragraph in shape.text_frame.paragraphs:
            paragraph.font.size = Pt(10)
        return True
    except Exception:  # noqa: BLE001
        return False


def pick_layout(prs, profile: dict, role: str):
    roles = profile.get("roles", {})
    by_name = {layout.name: layout for layout in prs.slide_layouts}
    candidate_names = roles.get(role, [])
    for name in candidate_names:
        if name in by_name:
            return by_name[name]
    if role == "title":
        for layout in prs.slide_layouts:
            types = {str(item["type"]).split(".")[-1] for item in
                     next((entry["placeholders"] for entry in profile.get("layouts", [])
                           if entry["name"] == layout.name), [])}
            if "SUBTITLE" in types or "CENTER_TITLE" in types:
                return layout
    if role == "section":
        for layout in prs.slide_layouts:
            if "section" in layout.name.lower() or "分节" in layout.name:
                return layout
    for layout in prs.slide_layouts:
        if "title and content" in layout.name.lower():
            return layout
    try:
        return prs.slide_layouts[1]
    except IndexError:
        return prs.slide_layouts[len(prs.slide_layouts) - 1]


def _placeholder_types(profile: dict, layout_name: str) -> set[str]:
    for entry in profile.get("layouts", []):
        if entry["name"] == layout_name:
            return {str(item["type"]).split(".")[-1] for item in entry["placeholders"]}
    return set()


def _content_rect(slide, prs, layout_name: str, profile: dict) -> dict:
    """The layout's body placeholder geometry, or a safe-area fallback."""
    for shape in slide.placeholders:
        kind = _kind(shape)
        if kind in ("BODY", "OBJECT", "PICTURE", "TEXT") and shape != slide.shapes.title:
            return {"left": shape.left / EMU_PER_INCH, "top": shape.top / EMU_PER_INCH,
                    "width": shape.width / EMU_PER_INCH, "height": shape.height / EMU_PER_INCH,
                    "source": "placeholder"}
    for entry in profile.get("layouts", []):
        if entry["name"] == layout_name:
            for item in entry["placeholders"]:
                if item["type"] in ("BODY", "OBJECT", "PICTURE", "TEXT") and \
                        item["width_in"] and item["height_in"]:
                    return {"left": item["left_in"], "top": item["top_in"],
                            "width": item["width_in"], "height": item["height_in"],
                            "source": "layout_placeholder"}
    width = prs.slide_width / EMU_PER_INCH
    height = prs.slide_height / EMU_PER_INCH
    return {"left": 0.5, "top": 1.35, "width": width - 1.0, "height": height - 1.85,
            "source": "fallback_safe_area"}


def _place_picture(slide, path: Path, box: dict, crop=None) -> dict:
    from pptx.util import Inches  # type: ignore
    picture = slide.shapes.add_picture(str(path), Inches(box["left"]), Inches(box["top"]),
                                       width=Inches(box["width"]))
    source_ratio = picture.width / picture.height
    max_height = Inches(box["height"])
    if picture.height > max_height:
        ratio = max_height / picture.height
        picture.height = int(picture.height * ratio)
        picture.width = int(picture.width * ratio)
    placed_ratio = picture.width / picture.height
    if isinstance(crop, (list, tuple)) and len(crop) == 4:
        picture.crop_left, picture.crop_top = float(crop[0]), float(crop[1])
        picture.crop_right = float(1.0 - crop[2])
        picture.crop_bottom = float(1.0 - crop[3])
    return {"file": path.name, "left_in": round(picture.left / EMU_PER_INCH, 2),
            "top_in": round(picture.top / EMU_PER_INCH, 2),
            "width_in": round(picture.width / EMU_PER_INCH, 2),
            "height_in": round(picture.height / EMU_PER_INCH, 2),
            "source_aspect": round(source_ratio, 4), "placed_aspect": round(placed_ratio, 4),
            "aspect_preserved": abs(source_ratio - placed_ratio) < 0.02}


def build(plan: dict, template: Path, profile: dict, base_dir: Path, out_dir: Path) -> dict:
    from pptx import Presentation  # type: ignore
    from pptx.util import Inches, Pt  # type: ignore

    prs = Presentation(str(template))
    fonts = _font_paths(profile)
    deck_cfg = plan.get("deck") or {}
    footer_text = deck_cfg.get("footer") or ""
    slides_plan = plan.get("slides") or []
    max_slides = int(deck_cfg.get("max_slides") or len(slides_plan) or 12)
    records = []
    prs.slides._sldIdLst  # noqa: B018
    for index, spec in enumerate(slides_plan[:max_slides]):
        role = (spec.get("role") or "").lower()
        if not role:
            if index == 0:
                role = "title"
            elif (spec.get("layout") or "").lower().find("section") >= 0:
                role = "section"
            else:
                role = "content"
        layout = pick_layout(prs, profile, role)
        slide = prs.slides.add_slide(layout)
        layout_name = layout.name
        types = _placeholder_types(profile, layout_name)
        record = {"slide": index + 1, "role": role, "layout": layout_name,
                  "layout_placeholders": sorted(types), "figures": [], "overflow": False}
        title_shape = slide.shapes.title
        title_text = str(spec.get("title") or "")
        if title_shape is not None:
            title_shape.text_frame.clear()
            title_shape.text_frame.word_wrap = True
            title_shape.text_frame.text = title_text
            box = {"width": title_shape.width / EMU_PER_INCH,
                   "height": title_shape.height / EMU_PER_INCH}
            fit = fit_size([title_text], fonts["latin"], box["width"], box["height"],
                           TITLE_SIZES)
            for paragraph in title_shape.text_frame.paragraphs:
                paragraph.font.size = Pt(fit["font_pt"])
            record["title"] = {"text_len": len(title_text), **fit}
            record["overflow"] = record["overflow"] or not fit["fits"]
        holders = [shape for shape in slide.placeholders
                   if shape != slide.shapes.title and
                   _kind(shape) in ("BODY", "OBJECT", "SUBTITLE", "TEXT")]
        subtitle = spec.get("subtitle")
        bullets = spec.get("bullets") or []
        figures = []
        for item in (spec.get("figures") or []):
            if isinstance(item, dict):
                figures.append(item)
        if isinstance(spec.get("figure"), dict):
            figures.insert(0, spec["figure"])
        if subtitle and role == "title" and holders:
            holder = holders[0]
            holder.text_frame.text = str(subtitle)
            for paragraph in holder.text_frame.paragraphs:
                paragraph.font.size = Pt(20)
            record["subtitle"] = True
            holders = holders[1:]
        elif subtitle:
            record["subtitle_ignored"] = "no subtitle placeholder in this layout"
        if bullets and holders:
            holder = holders[0]
            content_before = _content_rect(slide, prs, layout_name, profile)
            holder.text_frame.word_wrap = True
            holder.text_frame.clear()
            texts = []
            first = True
            for item in bullets:
                if isinstance(item, str):
                    text, level = item, 0
                else:
                    text, level = item.get("text", ""), int(item.get("level", 0))
                paragraph = holder.text_frame.paragraphs[0] if first else \
                    holder.text_frame.add_paragraph()
                first = False
                paragraph.text = str(text)
                paragraph.level = level
                texts.append(str(text))
            box = {"width": holder.width / EMU_PER_INCH,
                   "height": holder.height / EMU_PER_INCH}
            if figures:
                box["width"] = box["width"] * 0.46
                keep_height = holder.height
                holder.width = int(holder.width * 0.46)
                holder.height = keep_height  # width change with auto-fit resets the height to 0
            fit = fit_size(texts, fonts["latin"], box["width"], box["height"], BODY_SIZES)
            for paragraph in holder.text_frame.paragraphs:
                paragraph.font.size = Pt(fit["font_pt"])
            record["body"] = {"bullets": len(bullets), **fit}
            record["overflow"] = record["overflow"] or not fit["fits"]
            content_box = _content_rect(slide, prs, layout_name, profile)
            holder_left = holder.left / EMU_PER_INCH
            holder_top = holder.top / EMU_PER_INCH
            holder_w = holder.width / EMU_PER_INCH
            holder_h = holder.height / EMU_PER_INCH
            if figures:
                full_left = content_before["left"]
                full_width = content_before["width"]
                figure_box = {"left": holder_left + holder_w + 0.1, "top": holder_top,
                              "width": max(0.5, full_left + full_width -
                                           (holder_left + holder_w + 0.1)),
                              "height": holder_h}
        elif figures:
            content_box = _content_rect(slide, prs, layout_name, profile)
            figure_box = dict(content_box)
            record["body"] = None
        else:
            figure_box = None
            record["body"] = None
        if figures and figure_box:
            count = len(figures)
            gap = 0.12
            for position, item in enumerate(figures):
                path = Path(str(item.get("path") or ""))
                if not path.is_absolute():
                    path = base_dir / path
                if not path.exists():
                    record["figures"].append({"file": path.name, "missing": True})
                    continue
                if count == 1:
                    box = dict(figure_box)
                else:
                    cell_w = (figure_box["width"] - gap * (count - 1)) / count
                    box = {"left": figure_box["left"] + position * (cell_w + gap),
                           "top": figure_box["top"], "width": cell_w,
                           "height": figure_box["height"]}
                record["figures"].append(_place_picture(slide, path, box, item.get("crop")))
        # footer and slide number: clone the layout's own placeholders
        for placeholder in layout.placeholders:
            kind = _kind(placeholder)
            if kind == "FOOTER":
                text = footer_text or (placeholder.text_frame.text.strip()
                                       if placeholder.has_text_frame else "")
                record["footer_added"] = _clone_placeholder(slide, placeholder, text)
            elif kind == "SLIDE_NUMBER":
                record["slide_number_added"] = _clone_placeholder(
                    slide, placeholder, str(index + 1))
        if spec.get("notes"):
            try:
                slide.notes_slide.notes_text_frame.text = str(spec["notes"])
            except Exception:  # noqa: BLE001
                pass
        records.append(record)
    out_dir.mkdir(parents=True, exist_ok=True)
    deck_name = deck_cfg.get("file_name") or "deck.pptx"
    out_path = out_dir / deck_name
    prs.save(str(out_path))
    report = {"deck": deck_name, "template": template.name, "slides": len(records),
              "truncated": max(0, len(slides_plan) - max_slides),
              "fonts_used_for_fitting": fonts, "records": records}
    (out_dir / "layout_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1),
                                                encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    argv = argv or sys.argv[1:]
    if len(argv) < 4:
        print("usage: adapt_template.py <slide_plan.json> <template.pptx> <profile.json|none> "
              "<out_dir>", file=sys.stderr)
        return 2
    plan_path, template = Path(argv[0]), Path(argv[1])
    profile_path = argv[2]
    out_dir = Path(argv[3])
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    profile = {}
    if profile_path.lower() not in ("none", "-", "") and Path(profile_path).exists():
        profile = json.loads(Path(profile_path).read_text(encoding="utf-8"))
    report = build(plan, template, profile, plan_path.parent, out_dir)
    print(json.dumps({"deck": report["deck"], "slides": report["slides"],
                      "layouts": [item["layout"] for item in report["records"]],
                      "overflow_slides": [item["slide"] for item in report["records"]
                                          if item["overflow"]],
                      "truncated": report["truncated"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
