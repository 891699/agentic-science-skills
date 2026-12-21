#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Crop figures out of a paper PDF so slides can use the paper's own figures.

Usage:
    python extract_figures.py <paper.pdf> <out_dir> [--paper-json paper.json]

For every figure caption found in ``paper.json`` (or by regex on the PDF pages) the figure
region above the caption is located: an embedded image's bounding box when the figure is a
raster image, otherwise the band between the preceding text block and the caption (for
vector figures). The region is rendered at 300 dpi to ``figures/<label>.png`` and recorded
in ``figures.json`` with page, bbox, method and the crop file. Nothing is invented: if no
region can be located the figure is recorded as not extracted.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

CAPTION_RE = re.compile(r"^(Figure|Fig\.?|FIGURE|图)\s*(\d+[A-Za-z]?)", re.IGNORECASE)


def _label_key(label: str) -> str:
    number = re.findall(r"\d+[A-Za-z]?", label or "")
    kind = "table" if ("表" in (label or "") or "table" in (label or "").lower()) else "figure"
    return f"{kind}_{number[0] if number else '0'}"


def locate(page, caption_rect) -> dict:
    """Find the figure region above a caption: image bbox, else the band above the caption."""
    try:
        images = page.get_image_info()
    except Exception:  # noqa: BLE001
        images = []
    best = None
    for info in images:
        bbox = info.get("bbox")
        if not bbox:
            continue
        x0, y0, x1, y1 = bbox
        if y1 <= caption_rect[1] + 4 and (x1 - x0) > 40 and (y1 - y0) > 40:
            distance = caption_rect[1] - y1
            if distance < 220:
                if best is None or distance < best[0]:
                    best = (distance, (x0, y0, x1, y1))
    if best:
        x0, y0, x1, y1 = best[1]
        return {"bbox": [max(0, x0 - 2), max(0, y0 - 2), x1 + 2, y1 + 2],
                "method": "image_bbox"}
    # vector figure: use the band between the previous text block and the caption
    blocks = []
    try:
        for block in page.get_text("blocks"):
            x0, y0, x1, y1, text = block[0], block[1], block[2], block[3], block[4]
            if y1 < caption_rect[1] - 6 and text.strip():
                blocks.append((block, text))
    except Exception:  # noqa: BLE001
        blocks = []
    if blocks:
        blocks.sort(key=lambda item: item[0][3])
        last = blocks[-1][0]
        top = last[3] + 4
    else:
        top = page.rect.y0 + 40
    bottom = caption_rect[1] - 4
    if bottom - top < 30:
        return {"bbox": None, "method": "none"}
    x0 = page.rect.x0 + 36
    x1 = page.rect.x1 - 36
    band_blocks = [block for block, text in blocks
                   if block[1] >= top and block[3] <= bottom]
    if band_blocks:
        x0 = min(block[0] for block in band_blocks)
        x1 = max(block[2] for block in band_blocks)
    return {"bbox": [max(0, x0 - 2), max(0, top), x1 + 2, bottom], "method": "band"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("paper", type=Path)
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("--paper-json", type=Path, default=None)
    args = parser.parse_args(argv)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    try:
        import fitz  # type: ignore
    except Exception:  # noqa: BLE001
        import pymupdf as fitz  # type: ignore

    pdf_path = args.paper
    if pdf_path.suffix.lower() != ".pdf":
        sibling = pdf_path.with_suffix(".pdf")
        pdf_path = sibling if sibling.exists() else None
    if pdf_path is None:
        payload = {"source": args.paper.name, "figures": [], "extracted": 0,
                   "note": "no PDF available; figure images were not extracted "
                           "(a markdown/text paper has no figure regions)"}
        (args.out_dir / "figures.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps({"figures": 0, "extracted": 0, "note": payload["note"]},
                         ensure_ascii=False))
        return 0
    document = fitz.open(str(pdf_path))
    captions: list[dict] = []
    paper_json = args.paper_json or (args.out_dir / "paper.json")
    if paper_json.exists():
        try:
            paper = json.loads(paper_json.read_text(encoding="utf-8"))
            captions = [{"label": item.get("label"), "page": int(item.get("page") or 1)}
                        for item in paper.get("figures") or []]
        except Exception:  # noqa: BLE001
            captions = []
    if not captions:
        for index, page in enumerate(document):
            for line in (page.get_text("text") or "").splitlines():
                match = CAPTION_RE.match(line.strip())
                if match:
                    captions.append({"label": f"{match.group(1)} {match.group(2)}",
                                     "page": index + 1})
    figures_dir = args.out_dir / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)
    records = []
    for caption in captions:
        page_index = max(0, min(len(document) - 1, caption["page"] - 1))
        page = document[page_index]
        label = caption["label"] or "Figure"
        search = label.replace("Figure", "Figure") if "Figure" in label else label
        rects = []
        for probe in (search, label.replace("Fig.", "Figure"), label.split(" ")[0]):
            try:
                rects = page.search_for(probe)
            except Exception:  # noqa: BLE001
                rects = []
            if rects:
                break
        record = {"label": label, "page": caption["page"], "path": None,
                  "method": "none", "bbox": None}
        if rects:
            caption_rect = (rects[0].x0, rects[0].y0, rects[0].x1, rects[0].y1)
            if caption_rect[1] < 80:
                record["note"] = "caption at the top of the page; figure is not above it"
            else:
                located = locate(page, caption_rect)
                if located.get("bbox"):
                    clip = fitz.Rect(*located["bbox"])
                    pixmap = page.get_pixmap(clip=clip, dpi=300)
                    name = f"{_label_key(label)}.png"
                    target = figures_dir / name
                    pixmap.save(str(target))
                    record.update({"path": f"figures/{name}", "method": located["method"],
                                   "bbox": [round(v, 1) for v in located["bbox"]]})
                else:
                    record["note"] = "no figure region found above the caption"
        else:
            record["note"] = "caption label not found on the page"
        records.append(record)
    document.close()
    payload = {"source": args.paper.name, "figures": records,
               "extracted": sum(1 for item in records if item.get("path"))}
    (args.out_dir / "figures.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1),
                                               encoding="utf-8")
    print(json.dumps({"figures": len(records), "extracted": payload["extracted"]},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
