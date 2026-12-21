#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Adapt slide content into a target template: layouts, placeholders, size ladder, figures.

Usage:
    python adapt_template.py <slide_plan.json> <template.pptx> <profile.json|none> <out_dir>

Content (title, bullets, notes, figures, tables) comes from slide_plan.json; every visual
property — slide size, layouts, placeholders, theme fonts and colours — comes from the
template. Decisions recorded in layout_report.json:

* role → layout mapping (title/section/content) and the fallbacks when a placeholder is
  missing (a text box inside the safe area, marked `fallback`);
* Latin/East-Asian font pairing: theme fonts are used when installed; a missing font is
  replaced by an installed fallback (marked `font_resolution`) and set explicitly on runs so
  the renderer does not silently substitute a different face;
* font-size ladder for title (40→20 pt) and body (28→16 pt) measured with the resolved fonts
  (mixed CJK/Latin text is measured character by character with the ea / latin face);
* overflow policy: when body text still does not fit at the floor size the bullets are split
  onto a continuation slide (same layout, title "… (cont.)"); a single bullet that cannot fit
  at the floor is reported as overflow, not hidden;
* figures keep their aspect ratio inside the content area; multi-figure slides split the
  area; optional captions are placed under the picture with increasing labels, and
  `figure_numbers` is collected for a numbering audit;
* tables (plan `table`) are written into the content area (or the table placeholder) with a
  fitted font ladder;
* footer / slide-number placeholders of the layout are cloned into every slide (10 pt);
* notes are written to the notes page.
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
TABLE_SIZES = [18, 16, 14, 12, 11, 10]
INSET_PT = 7.2
LATIN_FALLBACKS = ["Arial", "Helvetica", "Liberation Sans", "DejaVu Sans"]
CJK_FALLBACKS = ["Noto Sans CJK SC", "Noto Sans SC", "Source Han Sans SC", "Microsoft YaHei",
                 "SimHei", "WenQuanYi Zen Hei", "WenQuanYi Micro Hei", "Arial Unicode MS",
                 "DejaVu Sans"]


def _kind(shape) -> str:
    kind = shape.placeholder_format.type
    name = getattr(kind, "name", None)
    if name:
        return str(name)
    return str(kind).split(" (")[0].split(".")[-1]


def _is_cjk(char: str) -> bool:
    code = ord(char)
    return (0x4E00 <= code <= 0x9FFF or 0x3400 <= code <= 0x4DBF or 0x3000 <= code <= 0x303F
            or 0xFF00 <= code <= 0xFFEF or 0x3040 <= code <= 0x30FF or 0xAC00 <= code <= 0xD7AF)


def _available_fonts() -> set[str]:
    names: set[str] = set()
    try:
        from matplotlib import font_manager  # type: ignore
        names |= {font.name for font in font_manager.fontManager.ttflist}
    except Exception:  # noqa: BLE001
        pass
    try:
        import shutil
        import subprocess
        executable = shutil.which("fc-list")
        if executable:
            out = subprocess.run([executable, ":", "family"], capture_output=True, text=True,
                                 timeout=30).stdout
            for line in out.splitlines():
                names.add(line.split(",")[0].strip())
    except Exception:  # noqa: BLE001
        pass
    # scan common font directories for CJK-capable faces that the font manager may miss
    try:
        from matplotlib import font_manager  # type: ignore
        import os
        patterns = ("noto", "cjk", "yahei", "msyh", "simhei", "simsun", "wqy", "sourcehan",
                    "source han", "droid", "pingfang", "heiti", "songti", "kaiti", "fang",
                    "ming", "gothic")
        dirs = [os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"),
                "/usr/share/fonts", "/usr/local/share/fonts", os.path.expanduser("~/.fonts"),
                "/System/Library/Fonts", "/Library/Fonts"]
        for directory in dirs:
            if not os.path.isdir(directory):
                continue
            for root, _dirs, files in os.walk(directory):
                for name in files[:4000]:
                    if not name.lower().endswith((".ttf", ".ttc", ".otf")):
                        continue
                    if not any(pattern in name.lower() for pattern in patterns):
                        continue
                    try:
                        family = font_manager.FontProperties(
                            fname=os.path.join(root, name)).get_name()
                        if family:
                            names.add(family)
                    except Exception:  # noqa: BLE001
                        continue
    except Exception:  # noqa: BLE001
        pass
    return names


