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
        elif char == " ":
            current += char
            tokens.append((current, False))
            current = ""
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


def _overlap(a: dict, b: dict) -> float:
    left = max(a["left"], b["left"])
    top = max(a["top"], b["top"])
    right = min(a["left"] + a["width"], b["left"] + b["width"])
    bottom = min(a["top"] + a["height"], b["top"] + b["height"])
    return max(0.0, right - left) * max(0.0, bottom - top)


def _reserved_rects(prs, layout) -> list[dict]:
    """Decoration shapes on the layout and its master (logo, band, rule) that are not
    placeholders; background-sized shapes are ignored."""
    rects: list[dict] = []
    seen: set[tuple] = set()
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
            if width <= 0 or height <= 0:
                continue
            if width * height >= 0.6 * slide_w * slide_h:
                continue
            key = (round(left, 2), round(top, 2), round(width, 2), round(height, 2))
            if key in seen:
                continue
            seen.add(key)
            rects.append({"name": str(shape.name), "left": round(left, 2),
                          "top": round(top, 2), "width": round(width, 2),
                          "height": round(height, 2)})
    return rects


def _safe_area(prs, reserved: list[dict] | None = None) -> dict:
    """A content box that stays clear of layout/master decorations."""
    width = prs.slide_width / EMU_PER_INCH
    height = prs.slide_height / EMU_PER_INCH
    area = {"left": 0.5, "top": 1.35, "width": width - 1.0, "height": height - 1.85}
    for rect in reserved or []:
        if rect["width"] >= 0.5 * width:
            if rect["top"] < 0.35 * height:
                area["top"] = max(area["top"], rect["top"] + rect["height"] + 0.08)
                area["height"] = height - 0.5 - area["top"]
            elif rect["top"] + rect["height"] > 0.85 * height:
                area["height"] = min(area["height"], rect["top"] - area["top"] - 0.08)
        elif rect["height"] >= 0.5 * height:
            if rect["left"] < 0.25 * width:
                new_left = rect["left"] + rect["width"] + 0.08
                area["width"] = max(0.5, area["left"] + area["width"] - new_left)
                area["left"] = new_left
            elif rect["left"] + rect["width"] > 0.75 * width:
                area["width"] = min(area["width"],
                                    max(0.5, rect["left"] - area["left"] - 0.08))
    area["width"] = max(1.0, area["width"])
    area["height"] = max(1.0, area["height"])
    return area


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


def _place_picture(slide, path: Path, box: dict, crop=None, fit: str = "contain") -> dict:
    from pptx.util import Inches  # type: ignore
    meta = {"file": path.name, "fit": fit}
    if str(fit).lower() == "cover":
        picture = slide.shapes.add_picture(str(path), Inches(box["left"]), Inches(box["top"]),
                                           width=Inches(box["width"]),
                                           height=Inches(box["height"]))
        image_w, image_h = picture.image.size
        source_ratio = image_w / image_h if image_h else 1.0
        box_ratio = box["width"] / box["height"]
        crop_meta = {}
        if isinstance(crop, (list, tuple)) and len(crop) == 4:
            picture.crop_left, picture.crop_top = float(crop[0]), float(crop[1])
            picture.crop_right = float(1.0 - crop[2])
            picture.crop_bottom = float(1.0 - crop[3])
            crop_meta = {"crop": list(crop)}
        elif source_ratio > box_ratio:
            excess = 1.0 - box_ratio / source_ratio
            picture.crop_left = excess / 2
            picture.crop_right = excess / 2
            crop_meta = {"crop_left": round(excess / 2, 4), "crop_right": round(excess / 2, 4)}
        else:
            excess = 1.0 - source_ratio / box_ratio
            picture.crop_top = excess / 2
            picture.crop_bottom = excess / 2
            crop_meta = {"crop_top": round(excess / 2, 4), "crop_bottom": round(excess / 2, 4)}
        visible_w = image_w * (1.0 - picture.crop_left - picture.crop_right)
        visible_h = image_h * (1.0 - picture.crop_top - picture.crop_bottom)
        visible_ratio = visible_w / visible_h if visible_h else None
        meta.update({"left_in": round(box["left"], 2), "top_in": round(box["top"], 2),
                     "width_in": round(box["width"], 2), "height_in": round(box["height"], 2),
                     "source_aspect": round(source_ratio, 4),
                     "visible_aspect": round(visible_ratio, 4) if visible_ratio else None,
                     "placed_aspect": round(box_ratio, 4),
                     "cropped": crop_meta,
                     "aspect_preserved": bool(visible_ratio and
                                              abs(visible_ratio - box_ratio) < 0.02)})
        return meta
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
    meta.update({"left_in": round(picture.left / EMU_PER_INCH, 2),
                 "top_in": round(picture.top / EMU_PER_INCH, 2),
                 "width_in": round(picture.width / EMU_PER_INCH, 2),
                 "height_in": round(picture.height / EMU_PER_INCH, 2),
                 "source_aspect": round(source_ratio, 4),
                 "placed_aspect": round(placed_ratio, 4),
                 "aspect_preserved": abs(source_ratio - placed_ratio) < 0.02})
    return meta


