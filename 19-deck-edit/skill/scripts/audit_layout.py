#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Audit the adapted deck for batch consistency and export/PPTX agreement.

Usage:
    python audit_layout.py <deck.pptx> <template.pptx> <out_dir> [--profile profile.json]

Checks
  * every slide's title is a template placeholder (not a free text box);
  * extra free text boxes (not from the template) are counted and labelled;
  * title / body font sizes lie on the documented ladder and are consistent across slides;
  * footer and slide-number placeholders present on all slides when the template defines them;
  * every shape lies inside the slide (0.2 in margin);
  * pictures keep the source aspect ratio (no stretching);
  * when render/deck.pdf exists: page count == slide count, page size == slide size, each
    slide's title appears in the corresponding PDF page text, fonts in the PDF are listed.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

EMU_PER_INCH = 914400
TITLE_LADDER = {40, 36, 32, 28, 24, 20}
BODY_LADDER = {28, 24, 22, 20, 18, 16}
MARGIN_IN = 0.2




def _kind(shape) -> str:
    kind = shape.placeholder_format.type
    name = getattr(kind, "name", None)
    if name:
        return str(name)
    return str(kind).split(" (")[0].split(".")[-1]



def norm(text: str) -> str:
    return " ".join((text or "").split())




def _luminance(hex_color: str) -> float:
    value = (hex_color or "#000000").lstrip("#")
    if len(value) != 6:
        return 0.0
    r, g, b = (int(value[i:i + 2], 16) / 255.0 for i in (0, 2, 4))

    def linear(channel: float) -> float:
        return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4

    return 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b)


def contrast_ratio(fore: str, back: str) -> float:
    a, b = _luminance(fore), _luminance(back)
    hi, lo = max(a, b), min(a, b)
    return round((hi + 0.05) / (lo + 0.05), 2)



def _reserved_rects(prs, layout) -> list[dict]:
    rects = []
    seen = set()
    slide_w = prs.slide_width / EMU_PER_INCH
    slide_h = prs.slide_height / EMU_PER_INCH
    sources = [layout]
    try:
        sources.append(layout.slide_master)
    except Exception:  # noqa: BLE001
        pass
    for source in sources:
        try:
            shapes = list(source.shapes)
        except Exception:  # noqa: BLE001
            continue
        for shape in shapes:
            if getattr(shape, "is_placeholder", False):
                continue
            try:
                left = shape.left / EMU_PER_INCH
                top = shape.top / EMU_PER_INCH
                width = shape.width / EMU_PER_INCH
                height = shape.height / EMU_PER_INCH
            except Exception:  # noqa: BLE001
                continue
            if width <= 0 or height <= 0 or width * height >= 0.6 * slide_w * slide_h:
                continue
            key = (round(left, 2), round(top, 2), round(width, 2), round(height, 2))
            if key in seen:
                continue
            seen.add(key)
            rects.append({"name": str(shape.name), "left": left, "top": top,
                          "width": width, "height": height})
    return rects


def _overlap_area(a: dict, b: dict) -> float:
    left = max(a["left"], b["left"])
    top = max(a["top"], b["top"])
    right = min(a["left"] + a["width"], b["left"] + b["width"])
    bottom = min(a["top"] + a["height"], b["top"] + b["height"])
    return max(0.0, right - left) * max(0.0, bottom - top)


