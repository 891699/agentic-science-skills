#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Entry point: paper → structured outline → (slide_plan.json) → editable deck → verification.

Usage:
    python run_case.py --input /input --out /app/output [--plan slide_plan.json]

Steps:
  1. find the paper (PDF/DOCX/MD/TXT), template (PPTX) and slide plan in the input;
  2. extract the paper into paper.json / paper.md (pages, sections, figure/table captions);
  3. if a slide plan exists, build deck.pptx inside the template and verify the deck
     (evidence resolution, numbers vs paper, speaker notes, slide limit, optional render);
  4. write result.json with case_id, the output_contract mapping, artifacts and limits.

If no slide_plan.json is present the skill stops after extraction and writes
slide_plan.template.json so the agent can fill it from paper.md.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAPER_EXT = (".pdf", ".docx", ".doc", ".md", ".txt")

CONTRACT_HINTS = [
    ("deck", "deck.pptx"), ("slide", "deck.pptx"), ("ppt", "deck.pptx"), ("演示", "deck.pptx"),
    ("evidence", "evidence_map.json"), ("证据", "evidence_map.json"), ("map", "evidence_map.json"),
    ("note", "speaker_notes.md"), ("讲", "speaker_notes.md"), ("稿", "speaker_notes.md"),
    ("valid", "validation.json"), ("检查", "validation.json"), ("report", "report.md"),
    ("报告", "report.md"), ("render", "render/"), ("pdf", "render/"), ("preview", "render/"),
    ("paper", "paper.json"), ("提取", "paper.json"), ("log", "run.log"),
]


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def jsonable(value):
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    return value


def map_contract(fields: list[str]) -> dict:
    out = {}
    for field in fields:
        lowered = field.lower()
        target = "report.md"
        for hint, artifact in CONTRACT_HINTS:
            if hint in lowered:
                target = artifact
                break
        out[field] = {"file": target, "note": f"produced by the paper-to-ppt skill ({field})"}
    return out


