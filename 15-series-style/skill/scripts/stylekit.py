#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The style kit: palette, fonts, sizes, strokes — one source of truth for a figure series.

A series stays consistent when every figure reads the same numbers from the same style
object instead of each figure (or each model call) inventing its own colours and fonts. The
kit loads explicit requirements from the case when they exist, otherwise extracts them from
the provided reference figures, and falls back to a documented default.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

# Okabe-Ito; the default fill cycle. Explicit requirements from a case always win.
DEFAULT_PALETTE = ["#0072B2", "#E69F00", "#009E73", "#CC79A7", "#56B4E9", "#D55E00",
                   "#F0E442", "#999999"]
DEFAULT_STYLE = {
    "palette": DEFAULT_PALETTE,
    "font_family": ["Arial", "Helvetica", "DejaVu Sans"],
    "font_sizes": {"title": 12.0, "label": 10.0, "tick": 9.0, "small": 8.0},
    "stroke_widths": {"thin": 0.8, "normal": 1.2, "thick": 2.0},
    "text_color": "#1a1a1a",
    "background": "#ffffff",
    "edge_color": "#333333",
    "line_style": "solid",
    "panel_label_size": 12.0,
    "corner_radius": 6.0,
    "icon_size": 48.0,
    "source": "default",
}

HEX_RE = re.compile(r"#[0-9a-fA-F]{6}\b")
FONT_NAMES = ("Arial", "Helvetica", "Times New Roman", "Calibri", "Verdana", "Georgia",
              "DejaVu Sans", "Liberation Sans", "Noto Sans", "Noto Sans CJK SC", "SimHei",
              "Microsoft YaHei", "PingFang SC", "Source Han Sans SC")


def normalise_hex(value: str) -> str | None:
    value = (value or "").strip()
    if re.fullmatch(r"#[0-9a-fA-F]{3}", value):
        value = "#" + "".join(ch * 2 for ch in value[1:])
    return value.lower() if re.fullmatch(r"#[0-9a-fA-F]{6}", value) else None


def parse_style_text(text: str) -> dict:
    """Pull colours, font names, sizes and stroke widths out of a prose style brief."""
    found: dict = {}
    colours = sorted({normalise_hex(m) for m in HEX_RE.findall(text)} - {None})
    if colours:
        found["palette"] = colours
    fonts = [name for name in FONT_NAMES if name.lower() in text.lower()]
    if fonts:
        found["font_family"] = fonts[:3]
    sizes = re.findall(r"(\d+(?:\.\d+)?)\s*(?:pt|px)", text)
    if sizes:
        values = sorted({float(v) for v in sizes})
        named: dict[str, float] = {}
        if len(values) >= 3:
            named = {"small": values[0], "tick": values[1], "label": values[2],
                     "title": values[-1]}
        elif len(values) == 2:
            named = {"tick": values[0], "label": values[1]}
        elif len(values) == 1:
            named = {"label": values[0]}
        if named:
            found["font_sizes"] = named
    strokes = re.findall(r"(\d+(?:\.\d+)?)\s*(?:pt|px)\s*(?:线宽|stroke|line)", text, re.I)
    if strokes:
        values = sorted({float(v) for v in strokes})
        if len(values) >= 2:
            found["stroke_widths"] = {"thin": values[0], "normal": values[1],
                                      "thick": values[-1]}
    return found


def find_style_inputs(input_dir: Path) -> list[Path]:
    out = []
    for path in sorted(input_dir.rglob("*")):
        if not path.is_file():
            continue
        name = path.name.lower()
        if path.suffix.lower() in (".json", ".yaml", ".yml") and any(
                hint in name for hint in ("style", "theme", "palette", "风格", "样式")):
            out.append(path)
        elif path.suffix.lower() in (".md", ".txt") and any(
                hint in name for hint in ("style", "风格", "样式", "要求", "requirement")):
            out.append(path)
    return out