def _font_file(name: str | None) -> str | None:
    if not name:
        return None
    try:
        from matplotlib import font_manager  # type: ignore
        try:
            path = font_manager.findfont(font_manager.FontProperties(family=name),
                                         fallback_to_default=False)
            if path and Path(path).exists():
                return path
        except Exception:  # noqa: BLE001
            pass
        for font in font_manager.fontManager.ttflist:
            if font.name.lower() == name.lower():
                return font.fname
        return font_manager.findfont(font_manager.FontProperties())
    except Exception:  # noqa: BLE001
        return None


def resolve_fonts(profile: dict) -> dict:
    available = _available_fonts()
    theme = profile.get("theme") or {}
    major = theme.get("major") or {}
    minor = theme.get("minor") or {}
    latin_req = major.get("latin") or minor.get("latin") or ""
    ea_req = major.get("ea") or minor.get("ea") or ""
    resolution = {"latin": None, "ea": None}

    def pick(requested: str, fallbacks: list[str]) -> tuple[str, bool]:
        if requested and requested in available:
            return requested, True
        for candidate in fallbacks:
            if candidate in available:
                return candidate, False
        return (requested or fallbacks[-1]), False

    latin_name, latin_from_theme = pick(latin_req, LATIN_FALLBACKS)
    ea_name, ea_from_theme = pick(ea_req, CJK_FALLBACKS)
    resolution["latin"] = {"requested": latin_req or None, "resolved": latin_name,
                           "available": latin_name in available,
                           "requested_installed": (latin_req in available) if latin_req
                           else None, "file": _font_file(latin_name)}
    resolution["ea"] = {"requested": ea_req or None, "resolved": ea_name,
                        "available": ea_name in available,
                        "requested_installed": (ea_req in available) if ea_req else None,
                        "file": _font_file(ea_name)}
    resolution["cjk_available"] = ea_name in available
    resolution["ea"]["usable"] = ea_name in available
    return resolution


def _tokenize(text: str):
    tokens = []
    current = ""
    for char in text:
        if _is_cjk(char) or char in "，。；：、！？（）【】《》“”‘’,.;:!?()[]":
            if current:
                tokens.append((current, False))
                current = ""
            tokens.append((char, True))
        else:
            current += char
    if current:
        tokens.append((current, False))
    return tokens


def _wrap_lines(lines: list[str], latin_path: str | None, ea_path: str | None, size: float,
                width_pt: float) -> int:
    from PIL import ImageFont  # type: ignore
    if not latin_path and not ea_path:
        return sum(max(1, int(len(line) / max(20, width_pt / (size * 0.55)))) for line in lines)
    try:
        latin_font = ImageFont.truetype(latin_path, max(6, int(round(size)))) if latin_path \
            else None
        ea_font = ImageFont.truetype(ea_path, max(6, int(round(size)))) if ea_path else None
    except Exception:  # noqa: BLE001
        return len(lines)
    total = 0
    for line in lines:
        if not line.strip():
            total += 1
            continue
        tokens = _tokenize(line)
        if not tokens:
            total += 1
            continue
        row = 0
        count = 1
        for token, is_ea in tokens:
            font = ea_font if (is_ea and ea_font) else (latin_font or ea_font)
            if font is None:
                continue
            try:
                width = font.getlength(token)
            except Exception:  # noqa: BLE001
                width = size * 0.55 * max(1, len(token))
            if row + width <= width_pt or row == 0:
                row += width
            else:
                count += 1
                row = width
        total += count
    return total