def run_script(script: str, args: list[str], log: list[str]) -> int:
    process = subprocess.run([sys.executable, str(HERE / script)] + args, capture_output=True,
                             text=True, encoding="utf-8", errors="replace")
    log.append(f"$ {script} {' '.join(args)} -> exit {process.returncode}")
    if process.stdout.strip():
        log.append(process.stdout.strip()[-2000:])
    if process.stderr.strip():
        log.append(process.stderr.strip()[-2000:])
    return process.returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=Path("/input"))
    parser.add_argument("--out", type=Path, default=Path("/app/output"))
    parser.add_argument("--plan", type=Path, default=None)
    parser.add_argument("--template", type=Path, default=None)
    args = parser.parse_args(argv)

    started = dt.datetime.now()
    input_dir = args.input if args.input.exists() else Path("/app/input")
    out_dir = args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    log: list[str] = []

    case = {}
    case_path = input_dir / "case.json"
    if case_path.exists():
        try:
            case = json.loads(case_path.read_text(encoding="utf-8", errors="replace"))
        except Exception:  # noqa: BLE001
            case = {}
    case_id = str(case.get("case_id") or case.get("id") or input_dir.name or "case")

    paper_path = None
    template_path = args.template
    plan_path = args.plan
    paper_candidates = []
    for path in sorted(input_dir.rglob("*")):
        if not path.is_file():
            continue
        suffix = path.suffix.lower()
        if suffix in PAPER_EXT and "task" not in path.name.lower() and \
                "case" != path.stem.lower():
            paper_candidates.append(path)
        if suffix == ".pptx" and template_path is None:
            template_path = path
        if suffix == ".json" and path.name in ("slide_plan.json", "deck_plan.json") and \
                plan_path is None:
            plan_path = path
    priority = {".pdf": 0, ".docx": 1, ".doc": 1, ".md": 2, ".txt": 3}
    if paper_candidates:
        paper_candidates.sort(key=lambda item: priority.get(item.suffix.lower(), 9))
        paper_path = paper_candidates[0]
    limits: list[str] = []
    results: dict = {"inputs": {"paper": paper_path.name if paper_path else None,
                                "template": template_path.name if template_path else None,
                                "plan": plan_path.name if plan_path else None}}

    if paper_path is None:
        result = {"schema": "paper2ppt/result/1.0", "case_id": case_id, "status": "failed",
                  "results": {}, "limits": ["no paper file found in the input"],
                  "sources": [], "run": {"started": started.isoformat(),
                                         "seconds": 0.0}}
        (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1),
                                             encoding="utf-8")
        print(json.dumps({"status": "failed", "reason": "no paper file"}))
        return 1

    run_script("extract_paper.py", [str(paper_path), str(out_dir)], log)
    paper_json = out_dir / "paper.json"
    paper = {}
    if paper_json.exists():
        paper = json.loads(paper_json.read_text(encoding="utf-8"))
        run_script("extract_figures.py", [str(paper_path), str(out_dir)], log)
    auto_plan = False
    if paper_json.exists() and plan_path is None:
        # no plan in the input: draft one from the paper itself, then build and verify
        code = run_script("make_plan.py", [str(paper_json), str(out_dir)], log)
        candidate = out_dir / "slide_plan.auto.json"
        if code == 0 and candidate.exists():
            plan_path = candidate
            auto_plan = True
            limits.append("no slide_plan.json in the input: an auto-drafted plan "
                          "(slide_plan.auto.json) from the paper's own sentences was used; "
                          "review claims before presenting")
    sources = [{"name": paper_path.name, "sha256": sha256_of(paper_path)}]
    if template_path:
        sources.append({"name": template_path.name, "sha256": sha256_of(template_path)})

    deck_name = None
    validation = None
    layout_audit = None
    evidence_map = None
    rendered = None
    if plan_path and paper_json.exists():
        if template_path and template_path.exists():
            run_script("template_profile.py", [str(template_path), str(out_dir)], log)
            code = run_script("build_deck_adapted.py", [str(plan_path), str(paper_json),
                                                        str(template_path), str(out_dir)], log)
        else:
            code = run_script("build_deck.py", [str(plan_path), str(paper_json), "none",
                                                str(out_dir)], log)
        if code != 0:
            limits.append("build step failed; deck not produced")
        else:
            plan = json.loads(plan_path.read_text(encoding="utf-8"))
            deck_name = (plan.get("deck") or {}).get("file_name") or "deck.pptx"
            deck_path = out_dir / deck_name
            if deck_path.exists():
                effective_plan = out_dir / "slide_plan.effective.json"
                verify_plan = effective_plan if effective_plan.exists() else plan_path
                run_script("verify_deck.py", [str(deck_path), str(paper_json),
                                              str(verify_plan), str(out_dir)] +
                           (["--template", str(template_path)]
                            if template_path and template_path.exists() else []), log)
                if (out_dir / "validation.json").exists():
                    validation = json.loads((out_dir / "validation.json").read_text(encoding="utf-8"))
                    rendered = validation.get("render")
                    if rendered and not rendered.get("ok"):
                        limits.append(rendered.get("reason") or "render failed")
                    for failure in validation.get("failures") or []:
                        limits.append("validation: " + failure)
                if (out_dir / "evidence_map.json").exists():
                    evidence_map = "evidence_map.json"
                if template_path and template_path.exists():
                    profile_path = out_dir / "template_profile.json"
                    if not profile_path.exists():
                        run_script("template_profile.py", [str(template_path), str(out_dir)], log)
                    run_script("audit_layout.py", [str(deck_path), str(template_path),
                                                   str(out_dir), "--profile",
                                                   str(profile_path)], log)
                    if (out_dir / "layout_audit.json").exists():
                        layout_audit = json.loads((out_dir / "layout_audit.json").read_text(
                            encoding="utf-8"))
                        for problem in layout_audit.get("problems") or []:
                            limits.append("layout: " + problem)
            else:
                limits.append("deck file not found after build")
    else:
        # leave a fillable plan skeleton for the agent
        seen_sections = [section.get("title") for section in paper.get("sections") or []][:8]
        figure_labels = [item.get("label") for item in paper.get("figures") or []][:6]
        template_plan = {
            "deck": {"title": paper.get("title") or "", "language": "en",
                     "max_slides": 10, "file_name": "deck.pptx"},
            "slides": [
                {"id": "S1", "layout": "Title Slide", "title": paper.get("title") or "",
                 "subtitle": "Paper presentation", "notes": "Introduce the paper.", "evidence": []},
            ] + [
                {"id": f"S{i + 2}", "layout": "Title and Content", "title": section,
                 "bullets": ["<one-line claim>", "<supporting point>"],
                 "notes": "Transition, emphasis, backup evidence.",
                 "evidence": [{"type": "text", "page": 1,
                               "quote": "<verbatim quote from paper>"}]}
                for i, section in enumerate(seen_sections[:6])
            ],
            "_hints": {"sections": seen_sections, "figure_labels": figure_labels,
                       "how": "fill claims/bullets/notes with the paper's own findings; give "
                              "each slide evidence: text quote (page) or figure/table label"},
        }
        (out_dir / "slide_plan.template.json").write_text(
            json.dumps(template_plan, ensure_ascii=False, indent=1), encoding="utf-8")
        limits.append("no slide_plan.json and the auto plan could not be drafted: "
                      "extraction and a fillable slide_plan.template.json were written; "
                      "build/verify did not run")

    (out_dir / "run.log").write_text("\n".join(log) + "\n", encoding="utf-8")
    contract = case.get("output_contract") or {}
    fields = list(contract.keys()) if isinstance(contract, dict) else (
        [str(item) for item in contract] if isinstance(contract, list) else [])
    mapped = map_contract(fields) if fields else {}
    mapped.update({"paper": "paper.json", "paper_md": "paper.md",
                   "figures": "figures.json", "figures_dir": "figures/",
                   "plan": Path(plan_path).name if plan_path else None,
                   "deck": deck_name or "slide_plan.template.json",
                   "evidence_map": evidence_map or None, "validation": "validation.json",
                   "layout_audit": "layout_audit.json" if (out_dir / "layout_audit.json").exists()
                   else None,
                   "template_profile": "template_profile.json"
                   if (out_dir / "template_profile.json").exists() else None,
                   "notes": "speaker_notes.md", "render": "render/", "log": "run.log"})
    ok = bool(deck_name and validation and validation.get("ok") and
              (layout_audit is None or layout_audit.get("ok")))
    status = "success" if ok else ("partial" if paper_json.exists() else "failed")
    result = {"schema": "paper2ppt/result/1.0", "case_id": case_id, "status": status,
              "output_contract": case.get("output_contract"), "results": mapped,
              "paper": {"title": paper.get("title"), "pages": paper.get("n_pages"),
                        "sections": [s.get("title") for s in paper.get("sections") or []][:12],
                        "figures": [f.get("label") for f in paper.get("figures") or []][:12],
                        "tables": [t.get("label") for t in paper.get("tables") or []][:12]},
              "plan": {"file": Path(plan_path).name if plan_path else None,
                       "auto": auto_plan},
              "deck": {"file": deck_name, "slides_built": rendered and validation.get("n_slides")
                       if validation else None},
              "validation": validation, "layout_audit": layout_audit,
              "limits": limits, "sources": sources,
              "run": {"started": started.isoformat(),
                      "seconds": round((dt.datetime.now() - started).total_seconds(), 2),
                      "tool": "paper2ppt/1.1"}}
    (out_dir / "result.json").write_text(json.dumps(jsonable(result), ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    print(json.dumps({"status": status, "deck": deck_name,
                      "slides": (validation or {}).get("n_slides"),
                      "render": (rendered or {}).get("renderer") if rendered else None,
                      "limits": limits[:6]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