def load_style(input_dir: Path, case: dict | None = None) -> dict:
    """Merge explicit requirements, then the case's own fields, over the default."""
    style = dict(DEFAULT_STYLE)
    style["font_family"] = list(DEFAULT_STYLE["font_family"])
    style["font_sizes"] = dict(DEFAULT_STYLE["font_sizes"])
    style["stroke_widths"] = dict(DEFAULT_STYLE["stroke_widths"])
    merged_from = ["default"]

    def apply(payload: dict, source: str) -> None:
        if not payload:
            return
        palette = payload.get("palette") or payload.get("colors") or payload.get("色彩")
        if isinstance(palette, str):
            palette = [normalise_hex(item) for item in HEX_RE.findall(palette)]
        if isinstance(palette, list):
            cleaned = [normalise_hex(item) for item in palette if isinstance(item, str)]
            cleaned = [item for item in cleaned if item]
            if cleaned:
                style["palette"] = cleaned
                merged_from.append(f"{source}:palette")
        fonts = payload.get("font_family") or payload.get("fonts") or payload.get("字体")
        if isinstance(fonts, str):
            fonts = [fonts]
        if isinstance(fonts, list) and fonts:
            style["font_family"] = [str(item) for item in fonts][:3]
            merged_from.append(f"{source}:font")
        sizes = payload.get("font_sizes") or payload.get("sizes") or payload.get("字号")
        if isinstance(sizes, dict):
            for key, value in sizes.items():
                try:
                    style["font_sizes"][key] = float(value)
                except (TypeError, ValueError):
                    continue
            merged_from.append(f"{source}:sizes")
        elif isinstance(sizes, list) and sizes:
            values = sorted(float(v) for v in sizes if str(v).replace(".", "").isdigit())
            if values:
                style["font_sizes"] = {"small": values[0], "tick": values[min(1, len(values) - 1)],
                                       "label": values[min(2, len(values) - 1)],
                                       "title": values[-1]}
                merged_from.append(f"{source}:sizes")
        strokes = payload.get("stroke_widths") or payload.get("strokes") or payload.get("线宽")
        if isinstance(strokes, dict):
            for key, value in strokes.items():
                try:
                    style["stroke_widths"][key] = float(value)
                except (TypeError, ValueError):
                    continue
            merged_from.append(f"{source}:strokes")
        for key, target in (("text_color", "text_color"), ("background", "background"),
                            ("edge_color", "edge_color")):
            value = payload.get(key)
            if isinstance(value, str) and normalise_hex(value):
                style[target] = normalise_hex(value)
                merged_from.append(f"{source}:{key}")

    for path in find_style_inputs(input_dir):
        try:
            if path.suffix.lower() in (".json",):
                payload = json.loads(path.read_text(encoding="utf-8", errors="replace"))
                if isinstance(payload, dict):
                    apply(payload, path.name)
            elif path.suffix.lower() in (".md", ".txt", ".yaml", ".yml"):
                apply(parse_style_text(path.read_text(encoding="utf-8", errors="replace")),
                      path.name)
        except Exception:  # noqa: BLE001
            continue
    if case:
        for key in ("style", "style_spec", "requirements"):
            value = case.get(key)
            if isinstance(value, dict):
                apply(value, f"case.json:{key}")
    style["source"] = ", ".join(merged_from)
    return normalise_style(style)


def normalise_style(style: dict) -> dict:
    style["palette"] = [normalise_hex(c) or c for c in style.get("palette") or DEFAULT_PALETTE]
    sizes = style.get("font_sizes") or {}
    style["font_sizes"] = {str(k): float(v) for k, v in sizes.items()}
    strokes = style.get("stroke_widths") or {}
    style["stroke_widths"] = {str(k): float(v) for k, v in strokes.items()}
    return style


def nearest_palette_colour(colour: str, palette: list[str]) -> str:
    value = normalise_hex(colour)
    if not value:
        return palette[0]
    r, g, b = (int(value[i:i + 2], 16) for i in (1, 3, 5))
    best, best_distance = palette[0], None
    for candidate in palette:
        cr, cg, cb = (int(candidate[i:i + 2], 16) for i in (1, 3, 5))
        distance = (r - cr) ** 2 + (g - cg) ** 2 + (b - cb) ** 2
        if best_distance is None or distance < best_distance:
            best, best_distance = candidate, distance
    return best


def nearest_size(value: float, sizes: dict[str, float]) -> float:
    if not sizes:
        return value
    return min(sizes.values(), key=lambda candidate: abs(candidate - value))


def nearest_stroke(value: float, strokes: dict[str, float]) -> float:
    if not strokes:
        return value
    return min(strokes.values(), key=lambda candidate: abs(candidate - value))
