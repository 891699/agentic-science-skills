#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Convert an existing deck into a slide_plan.json (text/notes per slide).

Usage:
    python deck_to_plan.py <deck.pptx> <out_dir>

Used when the case supplies a starting deck instead of a slide plan: the text content is
carried over to the target template while the visual style comes from the template. Pictures
are recorded by their alt text/label and by name, but binary image paths must be supplied in
the plan if the pictures should be re-inserted (a note says so).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def norm(text: str) -> str:
    return " ".join((text or "").split())


def convert(deck: Path) -> dict:
    from pptx import Presentation  # type: ignore
    prs = Presentation(str(deck))
    slides = []
    for index, slide in enumerate(prs.slides):
        title = ""
        if slide.shapes.title is not None and slide.shapes.title.has_text_frame:
            title = norm(slide.shapes.title.text_frame.text)
        bullets = []
        pictures = 0
        for shape in slide.shapes:
            if shape.shape_type == 13 or getattr(shape, "image", None) is not None:
                pictures += 1
                continue
            if not shape.has_text_frame or shape == slide.shapes.title:
                continue
            for paragraph in shape.text_frame.paragraphs:
                text = norm(paragraph.text)
                if text:
                    bullets.append({"text": text, "level": paragraph.level})
        notes = ""
        try:
            if slide.has_notes_slide:
                notes = norm(slide.notes_slide.notes_text_frame.text)
        except Exception:  # noqa: BLE001
            notes = ""
        entry = {"id": f"S{index + 1}", "layout": slide.slide_layout.name, "title": title,
                 "notes": notes}
        if bullets:
            entry["bullets"] = [item["text"] if item["level"] == 0 else item
                                for item in bullets]
        if pictures:
            entry["_pictures_in_source"] = pictures
            entry["figure"] = None  # re-insert image paths here to carry pictures over
        if index == 0:
            entry["role"] = "title"
        slides.append(entry)
    return {"deck": {"title": slides[0]["title"] if slides else "", "max_slides": len(slides),
                     "file_name": "deck.pptx",
                     "note": "content carried over from " + deck.name},
            "slides": slides,
            "_note": "text and notes come from the source deck; picture paths are not present "
                     "in a pptx and must be supplied for a faithful transfer"}


def main(argv: list[str] | None = None) -> int:
    argv = argv or sys.argv[1:]
    if len(argv) < 2:
        print("usage: deck_to_plan.py <deck.pptx> <out_dir>", file=sys.stderr)
        return 2
    deck, out_dir = Path(argv[0]), Path(argv[1])
    out_dir.mkdir(parents=True, exist_ok=True)
    plan = convert(deck)
    (out_dir / "slide_plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1),
                                             encoding="utf-8")
    print(json.dumps({"slides": len(plan["slides"]), "title": plan["deck"]["title"][:60]},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
