#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the deck with the template adapter and keep the legacy output names.

Usage:
    python build_deck_adapted.py <slide_plan.json> <paper.json> <template.pptx> <out_dir>

The template adapter (template_profile + adapt_template) writes the deck, its layout report
and the effective plan; this wrapper also writes build_report.json and speaker_notes.md so the
rest of the pipeline and the output contract keep working.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import adapt_template  # noqa: E402
import template_profile  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    argv = argv or sys.argv[1:]
    if len(argv) < 4:
        print("usage: build_deck_adapted.py <slide_plan.json> <paper.json> <template.pptx> "
              "<out_dir>", file=sys.stderr)
        return 2
    plan_path, template, out_dir = Path(argv[0]), Path(argv[2]), Path(argv[3])
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    out_dir.mkdir(parents=True, exist_ok=True)
    profile = template_profile.profile(template)
    (out_dir / "template_profile.json").write_text(
        json.dumps(profile, ensure_ascii=False, indent=1), encoding="utf-8")
    report = adapt_template.build(plan, template, profile, plan_path.parent, out_dir)
    effective_path = out_dir / "slide_plan.effective.json"
    effective = json.loads(effective_path.read_text(encoding="utf-8")) if \
        effective_path.exists() else plan
    lines = ["# Speaker notes", ""]
    for index, spec in enumerate(effective.get("slides") or [], 1):
        title = spec.get("title") or ""
        notes = str(spec.get("notes") or "").strip() or "(no notes)"
        lines.extend([f"## Slide {index} — {title}", "", notes, ""])
    (out_dir / "speaker_notes.md").write_text("\n".join(lines), encoding="utf-8")
    build_report = {"deck": report["deck"], "slides_built": report["slides"],
                    "slides_planned": len(plan.get("slides") or []),
                    "template": template.name, "records": report.get("records") or [],
                    "font_resolution": report.get("font_resolution"),
                    "figure_numbers": report.get("figure_numbers"),
                    "chart_numbers": report.get("chart_numbers"),
                    "truncated": report.get("truncated", 0)}
    (out_dir / "build_report.json").write_text(
        json.dumps(build_report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"deck": report["deck"], "slides_built": report["slides"],
                      "template": template.name, "truncated": report.get("truncated", 0)},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