def fit_size(texts: list[str], fonts: dict, width_in: float, height_in: float,
             sizes: list[float]) -> dict:
    width_pt = max(20.0, width_in * 72.0 - 2 * INSET_PT)
    height_pt = max(10.0, height_in * 72.0 - 10.0)
    latin = (fonts.get("latin") or {}).get("file")
    ea = (fonts.get("ea") or {}).get("file")
    best = None
    for size in sizes:
        lines = _wrap_lines(texts, latin, ea, size, width_pt)
        required = lines * size * 1.25
        best = {"font_pt": size, "est_lines": lines, "required_pt": round(required, 1),
                "height_pt": round(height_pt, 1), "fits": required <= height_pt}
        if best["fits"]:
            return best
    return best or {"font_pt": sizes[-1], "fits": False}


def _apply_fonts_to_runs(text_frame, fonts: dict, force: bool) -> None:
    """Set explicit latin / east-asian faces when the theme face is missing on this machine,
    and always give CJK runs a usable East-Asian face when one is available."""
    from pptx.oxml.ns import qn  # type: ignore
    latin_name = (fonts.get("latin") or {}).get("resolved")
    ea_name = (fonts.get("ea") or {}).get("resolved")
    latin_ok = (fonts.get("latin") or {}).get("requested_installed")
    ea_ok = (fonts.get("ea") or {}).get("requested_installed")
    ea_usable = bool((fonts.get("ea") or {}).get("usable", False))
    set_latin = force or (latin_ok is False)
    set_ea = (force or (ea_ok is False)) and ea_usable

    def _put_ea(run_element, name: str) -> None:
        from lxml import etree
        r_pr = run_element.get_or_add_rPr()
        ea_element = r_pr.find(qn("a:ea"))
        if ea_element is None:
            ea_element = etree.SubElement(r_pr, qn("a:ea"))
        ea_element.set("typeface", name)

    for paragraph in text_frame.paragraphs:
        for run in paragraph.runs:
            if set_latin and latin_name:
                run.font.name = latin_name
            if set_ea and ea_name:
                _put_ea(run._r, ea_name)
            elif ea_usable and ea_name and any(_is_cjk(char) for char in (run.text or "")):
                _put_ea(run._r, ea_name)


def _set_bullet(paragraph, level: int = 0) -> None:
    from lxml import etree
    from pptx.oxml.ns import qn  # type: ignore
    p_pr = paragraph._p.get_or_add_pPr()
    p_pr.set("marL", str(342900 + level * 285750))
    p_pr.set("indent", str(-285750))
    for tag in ("a:buNone", "a:buChar", "a:buAutoNum"):
        existing = p_pr.find(qn(tag))
        if existing is not None:
            p_pr.remove(existing)
    bullet = etree.SubElement(p_pr, qn("a:buChar"))
    bullet.set("char", "•")


def _set_paragraph_style(text_frame, sizes: list[float], fonts: dict, *, bullets: bool,
                         align=None, color_hex: str | None = None) -> None:
    from pptx.util import Pt  # type: ignore
    for index, paragraph in enumerate(text_frame.paragraphs):
        if bullets and paragraph.text.strip():
            _set_bullet(paragraph, int(paragraph.level or 0))
        if align is not None:
            paragraph.alignment = align
    _apply_fonts_to_runs(text_frame, fonts, force=False)
    for paragraph in text_frame.paragraphs:
        for run in paragraph.runs:
            if color_hex:
                from pptx.dml.color import RGBColor  # type: ignore
                try:
                    run.font.color.rgb = RGBColor.from_string(color_hex.lstrip("#").upper())
                except Exception:  # noqa: BLE001
                    pass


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
    for name in roles.get(role, []):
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


def _safe_area(prs) -> dict:
    width = prs.slide_width / EMU_PER_INCH
    height = prs.slide_height / EMU_PER_INCH
    return {"left": 0.5, "top": 1.35, "width": width - 1.0, "height": height - 1.85}


def _content_rect(slide, prs, layout_name: str, profile: dict) -> dict:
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
    return dict(_safe_area(prs), source="fallback_safe_area")


