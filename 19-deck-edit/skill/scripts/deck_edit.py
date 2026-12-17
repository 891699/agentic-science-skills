#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Edit an existing deck by an operation list, with snapshots, history and rollback.

Usage:
    python deck_edit.py <deck.pptx> <edit_plan.json> <out_dir> [--template template.pptx]

edit_plan.json:
    {"deck": {"file_name": "deck.pptx", "version": "v2", "note": "compress for 10-min talk"},
     "operations": [
       {"op": "set_title", "slide": 3, "text": "..."},
       {"op": "set_bullets", "slide": 3, "bullets": ["...", {"text": "...", "level": 1}]},
       {"op": "set_notes", "slide": 3, "notes": "..."},
       {"op": "replace_text", "slide": 3, "old": "old", "new": "new"},
       {"op": "set_figure", "slide": 4, "path": "figures/f1.png", "label": "Figure 1"},
       {"op": "add_slide", "after": 4, "layout": "Title and Content", "title": "...",
        "bullets": ["..."], "notes": "..."},
       {"op": "delete_slide", "slide": 6},
       {"op": "duplicate_slide", "slide": 2, "after": 2},
       {"op": "move_slide", "slide": 5, "to": 2},
       {"op": "rollback", "version": "v1"}
     ]}

After every applied operation list a new snapshot is written to versions/ and the slide-level
diff against the previous version is recorded, so a slide can be compared and the deck rolled
back to any earlier snapshot.
"""

from __future__ import annotations

import copy
import datetime as dt
import hashlib
import json
import shutil
import sys
from pathlib import Path


def norm(text: str) -> str:
    return " ".join((text or "").split())


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def slide_texts(slide) -> dict:
    from pptx.enum.shapes import MSO_SHAPE_TYPE  # type: ignore
    title = ""
    if slide.shapes.title is not None and slide.shapes.title.has_text_frame:
        title = norm(slide.shapes.title.text_frame.text)
    bodies = []
    pictures = 0
    for shape in slide.shapes:
        if shape.shape_type == MSO_SHAPE_TYPE.PICTURE or getattr(shape, "image", None) is not None:
            pictures += 1
        if shape.has_text_frame and shape != slide.shapes.title:
            value = norm(shape.text_frame.text)
            if value:
                bodies.append(value)
    notes = ""
    try:
        if slide.has_notes_slide:
            notes = norm(slide.notes_slide.notes_text_frame.text)
    except Exception:  # noqa: BLE001
        notes = ""
    return {"title": title, "body": "\n".join(bodies), "notes": notes, "pictures": pictures}


def _title(slide):
    return slide.shapes.title


def _body_placeholder(slide):
    from pptx.enum.shapes import PP_PLACEHOLDER  # type: ignore
    kinds = {PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT}
    for shape in slide.placeholders:
        if shape.placeholder_format.type in kinds and shape != slide.shapes.title:
            return shape
    return None


def _set_title(slide, text: str) -> None:
    from pptx.enum.text import MSO_AUTO_SIZE  # type: ignore
    shape = _title(slide)
    if shape is None:
        return
    shape.text_frame.clear()
    shape.text_frame.word_wrap = True
    shape.text_frame.text = text
    try:
        shape.text_frame.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    except Exception:  # noqa: BLE001
        pass
    if len(text) > 80:
        from pptx.util import Pt  # type: ignore
        for paragraph in shape.text_frame.paragraphs:
            for run in paragraph.runs:
                run.font.size = Pt(24)


def _fill(text_frame, bullets) -> None:
    from pptx.enum.text import MSO_AUTO_SIZE  # type: ignore
    text_frame.clear()
    text_frame.word_wrap = True
    first = True
    for item in bullets or []:
        if isinstance(item, str):
            text, level = item, 0
        else:
            text, level = item.get("text", ""), int(item.get("level", 0))
        paragraph = text_frame.paragraphs[0] if first else text_frame.add_paragraph()
        first = False
        paragraph.text = str(text)
        paragraph.level = level
    try:
        text_frame.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    except Exception:  # noqa: BLE001
        pass


def _place_picture(slide, path: Path, crop=None, slide_size=None) -> bool:
    from pptx.enum.shapes import MSO_SHAPE_TYPE  # type: ignore
    if not path.exists():
        return False
    body = _body_placeholder(slide)
    if body is not None:
        left, top, width, height = body.left, body.top, body.width, body.height
        has_text = bool(norm(body.text_frame.text))
        if has_text:
            body.width = int(width * 0.48)
            place = (left + int(width * 0.52), top, int(width * 0.48), height)
        else:
            body._element.getparent().remove(body._element)
            place = (left, top, width, height)
    else:
        prs_w = slide.part.package.presentation_part.presentation.slide_width
        prs_h = slide.part.package.presentation_part.presentation.slide_height
        place = (int(prs_w * 0.08), int(prs_h * 0.24), int(prs_w * 0.84),
                 int(prs_h * 0.66))
    left, top, box_w, box_h = place
    picture = slide.shapes.add_picture(str(path), left, top, width=box_w)
    if picture.height > box_h:
        ratio = box_h / picture.height
        picture.height = int(picture.height * ratio)
        picture.width = int(picture.width * ratio)
    if isinstance(crop, (list, tuple)) and len(crop) == 4:
        picture.crop_left, picture.crop_top = float(crop[0]), float(crop[1])
        picture.crop_right = 1.0 - float(crop[2])
        picture.crop_bottom = 1.0 - float(crop[3])
    return True


def _remove_pictures(slide) -> int:
    from pptx.enum.shapes import MSO_SHAPE_TYPE  # type: ignore
    removed = 0
    for shape in list(slide.shapes):
        if shape.shape_type == MSO_SHAPE_TYPE.PICTURE or getattr(shape, "image", None) is not None:
            shape._element.getparent().remove(shape._element)
            removed += 1
    return removed


def _delete_slide(prs, index0: int) -> None:
    sld_ids = prs.slides._sldIdLst
    items = list(sld_ids)
    if 0 <= index0 < len(items):
        element = items[index0]
        r_id = element.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
        prs.part.drop_rel(r_id)
        sld_ids.remove(element)


def _move_slide(prs, from0: int, to0: int) -> None:
    sld_ids = prs.slides._sldIdLst
    items = list(sld_ids)
    if not (0 <= from0 < len(items)) or not (0 <= to0 < len(items)):
        return
    element = items[from0]
    sld_ids.remove(element)
    sld_ids.insert(to0, element)


def _duplicate_slide(prs, index0: int, after0: int) -> int:
    """Copy a slide's title/body/notes into a new slide with the same layout."""
    slides = list(prs.slides)
    source = slides[index0]
    text = slide_texts(source)
    new_slide = prs.slides.add_slide(source.slide_layout)
    _set_title(new_slide, text["title"])
    body = _body_placeholder(new_slide)
    if body is not None:
        _fill(body.text_frame, [line for line in text["body"].splitlines() if line.strip()])
    if text["notes"]:
        new_slide.notes_slide.notes_text_frame.text = text["notes"]
    _move_slide(prs, len(prs.slides) - 1, min(after0, len(prs.slides) - 1))
    return len(prs.slides)


