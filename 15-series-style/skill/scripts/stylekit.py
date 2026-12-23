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


def find_reference_files(input_dir: Path, case: dict | None = None) -> list[Path]:
    """Reference figures that define the target style (not figures to restyle)."""
    candidates: list[Path] = []
    for path in sorted(input_dir.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in (".svg", ".png", ".jpg", ".jpeg",
                                                            ".pdf"):
            continue
        relative = path.relative_to(input_dir)
        parts = [part.lower() for part in relative.parts]
        name = path.name.lower()
        if any("reference" in part or "参考" in part for part in parts) or \
                "reference" in name or "参考" in name:
            candidates.append(path)
    if isinstance(case, dict):
        for key in ("reference", "reference_figure", "reference_figures", "style_reference",
                    "style_reference_files"):
            value = case.get(key)
            values = value if isinstance(value, list) else [value]
            for item in values:
                if not isinstance(item, str) or not item:
                    continue
                path = input_dir / item
                if path.exists() and path.is_file():
                    candidates.append(path)
                else:
                    candidates.extend(list(input_dir.rglob(Path(item).name))[:1])
    found: list[Path] = []
    seen: set[str] = set()
    for path in candidates:
        key = str(path.resolve())
        if key in seen:
            continue
        seen.add(key)
        found.append(path)
    return found


def _infer_colours_from_image(path: Path):
    from PIL import Image  # type: ignore
    image = Image.open(path).convert("RGB")
    image.thumbnail((400, 400))
    counts = image.getcolors(maxcolors=1 << 20) or []
    colours = []
    for count, (red, green, blue) in counts:
        if min(red, green, blue) >= 245:
            continue  # white background
        colours.append((count, "#%02x%02x%02x" % (red, green, blue)))
    return colours


def infer_style_from_reference(input_dir: Path, case: dict | None,
                               style: dict) -> tuple[dict, dict]:
    """Fill palette/font/size/stroke values from documented reference figures.

    Explicit style requirements always win: a value is inferred only when the loaded style has
    no explicit source for it separately. The provenance is recorded under style['inferred'].
    """
    from collections import Counter
    references = find_reference_files(input_dir, case)
    if not references:
        return style, {}
    colours: Counter = Counter()
    fonts: Counter = Counter()
    sizes: Counter = Counter()
    strokes: Counter = Counter()
    names: list[str] = []
    for path in references:
        names.append(path.name)
        suffix = path.suffix.lower()
        try:
            if suffix == ".svg":
                text = path.read_text(encoding="utf-8", errors="replace")
                colours.update(match.lower() for match in HEX_RE.findall(text))
                for value in re.findall(r'font-family=["\']([^"\']+)["\']', text):
                    fonts[value.split(",")[0].strip()] += 1
                for value in re.findall(r'font-size=["\']?([\d.]+)', text):
                    try:
                        sizes[float(value)] += 1
                    except ValueError:
                        continue
                for value in re.findall(r'stroke-width=["\']?([\d.]+)', text):
                    try:
                        strokes[float(value)] += 1
                    except ValueError:
                        continue
            elif suffix in (".png", ".jpg", ".jpeg"):
                for count, colour in _infer_colours_from_image(path):
                    colours[colour] += count
        except Exception:  # noqa: BLE001
            continue
    explicit = str(style.get("source") or "")
    inferred: dict = {"from": names}
    palette: list[str] = []
    for colour in [item for item, _ in colours.most_common(128)]:
        if colour in ("#ffffff", "#000000"):
            continue
        red, green, blue = (int(colour[index:index + 2], 16) for index in (1, 3, 5))
        if max(red, green, blue) - min(red, green, blue) <= 12 and \
                (min(red, green, blue) <= 40 or min(red, green, blue) >= 230):
            continue
        if normalise_hex(colour) is None or colour in palette:
            continue
        palette.append(normalise_hex(colour))
        if len(palette) >= 8:
            break
    if ":palette" not in explicit and len(palette) >= 2:
        style["palette"] = palette
        inferred["palette"] = palette
    font_candidates = [name for name, _ in fonts.most_common(3) if name]
    if ":font" not in explicit and font_candidates:
        style["font_family"] = (font_candidates[:2] +
                                [item for item in style.get("font_family") or []
                                 if item not in font_candidates][:1])
        inferred["font_family"] = style["font_family"]
    if ":font" not in explicit and len(sizes) >= 2:
        ordered = sorted(sizes)
        if len(ordered) >= 3:
            mapping = {"small": ordered[0], "tick": ordered[1], "label": ordered[-2],
                       "title": ordered[-1]}
        else:
            mapping = {"small": ordered[0], "tick": ordered[0], "label": ordered[-1],
                       "title": ordered[-1]}
        style["font_sizes"] = {key: float(value) for key, value in mapping.items()}
        inferred["font_sizes"] = style["font_sizes"]
    if ":strokes" not in explicit and strokes:
        ordered = sorted(strokes)
        style["stroke_widths"] = {"thin": float(ordered[0]),
                                  "normal": float(ordered[len(ordered) // 2]),
                                  "thick": float(ordered[-1])}
        inferred["stroke_widths"] = style["stroke_widths"]
    if any(key in inferred for key in ("palette", "font_family", "font_sizes", "stroke_widths")):
        style["source"] = (explicit + ", reference:" + ",".join(names[:3])).strip(", ")
        style["inferred"] = inferred
        style = normalise_style(style)
    return style, inferred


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
