#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Text layout for corrected labels: language version, wrapping, font size, overflow.

The target box is what the label had (or slightly more for a bilingual version). The layout
picks the largest size from the size ladder that fits the box after wrapping, so a long label
or a bilingual pair wraps instead of spilling over the figure.
"""

from __future__ import annotations

import os
from pathlib import Path

CJK_RANGES = ((0x4E00, 0x9FFF), (0x3400, 0x4DBF), (0x3000, 0x303F), (0xFF00, 0xFFEF),
              (0x2000, 0x2BFF), (0x3040, 0x30FF), (0xAC00, 0xD7AF))
FONT_CANDIDATES = {
    "cjk": ["NotoSansCJK-Regular.ttc", "NotoSansSC-Regular.otf", "NotoSansSC-Regular.ttf",
            "SourceHanSansSC-Regular.otf", "msyh.ttc", "msyh.ttf", "simhei.ttf", "simsun.ttc",
            "wqy-zenhei.ttc", "wqy-microhei.ttc", "PingFang.ttc", "DroidSansFallbackFull.ttf"],
    "latin": ["Arial.ttf", "arial.ttf", "Helvetica.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf",
              "times.ttf", "Times New Roman.ttf", "DejaVuSerif.ttf"],
}
FONT_DIRS = ["/usr/share/fonts", "/usr/local/share/fonts", "/System/Library/Fonts",
             "/Library/Fonts", os.path.expanduser("~/.fonts"), os.path.expanduser("~/.local/share/fonts"),
             "C:/Windows/Fonts"]


def is_cjk(char: str) -> bool:
    code = ord(char)
    return any(start <= code <= end for start, end in CJK_RANGES)


def contains_cjk(text: str) -> bool:
    return any(is_cjk(char) for char in text or "")


def find_font(kind: str = "latin", preferred: list[str] | None = None) -> str | None:
    """Find an installed font file; preferred names first, then common directories."""
    names = list(preferred or []) + FONT_CANDIDATES.get(kind, [])
    for directory in FONT_DIRS:
        base = Path(directory)
        if not base.exists():
            continue
        for name in names:
            for candidate in base.rglob(name):
                if candidate.is_file():
                    return str(candidate)
    try:
        import matplotlib  # type: ignore
        path = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
        for name in names:
            candidate = path / name
            if candidate.exists():
                return str(candidate)
    except Exception:  # noqa: BLE001
        pass
    return None


def compose_lines(edit: dict, language: str) -> list[str]:
    """Lines for the requested language version: zh, en or bilingual (zh over en)."""
    zh = edit.get("zh") or ""
    en = edit.get("en") or ""
    if not zh and not en:
        # single replacement text: decide by its script
        text = edit.get("new") or ""
        if text:
            if contains_cjk(text):
                zh = text
            else:
                en = text
    if not zh and not en:
        return []
    if language == "zh":
        return [zh] if zh else ([en] if en else [])
    if language == "en":
        return [en] if en else ([zh] if zh else [])
    lines = []
    if zh:
        lines.append(zh)
    if en:
        lines.append(en)
    return lines


def wrap_line(line: str, font, max_width: float) -> list[str]:
    """Greedy wrap: CJK may break between characters, latin between words."""
    if not line:
        return [""]
    tokens = []
    buffer = ""
    for char in line:
        if is_cjk(char) or char in "，。；：、！？（）【】《》,.;:!?()[]":
            if buffer.strip():
                tokens.append(buffer)
                buffer = ""
            tokens.append(char)
        elif char == " ":
            if buffer:
                tokens.append(buffer + " ")
                buffer = ""
            else:
                tokens.append(" ")
        else:
            buffer += char
    if buffer:
        tokens.append(buffer)
    lines, current = [], ""
    for token in tokens:
        candidate = current + token
        if current and font.getlength(candidate) > max_width:
            lines.append(current.rstrip())
            current = token.lstrip() if token.strip() else ""
        else:
            current = candidate
    if current.strip():
        lines.append(current.rstrip())
    return lines or [""]


def _measure(font, lines, size, line_spacing):
    boxes = [font.getbbox(line, anchor="ls") for line in lines]
    widths = [max(box[2], font.getlength(line)) for box, line in zip(boxes, lines)]
    top_ink = min(box[1] for box in boxes) if boxes else 0
    bottom_ink = max((index * size * line_spacing + box[3]) for index, box in enumerate(boxes)) \
        if boxes else 0
    return widths, top_ink, bottom_ink, bottom_ink - top_ink


def layout(lines: list[str], font_path: str, box_w: float, box_h: float,
           max_size: float = 40.0, min_size: float = 8.0, line_spacing: float = 1.15) -> dict:
    """Largest size from the ladder whose wrapped text (ink extent) fits the box."""
    from PIL import ImageFont  # type: ignore

    sizes = []
    size = max_size
    while size >= min_size:
        sizes.append(size)
        size -= 1
    best = None
    for size in sizes:
        font = ImageFont.truetype(font_path, int(round(size)))
        wrapped: list[str] = []
        for line in lines:
            wrapped.extend(wrap_line(line, font, box_w))
        widths, top_ink, bottom_ink, total = _measure(font, wrapped, size, line_spacing)
        if max(widths or [0]) <= box_w and total <= box_h:
            best = {"font_size": size, "lines": wrapped, "widths": widths,
                    "height": total, "top_ink": top_ink, "bottom_ink": bottom_ink,
                    "total": total, "fits": True}
            break
    if best is None:
        size = min_size
        font = ImageFont.truetype(font_path, int(round(size)))
        wrapped = []
        for line in lines:
            wrapped.extend(wrap_line(line, font, box_w))
        widths, top_ink, bottom_ink, total = _measure(font, wrapped, size, line_spacing)
        best = {"font_size": size, "lines": wrapped, "widths": widths, "height": total,
                "top_ink": top_ink, "bottom_ink": bottom_ink, "total": total,
                "fits": False, "overflow": True}
    # prefer a single line per logical line when that fits at the same or a larger size
    if best and len(best["lines"]) > len(lines):
        for size in sizes:
            if size < best["font_size"]:
                break
            font = ImageFont.truetype(font_path, int(round(size)))
            widths, top_ink, bottom_ink, total = _measure(font, lines, size, line_spacing)
            if max(widths or [0]) <= box_w and total <= box_h:
                best = {"font_size": size, "lines": list(lines), "widths": widths,
                        "height": total, "top_ink": top_ink, "bottom_ink": bottom_ink,
                        "total": total, "fits": True}
                break
    best["line_spacing"] = line_spacing
    return best