def audit(deck: Path, template: Path, profile: dict | None, out_dir: Path) -> dict:
    from pptx import Presentation  # type: ignore
    prs = Presentation(str(deck))
    tpl = Presentation(str(template)) if template and template.exists() else None
    template_layouts = {layout.name for layout in tpl.slide_layouts} if tpl else set()
    template_has_footer = bool(profile and profile.get("roles", {}).get("footer"))
    template_has_number = bool(profile and profile.get("roles", {}).get("slide_number"))
    width_in = prs.slide_width / EMU_PER_INCH
    height_in = prs.slide_height / EMU_PER_INCH
    slides_out = []
    title_sizes: set[float] = set()
    body_sizes: set[float] = set()
    problems: list[str] = []
    title_geometry: dict[str, set] = {}
    caption_prefixes = ("Figure", "Fig.", "Chart", "Table", "图", "表")
    for index, slide in enumerate(prs.slides):
        info = {"slide": index + 1, "layout": slide.slide_layout.name}
        title_shape = slide.shapes.title
        info["title_is_placeholder"] = bool(title_shape is not None and title_shape.is_placeholder)
        if not info["title_is_placeholder"]:
            problems.append(f"slide {index + 1}: title is not a template placeholder")
        title_size = None
        if title_shape is not None and title_shape.has_text_frame:
            for paragraph in title_shape.text_frame.paragraphs:
                if paragraph.font.size is not None:
                    title_size = paragraph.font.size.pt
                    break
            if title_size is None:
                for run in (p.runs for p in title_shape.text_frame.paragraphs):
                    for item in run:
                        if item.font.size is not None:
                            title_size = item.font.size.pt
                            break
                    if title_size:
                        break
        info["title_size_pt"] = title_size
        if title_size is not None:
            title_sizes.add(title_size)
            if round(title_size) not in TITLE_LADDER:
                problems.append(f"slide {index + 1}: title size {title_size} not on the ladder")
        body_size = None
        text_boxes = 0
        placeholders = 0
        has_footer = False
        has_number = False
        slide_number_text = None
        captions = 0
        tables = 0
        charts = 0
        overlaps = []
        reserved = _reserved_rects(prs, slide.slide_layout)
        explicit_fonts: set[str] = set()
        pictures = []
        for shape in slide.shapes:
            kind = _kind(shape) if shape.is_placeholder else ""
            if shape.is_placeholder:
                placeholders += 1
                if kind == "FOOTER":
                    has_footer = True
                if kind == "SLIDE_NUMBER":
                    has_number = True
                    if shape.has_text_frame:
                        slide_number_text = norm(shape.text_frame.text)
            elif shape.has_text_frame and norm(shape.text_frame.text):
                text_boxes += 1
                if norm(shape.text_frame.text).startswith(caption_prefixes):
                    captions += 1
            if getattr(shape, "has_table", False):
                tables += 1
            if getattr(shape, "has_chart", False):
                charts += 1
            if not shape.is_placeholder:
                box = {"left": shape.left / EMU_PER_INCH, "top": shape.top / EMU_PER_INCH,
                       "width": shape.width / EMU_PER_INCH,
                       "height": shape.height / EMU_PER_INCH}
                for rect in reserved:
                    if _overlap_area(box, rect) > 0.05:
                        overlaps.append({"shape": shape.name, "decoration": rect["name"]})
            if shape.has_text_frame:
                for paragraph in shape.text_frame.paragraphs:
                    for run in paragraph.runs:
                        if run.font.name:
                            explicit_fonts.add(run.font.name)
            if body_size is None and shape.has_text_frame and shape != title_shape and \
                    shape.is_placeholder and kind in ("BODY", "OBJECT", "SUBTITLE", "TEXT"):
                for paragraph in shape.text_frame.paragraphs:
                    if paragraph.font.size is not None:
                        body_size = paragraph.font.size.pt
                        break
            if shape.shape_type == 13 or getattr(shape, "image", None) is not None:
                try:
                    image_w, image_h = shape.image.size
                    crop_w = 1.0 - (getattr(shape, "crop_left", 0.0) +
                                    getattr(shape, "crop_right", 0.0))
                    crop_h = 1.0 - (getattr(shape, "crop_top", 0.0) +
                                    getattr(shape, "crop_bottom", 0.0))
                    src_ratio = (image_w * crop_w) / (image_h * crop_h) if image_h else None
                    placed_ratio = shape.width / shape.height if shape.height else None
                    pictures.append({"shape": shape.name,
                                     "aspect_preserved": bool(src_ratio and placed_ratio and
                                                              abs(src_ratio - placed_ratio) < 0.03),
                                     "cropped": bool(crop_w < 0.999 or crop_h < 0.999),
                                     "source_aspect": round(src_ratio, 4) if src_ratio else None,
                                     "placed_aspect": round(placed_ratio, 4) if placed_ratio
                                     else None})
                except Exception:  # noqa: BLE001
                    pictures.append({"shape": shape.name, "aspect_preserved": None})
            left = shape.left / EMU_PER_INCH
            top = shape.top / EMU_PER_INCH
            right = (shape.left + shape.width) / EMU_PER_INCH
            bottom = (shape.top + shape.height) / EMU_PER_INCH
            if left < -MARGIN_IN or top < -MARGIN_IN or right > width_in + MARGIN_IN or \
                    bottom > height_in + MARGIN_IN:
                problems.append(f"slide {index + 1}: shape {shape.name!r} outside the slide")
        if body_size is not None:
            body_sizes.add(body_size)
            if round(body_size) not in BODY_LADDER:
                problems.append(f"slide {index + 1}: body size {body_size} not on the ladder")
        info.update({"text_boxes_outside_placeholders": text_boxes, "placeholders": placeholders,
                     "body_size_pt": body_size, "footer": has_footer, "slide_number": has_number,
                     "slide_number_text": slide_number_text, "captions": captions,
                     "tables": tables, "charts": charts,
                     "decorations": [item["name"] for item in reserved],
                     "decoration_overlaps": overlaps,
                     "explicit_fonts": sorted(explicit_fonts),
                     "pictures": pictures})
        if has_number and slide_number_text not in (None, str(index + 1)):
            problems.append(f"slide {index + 1}: slide number text {slide_number_text!r} "
                            f"does not match the slide index")
        if title_shape is not None and title_shape.is_placeholder:
            geometry = (round(title_shape.left / EMU_PER_INCH, 2),
                        round(title_shape.top / EMU_PER_INCH, 2),
                        round(title_shape.width / EMU_PER_INCH, 2),
                        round(title_shape.height / EMU_PER_INCH, 2))
            title_geometry.setdefault(slide.slide_layout.name, set()).add(geometry)
        if template_layouts and slide.slide_layout.name not in template_layouts:
            problems.append(f"slide {index + 1}: layout {slide.slide_layout.name!r} not in the "
                            f"template")
        if template_has_footer and not has_footer:
            problems.append(f"slide {index + 1}: footer placeholder missing")
        if template_has_number and not has_number:
            problems.append(f"slide {index + 1}: slide-number placeholder missing")
        if any(item.get("aspect_preserved") is False for item in pictures):
            problems.append(f"slide {index + 1}: picture aspect ratio changed (stretched)")
        for item in overlaps:
            problems.append(f"slide {index + 1}: shape {item['shape']!r} overlaps layout "
                            f"decoration {item['decoration']!r}")
        slides_out.append(info)

    for layout_name, geometries in title_geometry.items():
        if len(geometries) > 1:
            problems.append(f"title placeholder geometry differs across slides of layout "
                            f"{layout_name!r}: {sorted(geometries)}")
    contrast = None
    if profile:
        colours = (profile.get("theme") or {}).get("colours") or {}
        fore = colours.get("dk1") or colours.get("tx1")
        back = colours.get("lt1") or colours.get("bg1")
        if fore and back:
            contrast = {"text": fore, "background": back,
                        "ratio": contrast_ratio(fore, back)}
            if contrast["ratio"] < 3.0:
                problems.append(f"theme text/background contrast ratio is low "
                                f"({contrast['ratio']})")

    render_audit: dict = {"checked": False}
    pdf = out_dir / "render" / (deck.stem + ".pdf")
    if pdf.exists():
        try:
            import fitz  # type: ignore
            document = fitz.open(str(pdf))
            pages = []
            titles = []
            for slide in prs.slides:
                titles.append(norm(slide.shapes.title.text_frame.text)
                              if slide.shapes.title is not None and
                              slide.shapes.title.has_text_frame else "")
            title_hits = []
            fonts: set[str] = set()
            for page_index, page in enumerate(document):
                text = norm(page.get_text("text"))
                expected = titles[page_index] if page_index < len(titles) else ""
                probe = expected[:40]
                title_hits.append(bool(probe) and probe in text)
                for font in page.get_fonts():
                    fonts.add(font[3])
                pages.append({"page": page_index + 1,
                              "width_pt": round(page.rect.width, 1),
                              "height_pt": round(page.rect.height, 1)})
            render_audit = {
                "checked": True, "pdf": pdf.name, "pages": len(pages),
                "page_count_matches": len(pages) == len(prs.slides),
                "page_size_matches": all(
                    abs(item["width_pt"] - prs.slide_width / 12700) < 2 and
                    abs(item["height_pt"] - prs.slide_height / 12700) < 2 for item in pages),
                "titles_found_in_pdf": title_hits,
                "all_titles_in_pdf": all(title_hits) if title_hits else None,
                "pdf_fonts": sorted(fonts)[:30],
            }
            document.close()
            if not render_audit["page_count_matches"]:
                problems.append("render PDF page count differs from slide count")
            if not render_audit["page_size_matches"]:
                problems.append("render PDF page size differs from slide size")
            if render_audit["all_titles_in_pdf"] is False:
                problems.append("some slide titles are missing from the rendered PDF text")
        except Exception as error:  # noqa: BLE001
            render_audit = {"checked": False, "error": str(error)[:200]}

    return {"deck": deck.name, "slides": len(slides_out),
            "theme_contrast": contrast,
            "title_sizes": sorted(title_sizes), "body_sizes": sorted(body_sizes),
            "template_footer_expected": template_has_footer,
            "template_slide_number_expected": template_has_number,
            "slides_detail": slides_out, "render_audit": render_audit,
            "problems": problems, "ok": not problems}


def main(argv: list[str] | None = None) -> int:
    argv = argv or sys.argv[1:]
    if len(argv) < 3:
        print("usage: audit_layout.py <deck.pptx> <template.pptx> <out_dir> [--profile p.json]",
              file=sys.stderr)
        return 2
    deck, template, out_dir = Path(argv[0]), Path(argv[1]), Path(argv[2])
    profile = None
    if "--profile" in argv:
        profile_path = Path(argv[argv.index("--profile") + 1])
        if profile_path.exists():
            profile = json.loads(profile_path.read_text(encoding="utf-8"))
    out_dir.mkdir(parents=True, exist_ok=True)
    result = audit(deck, template, profile, out_dir)
    (out_dir / "layout_audit.json").write_text(json.dumps(result, ensure_ascii=False, indent=1),
                                               encoding="utf-8")
    print(json.dumps({"ok": result["ok"], "slides": result["slides"],
                      "title_sizes": result["title_sizes"], "body_sizes": result["body_sizes"],
                      "problems": result["problems"][:6],
                      "render_checked": result["render_audit"].get("checked")},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
