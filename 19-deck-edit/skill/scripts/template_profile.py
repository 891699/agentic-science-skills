#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Profile a PPTX template: slide size, layouts, placeholders, theme fonts and colours.

Usage:
    python template_profile.py <template.pptx> <out_dir>

Writes ``template_profile.json`` with every layout's placeholders and their geometry
(inches), the theme's major/minor fonts (latin and east-asian) and colour scheme, and which
layouts carry footer / slide-number placeholders. The adapter uses this profile to choose
layouts and to place content inside the template's own geometry.
"""

from __future__ import annotations

import json
import re
import sys
import zipfile
from pathlib import Path

PLACEHOLDER_TYPES = {
    "TITLE": "TITLE", "CENTER_TITLE": "CENTER_TITLE", "SUBTITLE": "SUBTITLE",
    "BODY": "BODY", "OBJECT": "OBJECT", "PICTURE": "PICTURE", "CHART": "CHART",
    "TABLE": "TABLE", "SLIDE_NUMBER": "SLIDE_NUMBER", "FOOTER": "FOOTER",
    "DATE": "DATE", "SECTION_HEADER": "SECTION_HEADER", "TEXT": "TEXT",
}


def _inches(value) -> float | None:
    if value is None:
        return None
    return round(value / 914400.0, 3)


def profile(template: Path) -> dict:
    from pptx import Presentation  # type: ignore
    from pptx.enum.shapes import PP_PLACEHOLDER  # type: ignore

    prs = Presentation(str(template))
    reverse = {value: key for key, value in PP_PLACEHOLDER.__members__.items()}
    layouts = []
    for layout in prs.slide_layouts:
        placeholders = []
        for shape in layout.placeholders:
            kind = shape.placeholder_format.type
            name = reverse.get(kind, str(kind)) if not isinstance(kind, str) else kind
            placeholders.append({
                "idx": shape.placeholder_format.idx,
                "type": str(name).split(".")[-1],
                "name": shape.name,
                "left_in": _inches(shape.left), "top_in": _inches(shape.top),
                "width_in": _inches(shape.width), "height_in": _inches(shape.height),
            })
        layouts.append({"name": layout.name, "index": layouts.__len__() if False else None,
                        "placeholders": placeholders})
    for index, layout in enumerate(layouts):
        layout["index"] = index
    theme = {"major": {}, "minor": {}, "colours": {}}
    with zipfile.ZipFile(template) as zf:
        for name in zf.namelist():
            if name.startswith("ppt/theme/theme") and name.endswith(".xml"):
                xml = zf.read(name).decode("utf-8", errors="replace")
                for group in ("majorFont", "minorFont"):
                    block = re.search(rf"<a:{group}>(.*?)</a:{group}>", xml, re.S)
                    if block:
                        for script in ("latin", "ea", "cs"):
                            match = re.search(rf"<a:{script} typeface=\"([^\"]*)\"",
                                              block.group(1))
                            if match and match.group(1):
                                theme[group.replace("Font", "")][script] = match.group(1)
                scheme = re.search(r"<a:clrScheme[^>]*>(.*?)</a:clrScheme>", xml, re.S)
                if scheme:
                    for match in re.finditer(
                            r"<a:(\w+)>\s*<a:(?:srgbClr val=\"([0-9A-Fa-f]{6})\"|"
                            r"sysClr[^>]*lastClr=\"([0-9A-Fa-f]{6})\")", scheme.group(1)):
                        colour = match.group(2) or match.group(3)
                        theme["colours"][match.group(1)] = f"#{colour.upper()}"
                break
    roles = {}
    for layout in layouts:
        types = {item["type"] for item in layout["placeholders"]}
        if "TITLE" in types or "CENTER_TITLE" in types:
            if "BODY" in types or "OBJECT" in types:
                roles.setdefault("content", []).append(layout["name"])
            if "SUBTITLE" in types:
                roles.setdefault("title", []).append(layout["name"])
        if "SECTION_HEADER" in types:
            roles.setdefault("section", []).append(layout["name"])
        if "PICTURE" in types or "OBJECT" in types:
            roles.setdefault("picture", []).append(layout["name"])
        if "SLIDE_NUMBER" in types:
            roles.setdefault("slide_number", []).append(layout["name"])
        if "FOOTER" in types:
            roles.setdefault("footer", []).append(layout["name"])
    return {"template": template.name,
            "slide_width_in": _inches(prs.slide_width),
            "slide_height_in": _inches(prs.slide_height),
            "layout_count": len(layouts), "layouts": layouts, "theme": theme,
            "roles": {key: value for key, value in roles.items()},
            "master_count": len(prs.slide_masters)}


def main(argv: list[str] | None = None) -> int:
    argv = argv or sys.argv[1:]
    if len(argv) < 2:
        print("usage: template_profile.py <template.pptx> <out_dir>", file=sys.stderr)
        return 2
    template, out_dir = Path(argv[0]), Path(argv[1])
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = profile(template)
    (out_dir / "template_profile.json").write_text(json.dumps(payload, ensure_ascii=False,
                                                              indent=1), encoding="utf-8")
    print(json.dumps({"slide_in": [payload["slide_width_in"], payload["slide_height_in"]],
                      "layouts": payload["layout_count"],
                      "roles": {key: len(value) for key, value in payload["roles"].items()},
                      "theme_fonts": payload["theme"]}, ensure_ascii=False)[:400])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
