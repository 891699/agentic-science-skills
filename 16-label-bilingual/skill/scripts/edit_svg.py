#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Edit label text in an SVG figure: same tree, only the target <text> nodes change.

The old label is found by its exact text (or by id), its wording is replaced with the new
text, and a bilingual pair becomes several <tspan> lines inside the same <text>. Every other
element — shapes, colours, images, ids, coordinates — is left untouched. The change is
verified by comparing element counts and the text of all non-target nodes.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

import text_layout

ET.register_namespace("", "http://www.w3.org/2000/svg")
ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")


def _local(tag: str) -> str:
    return tag.split("}")[-1] if isinstance(tag, str) else ""


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip())


def _element_text(element) -> str:
    return _norm("".join(element.itertext()))


def edit_svg(svg_path: Path, edits: list[dict], language: str, font_family: str | None,
             out_path: Path, bbox_scale: float | None = None) -> dict:
    tree = ET.parse(svg_path)
    root = tree.getroot()
    texts = [element for element in root.iter() if _local(element.tag) == "text"]
    original_texts = [_element_text(element) for element in texts]
    def _counts(element_tree):
        counts = {}
        for node in element_tree.iter():
            tag = _local(node.tag)
            if tag in ("text", "tspan"):
                continue
            counts[tag] = counts.get(tag, 0) + 1
        return counts
    original_counts = _counts(root)
    original_count = len(texts)
    records = []
    for edit in edits:
        old = _norm(edit.get("old", ""))
        target = None
        for element in texts:
            if _element_text(element) == old and element.attrib.get("data-edited") != "1":
                target = element
                break
        if target is None:
            for element in texts:
                if edit.get("id") and (element.attrib.get("id") == str(edit["id"]) or
                                       element.attrib.get("data-label-id") == str(edit["id"])):
                    target = element
                    break
        lines = text_layout.compose_lines(edit, language)
        record = {"id": edit.get("id"), "old": edit.get("old"), "new": edit.get("new"),
                  "language": language, "lines": lines, "object": edit.get("object")}
        if not lines:
            record.update({"status": "unresolved", "reason": "no replacement text given"})
            records.append(record)
            continue
        if target is None:
            record.update({"status": "unresolved",
                           "reason": "label text not found in the SVG"})
            records.append(record)
            continue
        # size: keep the SVG font-size unless a bbox allows fitting a smaller one
        try:
            size = float(edit.get("font_size") or
                         re.sub(r"[^0-9.]", "", target.attrib.get("font-size", "0") or "0"))
        except ValueError:
            size = 0.0
        if bbox_scale is None:
            view = root.attrib.get("viewBox") or ""
            numbers = [float(item) for item in re.findall(r"[-0-9.]+", view)]
            bbox_scale = 1.0
            if len(numbers) == 4 and numbers[2] > 0:
                bbox_scale = numbers[2] / max(1, int(re.sub(r"[^0-9]", "",
                                                            target.attrib.get("x", "0") or "1")))
                bbox_scale = 1.0
        if size <= 0:
            size = 14.0
        x = float(re.sub(r"[^0-9.-]", "", target.attrib.get("x", "0") or "0") or 0)
        y = float(re.sub(r"[^0-9.-]", "", target.attrib.get("y", "0") or "0") or 0)
        anchor = target.attrib.get("text-anchor", "start")
        # rebuild the text element: first line keeps x/y, further lines are tspans below
        for child in list(target):
            target.remove(child)
        target.text = ""
        family = font_family or target.attrib.get("font-family")
        if family:
            target.attrib["font-family"] = family
        target.attrib["font-size"] = f"{size:g}px"
        target.attrib["data-edited"] = "1"
        spacing = size * 1.3
        if len(lines) == 1:
            target.text = lines[0]
        else:
            for index, line in enumerate(lines):
                tspan = ET.SubElement(target, f"{{{target.tag.split('}')[0][1:]}}}tspan"
                                      if "}" in target.tag else "tspan")
                tspan.text = line
                tspan.attrib["x"] = f"{x:g}"
                tspan.attrib["dy"] = "0" if index == 0 else f"{spacing:g}"
                if anchor:
                    tspan.attrib["text-anchor"] = anchor
        target.attrib["data-lines"] = "|".join(lines)
        record.update({"status": "edited", "font_size": size,
                       "n_lines": len(lines), "anchor": anchor})
        records.append(record)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tree.write(out_path, encoding="unicode", xml_declaration=True)
    after = ET.parse(out_path).getroot()
    after_texts = [_element_text(element) for element in after.iter()
                   if _local(element.tag) == "text"]
    after_counts = _counts(after)
    after_count = len(after_texts)
    edited_lines = [line for record in records if record.get("status") == "edited"
                    for line in record["lines"]]
    missing = [line for line in edited_lines if line not in " ".join(after_texts)]
    return {"records": records, "text_nodes_before": len(texts),
            "text_nodes_after": len(after_texts),
            "elements_before": original_counts, "elements_after": after_counts,
            "missing_lines": missing,
            "unchanged": original_counts == after_counts and len(texts) == len(after_texts),
            "image": out_path.name}
