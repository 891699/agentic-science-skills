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
    """Copy a slide's title/body/notes and pictures into a new slide with the same layout."""
    import io
    slides = list(prs.slides)
    source = slides[index0]
    text = slide_texts(source)
    new_slide = prs.slides.add_slide(source.slide_layout)
    _set_title(new_slide, text["title"])
    body = _body_placeholder(new_slide)
    if body is not None:
        _fill(body.text_frame, [line for line in text["body"].splitlines() if line.strip()])
    pictures_copied = 0
    for shape in source.shapes:
        if shape.shape_type == 13 or getattr(shape, "image", None) is not None:
            try:
                blob = shape.image.blob
                picture = new_slide.shapes.add_picture(io.BytesIO(blob), shape.left, shape.top,
                                                       width=shape.width, height=shape.height)
                try:
                    picture.crop_left = shape.crop_left
                    picture.crop_top = shape.crop_top
                    picture.crop_right = shape.crop_right
                    picture.crop_bottom = shape.crop_bottom
                except Exception:  # noqa: BLE001
                    pass
                pictures_copied += 1
            except Exception:  # noqa: BLE001
                continue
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




def _clone_placeholder(slide, layout_shape, text: str) -> bool:
    import copy as _copy
    from pptx.util import Pt  # type: ignore
    try:
        element = _copy.deepcopy(layout_shape._element)
        sp_tree = slide.shapes._spTree
        max_id = 1
        for node in sp_tree.iter():
            if node.tag.endswith("}cNvPr") and node.get("id"):
                try:
                    max_id = max(max_id, int(node.get("id")))
                except ValueError:
                    continue
        for node in element.iter():
            if node.tag.endswith("}cNvPr"):
                node.set("id", str(max_id + 1))
                break
        sp_tree.append(element)
        shape = slide.shapes[-1]
        shape.text_frame.text = text
        for paragraph in shape.text_frame.paragraphs:
            paragraph.font.size = Pt(10)
        return True
    except Exception:  # noqa: BLE001
        return False


def ensure_layout_elements(prs, footer_text: str = "") -> dict:
    """Clone the layout's FOOTER / SLIDE_NUMBER placeholders onto slides that lack them."""
    added = {"footer": 0, "slide_number": 0, "slides": 0}
    for index, slide in enumerate(prs.slides):
        layout = slide.slide_layout
        has_footer = any(
            getattr(shape.placeholder_format.type, "name", "") == "FOOTER"
            for shape in slide.placeholders)
        has_number = any(
            getattr(shape.placeholder_format.type, "name", "") == "SLIDE_NUMBER"
            for shape in slide.placeholders)
        touched = False
        for placeholder in layout.placeholders:
            kind = getattr(placeholder.placeholder_format.type, "name", "")
            if kind == "FOOTER" and not has_footer:
                text = footer_text or (placeholder.text_frame.text.strip()
                                       if placeholder.has_text_frame else "")
                if _clone_placeholder(slide, placeholder, text):
                    added["footer"] += 1
                    touched = True
            elif kind == "SLIDE_NUMBER" and not has_number:
                if _clone_placeholder(slide, placeholder, str(index + 1)):
                    added["slide_number"] += 1
                    touched = True
        if touched:
            added["slides"] += 1
    return added