def _caption_height(text: str) -> float:
    """Caption boxes get two lines when the caption is long enough to wrap."""
    return 0.52 if len(str(text or "")) > 48 else 0.34


def _caption_box(slide, box: dict, text: str, fonts: dict, color_hex: str | None) -> dict:
    from pptx.enum.text import PP_ALIGN  # type: ignore
    from pptx.util import Pt  # type: ignore
    height = _caption_height(text)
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


CHART_TYPES = {"bar": "COLUMN_CLUSTERED", "column": "COLUMN_CLUSTERED",
               "bar_horizontal": "BAR_CLUSTERED", "line": "LINE_MARKERS", "pie": "PIE",
               "doughnut": "DOUGHNUT", "scatter": "XY_SCATTER"}


def _add_chart(slide, box: dict, chart_spec: dict, fonts: dict, theme_colours: dict) -> dict:
    """A native PowerPoint chart (editable, theme-coloured) from plan data."""
    from pptx.chart.data import CategoryChartData, XyChartData  # type: ignore
    from pptx.dml.color import RGBColor  # type: ignore
    from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION  # type: ignore
    from pptx.util import Inches, Pt  # type: ignore

    chart_type = str(chart_spec.get("type") or "bar").lower()
    kind = CHART_TYPES.get(chart_type, "COLUMN_CLUSTERED")
    series = chart_spec.get("series") or []
    if kind == "XY_SCATTER":
        if len(series) == 1 and "x" not in (series[0] or {}) and chart_spec.get("x"):
            series = [{"name": series[0].get("name") or "series",
                       "x": chart_spec.get("x"),
                       "values": series[0].get("values") or []}]
        data = XyChartData()
        for item in series:
            item = item or {}
            add = data.add_series(str(item.get("name") or "series"))
            xs = item.get("x") or chart_spec.get("x") or []
            ys = item.get("values") or item.get("y") or []
            for x_value, y_value in zip(xs, ys):
                add.add_data_point(float(x_value), float(y_value))
        chart_type_enum = XL_CHART_TYPE.XY_SCATTER
    else:
        data = CategoryChartData()
        data.categories = [str(item) for item in (chart_spec.get("categories") or [])]
        for item in series:
            item = item or {}
            data.add_series(str(item.get("name") or "series"),
                            [float(value) for value in (item.get("values") or [])])
        chart_type_enum = getattr(XL_CHART_TYPE, kind)

    shape = slide.shapes.add_chart(chart_type_enum, Inches(box["left"]), Inches(box["top"]),
                                   Inches(box["width"]), Inches(box["height"]), data)
    chart = shape.chart
    base_font = float(chart_spec.get("font_pt") or 10)
    chart.font.size = Pt(base_font)
    title = chart_spec.get("title")
    if title:
        chart.has_title = True
        chart.chart_title.text_frame.text = str(title)
    else:
        chart.has_title = False
    legend = chart_spec.get("legend")
    if legend is None:
        legend = len(series) > 1 or kind in ("PIE", "DOUGHNUT")
    chart.has_legend = bool(legend)
    if chart.has_legend:
        try:
            chart.legend.include_in_layout = False
            chart.legend.position = XL_LEGEND_POSITION.BOTTOM
            chart.legend.font.size = Pt(max(8.0, base_font - 1))
        except Exception:  # noqa: BLE001
            pass
    if kind not in ("PIE", "DOUGHNUT"):
        try:
            if chart_spec.get("x_title"):
                chart.category_axis.has_title = True
                chart.category_axis.axis_title.text_frame.text = str(chart_spec["x_title"])
                chart.category_axis.axis_title.text_frame.paragraphs[0].font.size =                     Pt(max(8.0, base_font - 1))
            if chart_spec.get("y_title"):
                chart.value_axis.has_title = True
                chart.value_axis.axis_title.text_frame.text = str(chart_spec["y_title"])
                chart.value_axis.axis_title.text_frame.paragraphs[0].font.size =                     Pt(max(8.0, base_font - 1))
            chart.category_axis.tick_labels.font.size = Pt(max(8.0, base_font - 1))
            chart.value_axis.tick_labels.font.size = Pt(max(8.0, base_font - 1))
        except Exception:  # noqa: BLE001
            pass
    accents = [str(theme_colours.get(f"accent{index}")).lstrip("#")
               for index in range(1, 7) if theme_colours.get(f"accent{index}")]
    try:
        plot = chart.plots[0]
        if chart_spec.get("data_labels"):
            plot.has_data_labels = True
            labels = plot.data_labels
            labels.font.size = Pt(max(8.0, base_font - 1))
            if chart_spec.get("number_format"):
                labels.number_format = str(chart_spec["number_format"])
                labels.number_format_is_linked = False
        if chart_spec.get("gap_width"):
            plot.gap_width = int(chart_spec["gap_width"])
    except Exception:  # noqa: BLE001
        pass
    for index, serie in enumerate(chart.series):
        colour = accents[index % len(accents)] if accents else None
        if not colour:
            continue
        try:
            if kind in ("PIE", "DOUGHNUT"):
                for point_index, point in enumerate(serie.points):
                    point_colour = accents[point_index % len(accents)]
                    point.format.fill.solid()
                    point.format.fill.fore_color.rgb = RGBColor.from_string(point_colour)
            else:
                serie.format.fill.solid()
                serie.format.fill.fore_color.rgb = RGBColor.from_string(colour)
                if kind in ("LINE_MARKERS",):
                    serie.format.line.color.rgb = RGBColor.from_string(colour)
        except Exception:  # noqa: BLE001
            continue
    return {"type": chart_type, "series": len(series),
            "categories": len(chart_spec.get("categories") or []),
            "title": title, "font_pt": base_font,
            "theme_colours_used": accents[:len(series)] if accents else [],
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
    chart_numbers: list[str] = []

    def make_slide(spec: dict, role: str, layout, page_number: int):
        layout_name = layout.name
        types = _placeholder_types(profile, layout_name)
        reserved = _reserved_rects(prs, layout)
        slide = prs.slides.add_slide(layout)
        record = {"slide": page_number, "role": role, "layout": layout_name,
                  "layout_placeholders": sorted(types), "figures": [], "tables": [],
                  "charts": [], "decorations": [item["name"] for item in reserved],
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
            area = _safe_area(prs, reserved)
            box = {"left": 0.4, "top": max(0.25, area["top"] - 1.0),
                   "width": prs.slide_width / EMU_PER_INCH - 0.8, "height": 0.95}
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
            caption_text = (f"{label}. {caption}" if label and caption
                            else str(label or caption or ""))
            if caption or label:
                box["height"] = max(0.8, box["height"] - _caption_height(caption_text) - 0.02)
            try:
                placed = _place_picture(slide, path, box, item.get("crop"),
                                        str(item.get("fit") or "contain"))
            except Exception as error:  # noqa: BLE001
                record["figures"].append({"file": path.name, "error": str(error)[:200]})
                continue
            if caption or label:
                placed["caption"] = _caption_box(slide, box, caption_text, fonts, text_colour)
            record["figures"].append(placed)

    def fill_body(slide, record, spec: dict, role: str, layout, holders, page_number: int,
                  fonts_local, figures_present: bool, layout_name: str):
        """Write bullets (placeholder or fallback text box); return box info for figures."""
        reserved = _reserved_rects(prs, layout)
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
            area = _safe_area(prs, reserved)
            box = {"left": 0.5, "top": max(2.2, area["top"]),
                   "width": prs.slide_width / EMU_PER_INCH - 1.0,
                   "height": min(0.9, max(0.4, area["height"] - 0.3))}
            _, fit = _add_textbox(slide, box, [subtitle], fonts_local, [24, 20, 18], False,
                                  align=PP_ALIGN.CENTER, color_hex=text_colour)
            record["fallbacks"].append({"placeholder": "subtitle", "kind": "textbox",
                                        "box": box, "font_pt": fit.get("font_pt")})
            record["subtitle"] = True
        bullets = spec.get("bullets") or []
        has_side = bool(figures_present or spec.get("table") or spec.get("chart"))
        body_holder = None
        body_box = None
        figure_box = None
        columns = spec.get("columns")
        content_holders = [holder for holder in holders
                           if _kind(holder) in ("BODY", "OBJECT", "TEXT")]
        if columns and content_holders and not has_side:
            column_records = []
            total_bullets = 0
            for column_index, bullet_list in enumerate(list(columns)[:2]):
                if not bullet_list:
                    continue
                if column_index >= len(content_holders):
                    record["fallbacks"].append(
                        {"placeholder": f"column{column_index + 1}", "kind": "skipped",
                         "reason": "the layout has fewer than two content placeholders"})
                    continue
                holder = content_holders[column_index]
                holder.text_frame.word_wrap = True
                holder.text_frame.clear()
                texts = []
                first = True
                for item in bullet_list:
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
                fit = fit_size(texts, fonts_local, box["width"], box["height"], BODY_SIZES)
                for paragraph in holder.text_frame.paragraphs:
                    paragraph.font.size = Pt(fit["font_pt"])
                _set_paragraph_style(holder.text_frame, BODY_SIZES, fonts_local, bullets=True)
                record["overflow"] = record["overflow"] or not fit["fits"]
                column_records.append({"column": column_index + 1,
                                       "bullets": len(bullet_list), **fit})
                total_bullets += len(bullet_list)
            record["columns"] = column_records
            record["body"] = {"bullets": total_bullets, "columns": len(column_records),
                              "fits": all(item.get("fits") for item in column_records)
                              if column_records else True}
            return None, record["body"], 0, None, None
        if columns:
            record["fallbacks"].append(
                {"placeholder": "columns", "kind": "merged",
                 "reason": "side content or a single content placeholder: columns merged"})
            merged = []
            for bullet_list in list(columns)[:2]:
                merged.extend(bullet_list or [])
            if not bullets:
                bullets = merged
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
            box = _safe_area(prs, reserved)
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
        elif spec.get("columns"):
            for candidate in prs.slide_layouts:
                content_count = 0
                for shape in candidate.placeholders:
                    try:
                        if _kind(shape) in ("BODY", "OBJECT", "TEXT"):
                            content_count += 1
                    except Exception:  # noqa: BLE001
                        continue
                if content_count >= 2 and "title" in candidate.name.lower():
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
        table_spec = spec.get("table")
        chart_spec = spec.get("chart")
        has_table = isinstance(table_spec, dict) and bool(table_spec.get("columns"))
        has_chart = isinstance(chart_spec, dict) and bool(chart_spec.get("series")
                                                          or chart_spec.get("categories"))
        figure_side_box = figure_box
        chart_side_box = None
        if has_chart and figure_box:
            if figures:
                half = (figure_box["width"] - 0.12) / 2
                figure_side_box = dict(figure_box, width=half)
                chart_side_box = dict(figure_box, left=figure_box["left"] + half + 0.12,
                                      width=half)
            else:
                chart_side_box = dict(figure_box)
        place_figures(slide, record, figure_side_box, figures)
        if has_table or has_chart:
            if chart_side_box is not None:
                side_box = dict(chart_side_box)
            elif figure_box:
                side_box = dict(figure_box)
            else:
                side_box = dict(_content_rect(slide, prs, layout_name, profile))
            table_box = dict(side_box)
            chart_box = dict(side_box)
            if has_table and has_chart:
                half = (side_box["width"] - 0.12) / 2
                table_box = dict(side_box, width=half)
                chart_box = dict(side_box, left=side_box["left"] + half + 0.12, width=half)
            if has_table:
                table_caption = (f"{table_spec.get('label')}. {table_spec.get('caption')}"
                                 if table_spec.get("label") and table_spec.get("caption")
                                 else str(table_spec.get("label") or table_spec.get("caption")
                                          or ""))
                if table_caption:
                    table_box["height"] = max(0.8, table_box.get("height", 2.0) -
                                              _caption_height(table_caption) - 0.02)
                try:
                    record["tables"].append(_add_table(slide, table_box, table_spec, fonts,
                                                       theme_colours))
                    if table_caption:
                        record["table_caption"] = _caption_box(slide, table_box, table_caption,
                                                               fonts, text_colour)
                except Exception as error:  # noqa: BLE001
                    record["tables"].append({"error": str(error)[:200]})
            if has_chart:
                label = chart_spec.get("label")
                if label:
                    chart_numbers.append(str(label))
                chart_caption = (f"{chart_spec.get('label')}. {chart_spec.get('caption')}"
                                 if chart_spec.get("label") and chart_spec.get("caption")
                                 else str(chart_spec.get("label") or chart_spec.get("caption")
                                          or ""))
                if chart_caption:
                    chart_box["height"] = max(1.0, chart_box.get("height", 2.6) -
                                              _caption_height(chart_caption) - 0.02)
                try:
                    record["charts"].append(_add_chart(slide, chart_box, chart_spec, fonts,
                                                       theme_colours))
                    if chart_caption:
                        record["chart_caption"] = _caption_box(slide, chart_box, chart_caption,
                                                               fonts, text_colour)
                except Exception as error:  # noqa: BLE001
                    record["charts"].append({"error": str(error)[:200]})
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
              "chart_numbers": chart_numbers,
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
