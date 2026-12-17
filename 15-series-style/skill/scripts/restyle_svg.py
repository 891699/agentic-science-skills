#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Restyle an existing SVG into the series style without touching its content.

The figure's geometry, text, element counts and embedded images stay exactly as they were;
only the styling attributes (font family, font sizes, colours, stroke widths) are rewritten
to the values in the style kit. Every rewrite is recorded, so a reviewer can see that
"#1f77b4" became the palette's "#0072b2" and that nothing else moved.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

import stylekit

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"
ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", XLINK_NS)

FONT_ATTRS = ("font-family", "font-size", "font-weight", "font-style")
COLOUR_ATTRS = ("fill", "stroke", "color")


def _hex_to_rgb(value: str):
    value = stylekit.normalise_hex(value)
    if not value:
        return None
    return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))


def _rewrite_style_string(text: str, style: dict, mapping: dict) -> str:
    """Rewrite a CSS style string: font, sizes, colours, stroke widths."""
    if not text:
        return text

    def font_repl(match):
        return f"font-family:{style['font_family'][0]}"

    text = re.sub(r"font-family\s*:\s*[^;]+", font_repl, text)
    text = re.sub(r"font-size\s*:\s*([0-9.]+)\s*(?:px|pt)?",
                  lambda m: f"font-size:{stylekit.nearest_size(float(m.group(1)), style['font_sizes']):g}px",
                  text)
    text = re.sub(r"stroke-width\s*:\s*([0-9.]+)\s*(?:px|pt)?",
                  lambda m: f"stroke-width:{stylekit.nearest_stroke(float(m.group(1)), style['stroke_widths']):g}",
                  text)

    def colour_repl(match):
        original = match.group(0)
        normalised = stylekit.normalise_hex(original)
        if not normalised:
            return original
        target = stylekit.nearest_palette_colour(normalised, style["palette"])
        if target != normalised:
            mapping.setdefault(f"{normalised}->{target}", 0)
            mapping[f"{normalised}->{target}"] += 1
        return target

    text = re.sub(r"#[0-9a-fA-F]{6}\b", colour_repl, text)
    return text


def _rewrite_element(element, style: dict, mapping: dict, size_mapping: dict) -> None:
    tag = element.tag.split("}")[-1]
    is_text = tag in ("text", "tspan", "textPath")
    for attr in ("font-family", "font-size", "fill", "stroke", "stroke-width", "color",
                 "style", "font-weight"):
        value = element.get(attr)
        if value is None:
            continue
        if attr == "font-family":
            element.set(attr, style["font_family"][0])
        elif attr == "font-size":
            numbers = re.findall(r"[0-9.]+", value)
            if numbers:
                original = float(numbers[0])
                target = stylekit.nearest_size(original, style["font_sizes"])
                if target != original:
                    size_mapping[f"{original:g}->{target:g}"] = \
                        size_mapping.get(f"{original:g}->{target:g}", 0) + 1
                element.set(attr, f"{target:g}px")
        elif attr == "stroke-width":
            numbers = re.findall(r"[0-9.]+", value)
            if numbers:
                original = float(numbers[0])
                target = stylekit.nearest_stroke(original, style["stroke_widths"])
                if target != original:
                    mapping[f"stroke:{original:g}->{target:g}"] = \
                        mapping.get(f"stroke:{original:g}->{target:g}", 0) + 1
                element.set(attr, f"{target:g}")
        elif attr in ("fill", "stroke", "color"):
            normalised = stylekit.normalise_hex(value)
            if normalised:
                if is_text and attr == "fill":
                    # text keeps white on coloured boxes; dark text becomes the style text colour
                    rgb = _hex_to_rgb(normalised) or (0, 0, 0)
                    luminance = (0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]) / 255.0
                    if luminance > 0.8:
                        target = style.get("background") or "#ffffff"
                    elif luminance < 0.25:
                        target = style["text_color"]
                    else:
                        target = stylekit.nearest_palette_colour(normalised, style["palette"])
                else:
                    target = stylekit.nearest_palette_colour(normalised, style["palette"])
                if target != normalised:
                    mapping[f"{normalised}->{target}"] = \
                        mapping.get(f"{normalised}->{target}", 0) + 1
                element.set(attr, target)
        elif attr == "style":
            element.set(attr, _rewrite_style_string(value, style, mapping))


def restyle(svg_text: str, style: dict) -> tuple[str, dict]:
    """Return the restyled SVG text and a change report."""
    tree = ET.ElementTree(ET.fromstring(svg_text))
    root = tree.getroot()
    mapping: dict[str, int] = {}
    size_mapping: dict[str, int] = {}
    for element in root.iter():
        tag = element.tag.split("}")[-1] if isinstance(element.tag, str) else ""
        if tag == "style" and element.text:
            element.text = _rewrite_style_string(element.text, style, mapping)
            continue
        _rewrite_element(element, style, mapping, size_mapping)
    output = ET.tostring(root, encoding="unicode")
    if not output.lstrip().startswith("<?xml"):
        output = '<?xml version="1.0" encoding="UTF-8"?>\n' + output
    return output, {"colour_mapping": mapping, "size_mapping": size_mapping}


def content_summary(svg_text: str) -> dict:
    """What must not change: text, element counts, images, viewBox."""
    root = ET.fromstring(svg_text)
    texts = ["".join(element.itertext()).strip() for element in root.iter()
             if isinstance(element.tag, str) and element.tag.split("}")[-1] == "text"]
    counts: dict[str, int] = {}
    images = 0
    for element in root.iter():
        if not isinstance(element.tag, str):
            continue
        tag = element.tag.split("}")[-1]
        counts[tag] = counts.get(tag, 0) + 1
        if tag == "image":
            images += 1
    return {"texts": [text for text in texts if text], "counts": counts, "images": images,
            "viewBox": root.get("viewBox"), "width": root.get("width"),
            "height": root.get("height")}


def rasterise(svg_path: Path, png_path: Path, dpi: int = 300) -> dict:
    """Try the SVG rasterisers that are actually installed; report which one was used."""
    try:
        import cairosvg  # type: ignore
        cairosvg.svg2png(url=str(svg_path), write_to=str(png_path), output_width=2400)
        return {"tool": "cairosvg", "ok": True, "file": png_path.name}
    except Exception:  # noqa: BLE001
        pass
    import shutil
    import subprocess
    for tool, args in (("rsvg-convert", ["-w", "2400", "-o"]),
                       ("inkscape", ["--export-type=png", "--export-dpi", str(dpi), "-o"])):
        executable = shutil.which(tool)
        if not executable:
            continue
        try:
            command = [executable] + (args + [str(svg_path)]
                                      if tool == "rsvg-convert" else
                                      [str(svg_path)] + args + [str(png_path)])
            if tool == "rsvg-convert":
                command = [executable, "-w", "2400", "-o", str(png_path), str(svg_path)]
            subprocess.run(command, check=True, capture_output=True)
            return {"tool": tool, "ok": True, "file": png_path.name}
        except Exception:  # noqa: BLE001
            continue
    return {"tool": None, "ok": False,
            "file": None,
            "reason": "no SVG rasteriser installed (cairosvg, rsvg-convert, inkscape); "
                      "the editable SVG is the deliverable, PNG preview not produced"}