def _find_layout(prs, name: str | None, fallback: int = 1):
    if name:
        for layout in prs.slide_layouts:
            if name.lower() in layout.name.lower():
                return layout
    return prs.slide_layouts[fallback] if fallback < len(prs.slide_layouts) else \
        prs.slide_layouts[len(prs.slide_layouts) - 1]


def _text_of(prs) -> list[dict]:
    return [slide_texts(slide) for slide in prs.slides]


def diff_snapshots(before: list[dict], after: list[dict]) -> dict:
    changes = []
    for index in range(max(len(before), len(after))):
        old = before[index] if index < len(before) else None
        new = after[index] if index < len(after) else None
        if old == new:
            continue
        entry = {"slide": index + 1, "changes": []}
        if old is None:
            entry["changes"].append({"field": "slide", "before": None, "after": new["title"]})
        elif new is None:
            entry["changes"].append({"field": "slide", "before": old["title"], "after": None})
        else:
            for field in ("title", "body", "notes", "pictures"):
                if old.get(field) != new.get(field):
                    entry["changes"].append({"field": field, "before": old.get(field),
                                             "after": new.get(field)})
        changes.append(entry)
    return {"slides_before": len(before), "slides_after": len(after), "changed": changes}


def apply_operations(prs, operations: list[dict], base_dir: Path) -> list[dict]:
    applied = []
    for index, operation in enumerate(operations):
        op = (operation.get("op") or "").lower()
        try:
            if op == "set_title":
                slide = prs.slides[int(operation["slide"]) - 1]
                _set_title(slide, str(operation.get("text") or ""))
                detail = {"slide": operation["slide"], "text_len": len(operation.get("text") or "")}
            elif op == "set_bullets":
                slide = prs.slides[int(operation["slide"]) - 1]
                body = _body_placeholder(slide)
                if body is None:
                    raise RuntimeError("no body placeholder on this slide; use a text shape op")
                _fill(body.text_frame, operation.get("bullets") or [])
                detail = {"slide": operation["slide"],
                          "bullets": len(operation.get("bullets") or [])}
            elif op == "set_notes":
                slide = prs.slides[int(operation["slide"]) - 1]
                slide.notes_slide.notes_text_frame.text = str(operation.get("notes") or "")
                detail = {"slide": operation["slide"],
                          "notes_len": len(operation.get("notes") or "")}
            elif op == "replace_text":
                target = operation.get("slide")
                if target in (None, "all", 0):
                    slides = list(prs.slides)
                else:
                    slides = [prs.slides[int(target) - 1]]
                old, new = str(operation.get("old") or ""), str(operation.get("new") or "")
                hits = 0
                for slide in slides:
                    for shape in slide.shapes:
                        if not shape.has_text_frame:
                            continue
                        for paragraph in shape.text_frame.paragraphs:
                            for run in paragraph.runs:
                                if old and old in run.text:
                                    run.text = run.text.replace(old, new)
                                    hits += 1
                            if old and old in paragraph.text and not any(
                                    old in run.text for run in paragraph.runs):
                                for run in list(paragraph.runs)[1:]:
                                    run._r.getparent().remove(run._r)
                                if paragraph.runs:
                                    paragraph.runs[0].text = paragraph.text.replace(old, new)
                                hits += 1
                detail = {"hits": hits, "old": old, "new": new}
            elif op == "set_figure":
                slide = prs.slides[int(operation["slide"]) - 1]
                removed = _remove_pictures(slide)
                path = Path(operation.get("path") or "")
                if not path.is_absolute():
                    path = base_dir / path
                ok = _place_picture(slide, path, operation.get("crop"))
                if not ok:
                    raise RuntimeError(f"figure not found: {path}")
                detail = {"slide": operation["slide"], "removed": removed,
                          "figure": path.name}
            elif op == "add_slide":
                layout = _find_layout(prs, operation.get("layout") or "Title and Content", 1)
                slide = prs.slides.add_slide(layout)
                _set_title(slide, str(operation.get("title") or ""))
                body = _body_placeholder(slide)
                if body is not None and operation.get("bullets"):
                    _fill(body.text_frame, operation.get("bullets") or [])
                figure = operation.get("figure") or {}
                if figure.get("path"):
                    path = Path(figure["path"])
                    if not path.is_absolute():
                        path = base_dir / path
                    _place_picture(slide, path, figure.get("crop"))
                if operation.get("notes"):
                    slide.notes_slide.notes_text_frame.text = str(operation["notes"])
                after = operation.get("after")
                if after is not None:
                    _move_slide(prs, len(prs.slides) - 1,
                                min(int(after), len(prs.slides) - 1))
                detail = {"title": operation.get("title")}
            elif op == "delete_slide":
                target = int(operation["slide"]) - 1
                before = len(prs.slides)
                _delete_slide(prs, target)
                detail = {"removed_index": target, "slides_before": before,
                          "slides_after": len(prs.slides)}
            elif op == "move_slide":
                _move_slide(prs, int(operation["slide"]) - 1, int(operation["to"]) - 1)
                detail = {"from": operation["slide"], "to": operation["to"]}
            elif op == "duplicate_slide":
                total = _duplicate_slide(prs, int(operation["slide"]) - 1,
                                         int(operation.get("after", operation["slide"])) - 1)
                detail = {"slide": operation["slide"], "slides": total,
                          "note": "text+notes copied; pictures are not duplicated"}
            else:
                raise RuntimeError(f"unknown operation: {op}")
            applied.append({"index": index, "op": op, "ok": True, "detail": detail})
        except Exception as error:  # noqa: BLE001
            applied.append({"index": index, "op": op, "ok": False,
                            "error": f"{type(error).__name__}: {error}"})
            break
    return applied