def apply_operations(prs, operations: list[dict], base_dir: Path,
                     lineage: list | None = None) -> list[dict]:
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
                for slide in slides:
                    # table cells
                    for shape in slide.shapes:
                        if getattr(shape, "has_table", False):
                            for row in shape.table.rows:
                                for cell in row.cells:
                                    for paragraph in cell.text_frame.paragraphs:
                                        if old and old in paragraph.text:
                                            paragraph.runs[0].text = paragraph.text.replace(old, new) \
                                                if paragraph.runs else paragraph.text
                                            hits += 1
                    # speaker notes
                    try:
                        if slide.has_notes_slide:
                            notes_frame = slide.notes_slide.notes_text_frame
                            if old and old in notes_frame.text:
                                notes_frame.text = notes_frame.text.replace(old, new)
                                hits += 1
                    except Exception:  # noqa: BLE001
                        pass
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
                insert_pos = len(prs.slides) - 1
                if after is not None:
                    insert_pos = min(int(after), len(prs.slides) - 1)
                    _move_slide(prs, len(prs.slides) - 1, insert_pos)
                if lineage is not None:
                    spec = {"id": operation.get("id"),
                            "title": operation.get("title") or "",
                            "notes": operation.get("notes") or "",
                            "evidence": operation.get("evidence") or []}
                    if operation.get("bullets"):
                        spec["bullets"] = operation.get("bullets") or []
                    lineage.insert(insert_pos, {"origin": None, "spec": spec})
                detail = {"title": operation.get("title"), "index": insert_pos + 1}
            elif op == "delete_slide":
                target = int(operation["slide"]) - 1
                before = len(prs.slides)
                _delete_slide(prs, target)
                if lineage is not None and 0 <= target < len(lineage):
                    lineage.pop(target)
                detail = {"removed_index": target, "slides_before": before,
                          "slides_after": len(prs.slides)}
            elif op == "move_slide":
                source_index, target_index = int(operation["slide"]) - 1, \
                    int(operation["to"]) - 1
                _move_slide(prs, source_index, target_index)
                if lineage is not None and 0 <= source_index < len(lineage) and \
                        0 <= target_index < len(lineage):
                    entry = lineage.pop(source_index)
                    lineage.insert(target_index, entry)
                detail = {"from": operation["slide"], "to": operation["to"]}
            elif op == "duplicate_slide":
                source_index = int(operation["slide"]) - 1
                after_index = int(operation.get("after", operation["slide"])) - 1
                total = _duplicate_slide(prs, source_index, after_index)
                if lineage is not None and 0 <= source_index < len(lineage):
                    copied = dict(lineage[source_index])
                    copied["duplicated_from"] = source_index + 1
                    lineage.insert(min(after_index, len(lineage)), copied)
                detail = {"slide": operation["slide"], "slides": total,
                          "note": "text, notes and pictures copied"}
            elif op == "add_bullets":
                slide = prs.slides[int(operation["slide"]) - 1]
                body = _body_placeholder(slide)
                if body is None:
                    raise RuntimeError("no body placeholder on this slide")
                existing = [p.text for p in body.text_frame.paragraphs]
                merged = [{"text": text, "level": 0} for text in existing if text.strip()]
                merged += operation.get("bullets") or []
                _fill(body.text_frame, merged)
                detail = {"slide": operation["slide"],
                          "bullets": len(operation.get("bullets") or [])}
            elif op == "remove_bullet":
                slide = prs.slides[int(operation["slide"]) - 1]
                body = _body_placeholder(slide)
                if body is None:
                    raise RuntimeError("no body placeholder on this slide")
                needle = str(operation.get("text") or "")
                kept = []
                removed = 0
                for paragraph in body.text_frame.paragraphs:
                    if needle and needle in paragraph.text:
                        removed += 1
                        continue
                    kept.append({"text": paragraph.text, "level": paragraph.level})
                _fill(body.text_frame, kept)
                detail = {"slide": operation["slide"], "removed": removed}
            elif op == "delete_notes":
                slide = prs.slides[int(operation["slide"]) - 1]
                slide.notes_slide.notes_text_frame.text = ""
                detail = {"slide": operation["slide"]}
            elif op == "set_footer":
                target = operation.get("slide")
                if target in (None, "all", 0):
                    slides = list(prs.slides)
                else:
                    slides = [prs.slides[int(target) - 1]]
                text = str(operation.get("text") or "")
                touched = 0
                for slide in slides:
                    for shape in slide.placeholders:
                        kind = getattr(shape.placeholder_format.type, "name", "")
                        if kind == "FOOTER":
                            shape.text_frame.text = text
                            touched += 1
                detail = {"slides": touched, "text": text}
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
    slide_plan_path = None
    if "--plan" in argv:
        slide_plan_path = Path(argv[argv.index("--plan") + 1])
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
    lineage = [{"origin": index + 1} for index in range(len(prs.slides))]
    applied = apply_operations(prs, plan.get("operations") or [], plan_path.parent, lineage)
    failed = [item for item in applied if not item.get("ok")]
    layout_elements = {"footer": 0, "slide_number": 0, "slides": 0}
    if not failed and plan.get("ensure_layout_elements", True):
        try:
            layout_elements = ensure_layout_elements(prs, str(deck_cfg.get("footer") or ""))
        except Exception as error:  # noqa: BLE001
            layout_elements = {"error": str(error)[:200]}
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
                        "lineage": lineage, "diff": diff})
        if slide_plan_path and slide_plan_path.exists():
            source_plan = json.loads(slide_plan_path.read_text(encoding="utf-8"))
            source_specs = source_plan.get("slides") or []
            effective = []
            used_indices = {int(item["origin"]) for item in lineage if item.get("origin")}
            for entry in lineage:
                if entry.get("origin"):
                    origin = int(entry["origin"])
                    spec = source_specs[origin - 1] if 0 < origin <= len(source_specs) else {}
                    effective.append(dict(spec))
                elif entry.get("spec"):
                    spec = dict(entry["spec"])
                    if not spec.get("evidence"):
                        title = str(spec.get("title") or "").strip().lower()
                        for number, candidate in enumerate(source_specs, 1):
                            if number in used_indices:
                                continue
                            if str(candidate.get("title") or "").strip().lower() == title:
                                spec["evidence"] = candidate.get("evidence") or []
                                spec.setdefault("layout", candidate.get("layout"))
                                used_indices.add(number)
                                break
                    effective.append(spec)
                else:
                    effective.append({"title": ""})
            plan_out = {"deck": dict(source_plan.get("deck") or {},
                                     max_slides=len(effective)),
                        "slides": effective, "_lineage": lineage,
                        "_note": "effective plan after the edit operations (for verification)"}
            (out_dir / "slide_plan.effective.json").write_text(
                json.dumps(plan_out, ensure_ascii=False, indent=1), encoding="utf-8")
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
              "layout_elements_added": layout_elements,
              "ok": not failed, "lineage": lineage,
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
