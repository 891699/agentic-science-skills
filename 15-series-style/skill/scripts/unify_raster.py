#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Bring a raster figure (PNG/JPEG; PDF first page) into the series style.

A raster image cannot have its geometry restyled: the pixels are kept, every colour is mapped
to the nearest colour of the style kit (no dithering), the unified PNG is written, and the same
image is wrapped in an SVG so the series delivers the same file pair as the vector figures.
Text inside a raster figure stays raster (not editable) — reported as a limit.
"""

from __future__ import annotations

import base64
import io
from pathlib import Path

import stylekit


def _load_image(path: Path):
    from PIL import Image  # type: ignore
    if path.suffix.lower() == ".pdf":
        try:
            import pymupdf as fitz  # type: ignore
        except Exception:  # noqa: BLE001
            import fitz  # type: ignore
        document = fitz.open(str(path))
        page = document[0]
        pixmap = page.get_pixmap(dpi=300, alpha=False)
        image = Image.frombytes("RGB", [pixmap.width, pixmap.height], pixmap.samples)
        document.close()
        return image
    return Image.open(path).convert("RGBA")


def _flatten(image):
    from PIL import Image  # type: ignore
    if image.mode != "RGBA":
        return image.convert("RGB")
    background = Image.new("RGB", image.size, (255, 255, 255))
    background.paste(image, mask=image.split()[3])
    return background


def _palette_colours(style: dict) -> list[str]:
    colours: list[str] = []
    for item in list(style.get("palette") or []) + [style.get("text_color"),
                                                     style.get("edge_color"),
                                                     style.get("background")]:
        if item and str(item).startswith("#"):
            value = str(item).lstrip("#").lower()
            if len(value) == 6 and value not in colours:
                colours.append(value)
    return colours


def _quantize(image, style: dict):
    from PIL import Image  # type: ignore
    colours = _palette_colours(style)
    if not colours:
        return image, 0
    palette_list: list[int] = []
    for colour in colours:
        palette_list.extend([int(colour[index:index + 2], 16) for index in (0, 2, 4)])
    while len(palette_list) < 768:
        palette_list.extend([255, 255, 255])
    palette_img = Image.new("P", (1, 1))
    palette_img.putpalette(palette_list[:768])
    try:
        dither = Image.Dither.NONE
    except Exception:  # noqa: BLE001
        dither = 0
    quantized = image.quantize(palette=palette_img, dither=dither).convert("RGB")
    return quantized, len(colours)


def unify_raster(path: Path, out_dir: Path, style: dict, input_dir: Path) -> dict:
    """Palette-map a raster figure and wrap it in an SVG (same file pair as vector figures)."""
    mapped, palette_size = _quantize(_flatten(_load_image(path)), style)
    out_dir.mkdir(parents=True, exist_ok=True)
    png_path = out_dir / f"{path.stem}.unified.png"
    mapped.save(png_path, format="PNG", dpi=(300, 300))
    buffer = io.BytesIO()
    mapped.save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    width, height = mapped.size
    svg = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<svg xmlns="http://www.w3.org/2000/svg" '
           'xmlns:xlink="http://www.w3.org/1999/xlink" '
           f'width="{width}" height="{height}" viewBox="0 0 {width} {height}">\n'
           f'  <image x="0" y="0" width="{width}" height="{height}" '
           f'xlink:href="data:image/png;base64,{encoded}"/>\n</svg>\n')
    svg_path = out_dir / f"{path.stem}.unified.svg"
    svg_path.write_text(svg, encoding="utf-8")
    return {"figure": path.name, "svg": svg_path.name, "png": png_path.name,
            "pixels": [width, height], "palette_colours": palette_size, "tool": "Pillow",
            "note": "raster figure: colours mapped to the kit palette; geometry and text stay "
                    "raster (not vector-editable)"}