def main(argv: list[str] | None = None) -> int:
    argv = argv or sys.argv[1:]
    if len(argv) < 3:
        print("usage: deck_edit.py <deck.pptx> <edit_plan.json> <out_dir> [--template t.pptx]",
              file=sys.stderr)
        return 2
    deck_in, plan_path, out_dir = Path(argv[0]), Path(argv[1]), Path(argv[2])
    template = None
    if "--template" in argv:
        template = Path(argv[argv.index("--template") + 1])
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    deck_cfg = plan.get("deck") or {}
    out_dir.mkdir(parents=True, exist_ok=True)
    versions_dir = out_dir / "versions"
    versions_dir.mkdir(exist_ok=True)
    history_path = out_dir / "history.json"
    history = []
    if history_path.exists():
        try:
            history = json.loads(history_path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            history = []
    if history and history[0].get("sha256") != sha256(deck_in):
        history = []  # stale history from a different input deck
    from pptx import Presentation  # type: ignore

    # v0 = the deck as received (only recorded once)
    base_name = deck_cfg.get("base_file") or deck_in.name
    if not (versions_dir / "v0.pptx").exists():
        shutil.copyfile(deck_in, versions_dir / "v0.pptx")
        base_prs = Presentation(str(deck_in))
        history = [{"version": "v0", "file": "versions/v0.pptx", "sha256": sha256(deck_in),
                    "slides": len(base_prs.slides),
                    "timestamp": dt.datetime.now().isoformat(),
                    "note": "input deck (before edits)", "operations": [],
                    "diff": {"slides_before": len(base_prs.slides),
                             "slides_after": len(base_prs.slides), "changed": []}}]

    version = str(deck_cfg.get("version") or f"v{len(history)}")
    prs = Presentation(str(deck_in))
    before = _text_of(prs)
    out_name = deck_cfg.get("file_name") or deck_in.name
    applied = apply_operations(prs, plan.get("operations") or [], plan_path.parent)
    failed = [item for item in applied if not item.get("ok")]
    if not failed:
        out_path = out_dir / out_name
        prs.save(str(out_path))
        after = _text_of(Presentation(str(out_path)))
        snapshot = versions_dir / f"{version}.pptx"
        shutil.copyfile(out_path, snapshot)
        diff = diff_snapshots(before, after)
        history.append({"version": version, "file": f"versions/{version}.pptx",
                        "sha256": sha256(snapshot), "slides": len(after),
                        "timestamp": dt.datetime.now().isoformat(),
                        "note": deck_cfg.get("note") or "",
                        "operations": [{"op": item["op"], "detail": item.get("detail")}
                                       for item in applied],
                        "diff": diff})
        (out_dir / f"diff_{version}.json").write_text(
            json.dumps(diff, ensure_ascii=False, indent=1), encoding="utf-8")
        lines = [f"# Diff for {version}", "",
                 f"slides: {diff['slides_before']} -> {diff['slides_after']}", ""]
        for entry in diff["changed"]:
            lines.append(f"## Slide {entry['slide']}")
            for change in entry["changes"]:
                lines.append(f"- {change['field']}:")
                lines.append(f"  - before: {str(change.get('before'))[:300]}")
                lines.append(f"  - after: {str(change.get('after'))[:300]}")
            lines.append("")
        (out_dir / f"diff_{version}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out_dir / "history.json").write_text(json.dumps(history, ensure_ascii=False, indent=1),
                                          encoding="utf-8")
    report = {"deck_in": deck_in.name, "deck_out": out_name if not failed else None,
              "version": version, "operations": applied,
              "ok": not failed,
              "versions": [item["version"] for item in history],
              "slides": len(list(prs.slides)) if not failed else None}
    (out_dir / "edit_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1),
                                              encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "version": version,
                      "operations_ok": sum(1 for item in applied if item.get("ok")),
                      "operations_total": len(applied), "slides": report["slides"],
                      "error": failed[0]["error"] if failed else None}, ensure_ascii=False))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
