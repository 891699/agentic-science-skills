#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Edit label text on a raster figure without touching anything else.

For every edit with a bounding box: estimate the background colour around the box, paint the
old label away, then draw the new text (wrapped, fitted) in the same colour and alignment.
Pixels outside the edit boxes are not modified; the function proves it by computing the diff.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont  # type: ignore

import text_layout


def estimate_background(image: Image.Image, bbox: list[int]) -> tuple[int, int, int]:
    x, y, w, h = bbox
    width, height = image.size
    pixels = []
    for pad in (2, 3, 4):
        for cx in range(max(0, x - pad), min(width, x + w + pad)):
            for cy in (max(0, y - pad), min(height - 1, y + h + pad)):
                pixels.append(image.getpixel((cx, cy)))
        for cy in range(max(0, y - pad), min(height, y + h + pad)):
            for cx in (max(0, x - pad), min(width - 1, x + w + pad)):
                pixels.append(image.getpixel((cx, cy)))
    if not pixels:
        return (255, 255, 255)
    return Counter(pixels).most_common(1)[0][0]


def estimate_text_colour(image: Image.Image, bbox: list[int], background) -> tuple[int, int, int]:
    x, y, w, h = bbox
    width, height = image.size
    pixels = []
    for cx in range(max(0, x), min(width, x + w)):
        for cy in range(max(0, y), min(height, y + h)):
            value = image.getpixel((cx, cy))
            if abs(value[0] - background[0]) + abs(value[1] - background[1]) + \
                    abs(value[2] - background[2]) > 60:
                pixels.append(value)
    if not pixels:
        return (0, 0, 0)
    return Counter(pixels).most_common(1)[0][0]


def _draw_lines(draw, result, font, colour, bbox, anchor, valign):
    x, y, w, h = bbox
    lines = result["lines"]
    size = font.size
    spacing = result.get("line_spacing", 1.15)
    total = result.get("total") or result.get("height") or size * len(lines)
    top_ink = result.get("top_ink", 0)
    if valign == "top":
        top = y
    elif valign == "bottom":
        top = y + h - total
    else:
        top = y + (h - total) / 2
    baseline0 = top - top_ink
    for index, line in enumerate(lines):
        width = font.getlength(line)
        if anchor == "left":
            left = x
        elif anchor == "right":
            left = x + w - width
        else:
            left = x + (w - width) / 2
        baseline_y = baseline0 + index * size * spacing
        draw.text((left, baseline_y), line, font=font, fill=colour, anchor="ls")


def edit_raster(image_path: Path, edits: list[dict], language: str, font_path: str,
                out_path: Path) -> dict:
    image = Image.open(image_path).convert("RGB")
    original = image.copy()
    draw = ImageDraw.Draw(image)
    records = []
    boxes = []
    plans = []
    # phase 1: estimate colours and erase every target box before drawing anything, so
    # overlapping boxes cannot clip a label that was already drawn
    for edit in edits:
        bbox = edit.get("bbox") or []
        lines = text_layout.compose_lines(edit, language)
        record = {"id": edit.get("id"), "old": edit.get("old"), "new": edit.get("new"),
                  "language": language, "lines": lines, "bbox": bbox,
                  "object": edit.get("object")}
        if not lines:
            record.update({"status": "unresolved", "reason": "no replacement text given"})
            records.append(record)
            continue
        if len(bbox) != 4 or bbox[2] <= 0 or bbox[3] <= 0:
            record.update({"status": "unresolved", "reason": "no bounding box for the label"})
            records.append(record)
            continue
        background = estimate_background(original, bbox)
        colour = estimate_text_colour(original, bbox, background)
        if edit.get("color") and isinstance(edit["color"], (list, tuple)):
            colour = tuple(edit["color"])
        if edit.get("background") and isinstance(edit["background"], (list, tuple)):
            background = tuple(edit["background"])
        x, y, w, h = bbox
        draw.rectangle([x - 1, y - 1, x + w + 1, y + h + 1], fill=background)
        boxes.append(bbox)
        plans.append((edit, record, lines, bbox, background, colour))
    # phase 2: draw the new text
    for edit, record, lines, bbox, background, colour in plans:
        x, y, w, h = bbox
        result = text_layout.layout(lines, font_path, w, h,
                                    max_size=float(edit.get("font_size") or max(12, h * 0.8)),
                                    min_size=8.0)
        font = ImageFont.truetype(font_path, int(result["font_size"]))
        _draw_lines(draw, result, font, colour, bbox, edit.get("anchor") or "center",
                    edit.get("valign") or "center")
        record.update({"status": "edited", "font_size": result["font_size"],
                       "fit": bool(result["fits"]), "n_lines": len(result["lines"]),
                       "lines": result["lines"], "text_colour": colour,
                       "background": background, "changed_box": bbox})
        records.append(record)
    records.sort(key=lambda item: next((index for index, edit in enumerate(edits)
                                        if edit.get("id") == item.get("id")), 0))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(out_path)
    # prove nothing outside the edit boxes changed (numpy diff, masks for allowed boxes)
    import numpy as np  # type: ignore
    before = np.asarray(original)
    after = np.asarray(image)
    changed = np.any(before != after, axis=2)
    diff = int(changed.sum())
    mask = np.zeros(changed.shape, dtype=bool)
    for bx, by, bw, bh in boxes:
        mask[max(0, by - 2):by + bh + 3, max(0, bx - 2):bx + bw + 3] = True
    changed_outside = int((changed & ~mask).sum())
    return {"records": records, "changed_pixels": diff, "changed_outside_boxes": changed_outside,
            "size": {"width": image.width, "height": image.height},
            "image": out_path.name}
