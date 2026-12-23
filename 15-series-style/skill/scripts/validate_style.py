#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Validate that a figure series is consistent and that content was preserved.

Two different questions:
* consistency — every figure uses the same style kit (font, sizes, strokes, palette);
* preservation — a restyled figure still contains exactly the same text, element counts,
  embedded images and frame as its source.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

import stylekit


def _attrs(svg_text: str) -> dict:
    root = ET.fromstring(svg_text)
    fonts: set[str] = set()
    sizes: set[float] = set()
    strokes: set[float] = set()
    colours: set[str] = set()
    for element in root.iter():
        if not isinstance(element.tag, str):
            continue
        for key in ("font-family", "font-size", "stroke-width", "fill", "stroke"):
            value = element.get(key)
            if value is None:
                continue
            if key == "font-family":
                for name in value.split(","):
                    name = name.strip().strip("'\"")
                    if name:
                        fonts.add(name)
            elif key == "font-size":
                numbers = [float(item) for item in __import__("re").findall(r"[0-9.]+", value)]
                if numbers:
                    sizes.add(round(numbers[0], 3))
            elif key == "stroke-width":
                numbers = [float(item) for item in __import__("re").findall(r"[0-9.]+", value)]
                if numbers:
                    strokes.add(round(numbers[0], 3))
            elif key in ("fill", "stroke"):
                colour = stylekit.normalise_hex(value)
                if colour:
                    colours.add(colour)
    return {"fonts": sorted(fonts), "sizes": sorted(sizes), "strokes": sorted(strokes),
            "colours": sorted(colours)}


def check_style(svg_text: str, style: dict) -> dict:
    found = _attrs(svg_text)
    allowed_colours = set(style["palette"]) | {style.get("text_color"), style.get("background"),
                                               style.get("edge_color")} - {None}
    allowed_sizes = set(style["font_sizes"].values())
    allowed_strokes = set(style["stroke_widths"].values())
    problems = []
    for font in found["fonts"]:
        if font not in style["font_family"]:
            problems.append(f"font {font!r} not in the style font stack")
    for size in found["sizes"]:
        if not any(abs(size - candidate) < 0.51 for candidate in allowed_sizes):
            problems.append(f"font size {size} not in the style sizes")
    for stroke in found["strokes"]:
        if not any(abs(stroke - candidate) < 0.051 for candidate in allowed_strokes):
            problems.append(f"stroke width {stroke} not in the style strokes")
    for colour in found["colours"]:
        if colour not in allowed_colours:
            problems.append(f"colour {colour} not in the palette")
    return {"ok": not problems, "problems": problems,
            "fonts": found["fonts"], "sizes": found["sizes"], "strokes": found["strokes"],
            "colours": found["colours"]}


def check_preserved(source_text: str, output_text: str) -> dict:
    from restyle_svg import content_summary
    source = content_summary(source_text)
    output = content_summary(output_text)
    problems = []
    if source["texts"] != output["texts"]:
        problems.append("text content changed")
    if source["counts"] != output["counts"]:
        problems.append(f"element counts changed: {source['counts']} -> {output['counts']}")
    if source["images"] != output["images"]:
        problems.append("embedded image count changed")
    if source.get("viewBox") != output.get("viewBox"):
        problems.append("viewBox changed")
    if source.get("structure_sha256") != output.get("structure_sha256"):
        problems.append("non-style attributes changed (geometry, ids or image references)")
    return {"ok": not problems, "problems": problems, "texts": len(output["texts"]),
            "elements": sum(output["counts"].values()),
            "structure_preserved": source.get("structure_sha256") ==
                                   output.get("structure_sha256")}


def series_consistency(reports: list[dict], style: dict) -> dict:
    """Cross-figure consistency: shared fonts/sizes/strokes and a common palette share."""
    fonts = set()
    sizes = set()
    strokes = set()
    colours = set()
    for report in reports:
        fonts.update(report.get("fonts") or [])
        sizes.update(report.get("sizes") or [])
        strokes.update(report.get("strokes") or [])
        colours.update(report.get("colours") or [])
    palette = set(style["palette"])
    neutrals = {style.get("text_color"), style.get("background"), style.get("edge_color")}
    colours = {colour for colour in colours if colour not in neutrals}
    used = colours & palette
    share = round(len(used) / max(1, len(colours)), 3) if colours else 1.0
    return {"ok": len(fonts) <= 1 and share >= 0.999,
            "fonts": sorted(fonts), "sizes": sorted(sizes), "strokes": sorted(strokes),
            "palette_share": share, "palette_used": sorted(used)}


def validate_pair(source_text: str, output_text: str, style: dict) -> dict:
    style_check = check_style(output_text, style)
    preserved = check_preserved(source_text, output_text)
    return {"style": style_check, "preserved": preserved,
            "ok": style_check["ok"] and preserved["ok"]}


def check_raster_style(png_path, style: dict) -> dict:
    """Palette check for a unified raster figure (colours after mapping to the kit palette)."""
    try:
        from PIL import Image  # type: ignore
    except Exception:  # noqa: BLE001
        return {"ok": None, "note": "Pillow not available"}
    try:
        image = Image.open(png_path).convert("RGB")
        colours = image.getcolors(maxcolors=1 << 22) or []
        hexes = sorted({"#%02x%02x%02x" % colour for _, colour in colours})
        allowed = set(style.get("palette") or []) | {style.get("text_color"),
                                                     style.get("background"),
                                                     style.get("edge_color")}
        allowed = {str(item).lower() for item in allowed if item}
        in_palette = [colour for colour in hexes if colour.lower() in allowed]
        share = round(len(in_palette) / max(1, len(hexes)), 3)
        return {"ok": share >= 0.99, "palette_share": share, "colour_count": len(hexes),
                "fonts": [], "sizes": [], "strokes": [],
                "colours_used": hexes[:40], "problems": [] if share >= 0.99 else
                [f"only {share:.0%} of the raster colours are in the kit palette"]}
    except Exception as error:  # noqa: BLE001
        return {"ok": False, "note": str(error)[:160], "problems": [str(error)[:160]]}