def _add_textbox(slide, box: dict, text_items, fonts: dict, sizes: list[float],
                 bullets: bool, align=None, color_hex: str | None = None):
    from pptx.util import Inches, Pt  # type: ignore
    shape = slide.shapes.add_textbox(Inches(box["left"]), Inches(box["top"]),
                                     Inches(box["width"]), Inches(box["height"]))
    text_frame = shape.text_frame
    text_frame.word_wrap = True
    text_frame.margin_left = Pt(7)
    text_frame.margin_right = Pt(7)
    text_frame.margin_top = Pt(4)
    text_frame.margin_bottom = Pt(4)
    texts = []
    first = True
    for item in text_items:
        if isinstance(item, str):
            text, level = item, 0
        else:
            text, level = item.get("text", ""), int(item.get("level", 0))
        paragraph = text_frame.paragraphs[0] if first else text_frame.add_paragraph()
        first = False
        paragraph.text = str(text)
        paragraph.level = level
        texts.append(str(text))
    fit = fit_size(texts, fonts, box["width"], box["height"], sizes)
    for paragraph in text_frame.paragraphs:
        paragraph.font.size = Pt(fit["font_pt"])
    _set_paragraph_style(text_frame, sizes, fonts, bullets=bullets, align=align,
                         color_hex=color_hex)
    return shape, fit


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


def _caption_box(slide, box: dict, text: str, fonts: dict, color_hex: str | None) -> dict:
    from pptx.enum.text import PP_ALIGN  # type: ignore
    from pptx.util import Pt  # type: ignore
    height = 0.34
    top = box["top"] + box["height"] - height if box.get("height") else box.get("top", 0)
    shape, fit = _add_textbox(slide, {"left": box["left"], "top": top, "width": box["width"],
                                      "height": height}, [text], fonts, [11, 10, 9], False,
                              align=PP_ALIGN.CENTER, color_hex=color_hex)
    return {"shape": shape.name, "text": text, "font_pt": fit.get("font_pt"),
            "top_in": round(top, 2)}


def _add_table(slide, box: dict, table_spec: dict, fonts: dict, theme_colours: dict) -> dict:
    from pptx.util import Inches, Pt  # type: ignore
    columns = [str(item) for item in (table_spec.get("columns") or [])]
    rows = table_spec.get("rows") or []
    if not columns:
        return {"error": "table has no columns"}
    n_cols = len(columns)
    n_rows = len(rows) + 1
    height = Inches(box["height"])
    shape = slide.shapes.add_table(n_rows, n_cols, Inches(box["left"]), Inches(box["top"]),
                                   Inches(box["width"]), height)
    table = shape.table
    texts = [columns] + [["" if cell is None else str(cell) for cell in row] for row in rows]
    max_len = max((len(cell) for row in texts for cell in row) or [1])
    size = 12.0
    for candidate in TABLE_SIZES:
        if candidate <= 12 + 2 and candidate * n_rows * 1.18 <= box["height"] * 72:
            size = candidate
            break
    if n_rows > 8 or max_len > 30:
        size = min(size, 11.0)
    for r_index, row in enumerate(texts):
        for c_index, value in enumerate(row):
            cell = table.cell(r_index, c_index)
            cell.text = value
            for paragraph in cell.text_frame.paragraphs:
                for run in paragraph.runs:
                    run.font.size = Pt(size)
                if r_index == 0:
                    run = paragraph.runs[0] if paragraph.runs else None
                    if run is not None:
                        run.font.bold = True
            _apply_fonts_to_runs(cell.text_frame, fonts, force=False)
    try:
        table.first_row = True
    except Exception:  # noqa: BLE001
        pass
    return {"rows": n_rows, "cols": n_cols, "font_pt": size,
            "left_in": round(box["left"], 2), "top_in": round(box["top"], 2),
            "width_in": round(box["width"], 2), "height_in": round(box["height"], 2)}


def build(plan: dict, template: Path, profile: dict, base_dir: Path, out_dir: Path) -> dict:
    from pptx import Presentation  # type: ignore
    from pptx.enum.text import PP_ALIGN  # type: ignore
    from pptx.util import Pt  # type: ignore

    prs = Presentation(str(template))
    fonts = resolve_fonts(profile)
    theme_colours = (profile.get("theme") or {}).get("colours") or {}
    text_colour = (theme_colours.get("dk1") or "#000000").lstrip("#")
    deck_cfg = plan.get("deck") or {}
    footer_text = deck_cfg.get("footer") or ""
    slides_plan = plan.get("slides") or []
    max_slides = int(deck_cfg.get("max_slides") or len(slides_plan) or 12)
    records = []
    effective_slides = []
    figure_numbers: list[str] = []

    def make_slide(spec: dict, role: str, layout, page_number: int):
        layout_name = layout.name
        types = _placeholder_types(profile, layout_name)
        slide = prs.slides.add_slide(layout)
        record = {"slide": page_number, "role": role, "layout": layout_name,
                  "layout_placeholders": sorted(types), "figures": [], "tables": [],
                  "overflow": False, "fallbacks": []}
        title_text = str(spec.get("title") or "")
        title_shape = slide.shapes.title
        if title_shape is not None:
            title_shape.text_frame.clear()
            title_shape.text_frame.word_wrap = True
            title_shape.text_frame.text = title_text
            box = {"width": title_shape.width / EMU_PER_INCH,
                   "height": title_shape.height / EMU_PER_INCH}
            fit = fit_size([title_text], fonts, box["width"], box["height"], TITLE_SIZES)
            for paragraph in title_shape.text_frame.paragraphs:
                paragraph.font.size = Pt(fit["font_pt"])
            _apply_fonts_to_runs(title_shape.text_frame, fonts, force=False)
            record["title"] = {"text_len": len(title_text), **fit}
            record["overflow"] = record["overflow"] or not fit["fits"]
        else:
            box = {"left": 0.4, "top": 0.25, "width": prs.slide_width / EMU_PER_INCH - 0.8,
                   "height": 0.95}
            _, fit = _add_textbox(slide, box, [title_text], fonts, TITLE_SIZES, False,
                                  align=PP_ALIGN.LEFT, color_hex=text_colour)
            record["fallbacks"].append({"placeholder": "title", "kind": "textbox",
                                        "box": box, "font_pt": fit.get("font_pt")})
            record["title"] = {"text_len": len(title_text), **fit}
            record["overflow"] = record["overflow"] or not fit["fits"]
        return slide, record, types

    def place_figures(slide, record, figure_box: dict, figures: list[dict]) -> None:
        from pptx.enum.text import PP_ALIGN  # type: ignore
        if not figures or not figure_box:
            return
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
            caption = item.get("caption")
            label = item.get("label")
            if label:
                figure_numbers.append(str(label))
            if caption or label:
                box["height"] = max(0.8, box["height"] - 0.36)
            try:
                placed = _place_picture(slide, path, box, item.get("crop"))
            except Exception as error:  # noqa: BLE001
                record["figures"].append({"file": path.name, "error": str(error)[:200]})
                continue
            if caption or label:
                text = f"{label}. {caption}" if label and caption else str(label or caption)
                placed["caption"] = _caption_box(slide, box, text, fonts, text_colour)
            record["figures"].append(placed)

    def fill_body(slide, record, spec: dict, role: str, layout, holders, page_number: int,
                  fonts_local, figures_present: bool, layout_name: str):
        """Write bullets (placeholder or fallback text box); return box info for figures."""
        subtitle = spec.get("subtitle")
        if subtitle and role == "title" and holders:
            holder = holders[0]
            holder.text_frame.text = str(subtitle)
            for paragraph in holder.text_frame.paragraphs:
                paragraph.font.size = Pt(20)
            _apply_fonts_to_runs(holder.text_frame, fonts_local, force=False)
            record["subtitle"] = True
            holders = holders[1:]
        elif subtitle:
            box = {"left": 0.5, "top": 2.2, "width": prs.slide_width / EMU_PER_INCH - 1.0,
                   "height": 0.9}
            _, fit = _add_textbox(slide, box, [subtitle], fonts_local, [24, 20, 18], False,
                                  align=PP_ALIGN.CENTER, color_hex=text_colour)
            record["fallbacks"].append({"placeholder": "subtitle", "kind": "textbox",
                                        "box": box, "font_pt": fit.get("font_pt")})
            record["subtitle"] = True
        bullets = spec.get("bullets") or []
        has_side = bool(figures_present or spec.get("table"))
        body_holder = None
        body_box = None
        figure_box = None
        if bullets and holders:
            holder = holders[0]
            body_holder = holder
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
            if has_side:
                keep_height = holder.height
                holder.width = int(holder.width * 0.46)
                holder.height = keep_height
                box["width"] = holder.width / EMU_PER_INCH
            fit = fit_size(texts, fonts_local, box["width"], box["height"], BODY_SIZES)
            for paragraph in holder.text_frame.paragraphs:
                paragraph.font.size = Pt(fit["font_pt"])
            _set_paragraph_style(holder.text_frame, BODY_SIZES, fonts_local, bullets=True)
            record["body"] = {"bullets": len(bullets), **fit}
            record["overflow"] = record["overflow"] or not fit["fits"]
            holder_left = holder.left / EMU_PER_INCH
            holder_top = holder.top / EMU_PER_INCH
            holder_w = holder.width / EMU_PER_INCH
            holder_h = holder.height / EMU_PER_INCH
            body_box = {"width": holder_w, "height": holder_h}
            if has_side:
                full_left = content_before["left"]
                full_width = content_before["width"]
                figure_box = {"left": holder_left + holder_w + 0.1, "top": holder_top,
                              "width": max(0.5, full_left + full_width -
                                           (holder_left + holder_w + 0.1)),
                              "height": holder_h}
        elif bullets:
            box = _safe_area(prs)
            if has_side:
                text_box = {"left": box["left"], "top": box["top"],
                            "width": box["width"] * 0.52, "height": box["height"]}
                figure_box = {"left": box["left"] + box["width"] * 0.54, "top": box["top"],
                              "width": box["width"] * 0.46, "height": box["height"]}
            else:
                text_box = {"left": box["left"], "top": box["top"], "width": box["width"],
                            "height": box["height"]}
            _, fit = _add_textbox(slide, text_box, bullets, fonts_local, BODY_SIZES, True,
                                  align=PP_ALIGN.LEFT, color_hex=text_colour)
            record["fallbacks"].append({"placeholder": "body", "kind": "textbox",
                                        "box": text_box, "font_pt": fit.get("font_pt")})
            record["body"] = {"bullets": len(bullets), **fit}
            record["overflow"] = record["overflow"] or not fit["fits"]
            body_box = {"width": text_box["width"], "height": text_box["height"]}
        else:
            record["body"] = None
            if has_side:
                figure_box = _content_rect(slide, prs, layout_name, profile)
        return figure_box, (record.get("body") or {}), len(bullets), body_holder, body_box

    worklist = []
    for spec in slides_plan[:max_slides]:
        role = (spec.get("role") or "").lower()
        if not role:
            if not worklist:
                role = "title"
            elif (spec.get("layout") or "").lower().find("section") >= 0:
                role = "section"
            else:
                role = "content"
        worklist.append({"spec": spec, "role": role, "continuation": False})
    built = 0
    while worklist and built < max_slides:
        work = worklist.pop(0)
        spec = work["spec"]
        role = work["role"]
        layout = pick_layout(prs, profile, role)
        wanted = spec.get("layout")
        if wanted:
            for candidate in prs.slide_layouts:
                if candidate.name.strip().lower() == str(wanted).strip().lower():
                    layout = candidate
                    break
        layout_name = layout.name
        page_number = built + 1
        slide, record, types = make_slide(spec, role, layout, page_number)
        holders = [shape for shape in slide.placeholders
                   if shape != slide.shapes.title and
                   _kind(shape) in ("BODY", "OBJECT", "SUBTITLE", "TEXT")]
        figures = []
        for item in (spec.get("figures") or []):
            if isinstance(item, dict):
                figures.append(item)
        if isinstance(spec.get("figure"), dict):
            figures.insert(0, spec["figure"])
        figure_box, fit, bullet_count, body_holder, body_box = fill_body(
            slide, record, spec, role, layout, holders, page_number, fonts, bool(figures),
            layout_name)
        # overflow policy: split the bullets onto a continuation slide instead of shrinking
        # below the floor
        if (record.get("body") and not (record.get("body") or {}).get("fits", True)
                and bullet_count > 1 and body_box):
            bullets = spec.get("bullets") or []
            keep = 0
            for count in range(bullet_count - 1, 0, -1):
                candidate = bullets[:count]
                texts = [item if isinstance(item, str) else str(item.get("text", ""))
                         for item in candidate]
                probe = fit_size(texts, fonts, body_box["width"], body_box["height"],
                                 [BODY_SIZES[-1]])
                if probe.get("fits"):
                    keep = count
                    break
            if keep > 0:
                sld_list = prs.slides._sldIdLst
                last = list(sld_list)[-1]
                r_id = last.get(
                    "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
                prs.part.drop_rel(r_id)
                sld_list.remove(last)
                first_spec = dict(spec, bullets=bullets[:keep])
                worklist.insert(0, {"spec": first_spec, "role": role,
                                    "continuation": bool(spec.get("_continuation"))})
                worklist.insert(1, {"spec": {"title": str(spec.get("title") or "") + " (cont.)",
                                             "role": role,
                                             "bullets": bullets[keep:],
                                             "notes": spec.get("notes") or "",
                                             "evidence": spec.get("evidence") or []},
                                    "role": role, "continuation": True})
                continue
        place_figures(slide, record, figure_box, figures)
        table_spec = spec.get("table")
        if isinstance(table_spec, dict) and table_spec.get("columns"):
            table_box = figure_box if figure_box else _content_rect(slide, prs, layout_name,
                                                                    profile)
            table_box = dict(table_box)
            if table_spec.get("caption") or table_spec.get("label"):
                table_box["height"] = max(0.8, table_box.get("height", 2.0) - 0.36)
            try:
                record["tables"].append(_add_table(slide, table_box, table_spec, fonts,
                                                   theme_colours))
                if table_spec.get("caption") or table_spec.get("label"):
                    text = (f"{table_spec.get('label')}. {table_spec.get('caption')}"
                            if table_spec.get("label") and table_spec.get("caption")
                            else str(table_spec.get("label") or table_spec.get("caption")))
                    record["table_caption"] = _caption_box(slide, table_box, text, fonts,
                                                           text_colour)
            except Exception as error:  # noqa: BLE001
                record["tables"].append({"error": str(error)[:200]})
        for placeholder in layout.placeholders:
            kind = _kind(placeholder)
            if kind == "FOOTER":
                text = footer_text or (placeholder.text_frame.text.strip()
                                       if placeholder.has_text_frame else "")
                record["footer_added"] = _clone_placeholder(slide, placeholder, text)
            elif kind == "SLIDE_NUMBER":
                record["slide_number_added"] = _clone_placeholder(slide, placeholder,
                                                                  str(page_number))
        if spec.get("notes"):
            try:
                slide.notes_slide.notes_text_frame.text = str(spec["notes"])
            except Exception:  # noqa: BLE001
                pass
        records.append(record)
        effective_spec = dict(spec)
        if work.get("partial") or work.get("continuation"):
            effective_spec["_continuation"] = True
        effective_slides.append(effective_spec)
        built += 1
    out_dir.mkdir(parents=True, exist_ok=True)
    deck_name = deck_cfg.get("file_name") or "deck.pptx"
    out_path = out_dir / deck_name
    prs.save(str(out_path))
    effective = {"deck": dict(deck_cfg, max_slides=max_slides), "slides": effective_slides}
    (out_dir / "slide_plan.effective.json").write_text(
        json.dumps(effective, ensure_ascii=False, indent=1), encoding="utf-8")
    report = {"deck": deck_name, "template": template.name, "slides": len(records),
              "truncated": max(0, len(slides_plan) - max_slides),
              "font_resolution": fonts, "figure_numbers": figure_numbers,
              "theme_colours": theme_colours, "records": records}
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
