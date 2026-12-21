#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Entry point: paper/source → (slides) → deck → instruction-driven edits → verification.

Usage:
    python run_case.py --input /input --out /app/output

What it finds in --input (auto-discovery)
  paper          .pdf/.docx/.md/.txt            -> paper.json / paper.md
  template       a .pptx whose name contains template/模板/master (or any pptx without a
                 slide_plan)                    -> template integrity is audited
  starting deck  a .pptx (not the template)     -> edited in place through edit_plan.json
  slide_plan.json                                -> builds a new deck inside the template
  edit_plan.json                                 -> operations applied to the starting deck
                                                   (title/bullets/notes/text/figure/add/delete/
                                                   duplicate/move/rollback), with versions,
                                                   per-version diffs and history

Outputs: deck.pptx (or the edited deck), versions/', history.json, diff_*.md,
evidence_map.json, validation.json (template audit, overflow, notes, evidence, numbers,
render), report.md, result.json.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAPER_EXT = (".pdf", ".docx", ".doc", ".md", ".txt")

CONTRACT_HINTS = [
    ("deck", "deck.pptx"), ("slide", "deck.pptx"), ("ppt", "deck.pptx"), ("演示", "deck.pptx"),
    ("version", "history.json"), ("history", "history.json"), ("diff", "diff_"),
    ("版本", "history.json"), ("evidence", "evidence_map.json"), ("证据", "evidence_map.json"),
    ("note", "speaker_notes.md"), ("讲", "speaker_notes.md"), ("稿", "speaker_notes.md"),
    ("valid", "validation.json"), ("检查", "validation.json"), ("report", "report.md"),
    ("报告", "report.md"), ("render", "render/"), ("pdf", "render/"),
    ("paper", "paper.json"), ("log", "run.log"),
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
        out[field] = {"file": target, "note": f"produced by the deck skill ({field})"}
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
    parser.add_argument("--template", type=Path, default=None)
    parser.add_argument("--plan", type=Path, default=None)
    parser.add_argument("--edit-plan", type=Path, default=None)
    parser.add_argument("--deck", type=Path, default=None)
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
    starting_deck = args.deck
    plan_path = args.plan
    edit_plan_path = args.edit_plan
    pptx_files = []
    paper_candidates = []
    for path in sorted(input_dir.rglob("*")):
        if not path.is_file():
            continue
        suffix = path.suffix.lower()
        name = path.name.lower()
        if suffix in PAPER_EXT and "task" not in name and path.stem.lower() != "case":
            paper_candidates.append(path)
        elif suffix == ".pptx":
            pptx_files.append(path)
        elif suffix == ".json" and name in ("slide_plan.json", "deck_plan.json") and not plan_path:
            plan_path = path
        elif suffix == ".json" and name in ("edit_plan.json", "edits.json", "operations.json") \
                and not edit_plan_path:
            edit_plan_path = path
    priority = {".pdf": 0, ".docx": 1, ".doc": 1, ".md": 2, ".txt": 3}
    if paper_candidates:
        paper_candidates.sort(key=lambda item: priority.get(item.suffix.lower(), 9))
        paper_path = paper_candidates[0]
    for path in pptx_files:
        lowered = path.name.lower()
        if template_path is None and any(hint in lowered for hint in
                                         ("template", "模板", "master", "theme")):
            template_path = path
    for path in pptx_files:
        if path == template_path:
            continue
        if starting_deck is None:
            starting_deck = path
    if template_path is None and len(pptx_files) >= 2:
        template_path = pptx_files[0] if pptx_files[0] != starting_deck else None

    limits: list[str] = []
    sources: list[dict] = []
    for path in [paper_path, template_path, starting_deck]:
        if path and path.exists():
            sources.append({"name": path.name, "sha256": sha256_of(path)})

    paper_json = out_dir / "paper.json"
    if paper_path:
        run_script("extract_paper.py", [str(paper_path), str(out_dir)], log)
        if paper_json.exists():
            run_script("extract_figures.py", [str(paper_path), str(out_dir)], log)
            if plan_path is None and not starting_deck:
                code = run_script("make_plan.py", [str(paper_json), str(out_dir)], log)
                candidate = out_dir / "slide_plan.auto.json"
                if code == 0 and candidate.exists():
                    plan_path = candidate
                    limits.append("no slide_plan.json in the input: an auto-drafted plan "
                                  "(slide_plan.auto.json) from the paper's own sentences was "
                                  "used; review the claims before presenting")
    else:
        limits.append("no paper file in the input; evidence/numbers checked only if a paper "
                      "is supplied")

    deck_path = None
    history = []
    if starting_deck and edit_plan_path:
        code = run_script("deck_edit.py", [str(starting_deck), str(edit_plan_path),
                                           str(out_dir)] +
                          (["--template", str(template_path)] if template_path else []) +
                          (["--plan", str(plan_path)] if plan_path else []), log)
        edit_report_path = out_dir / "edit_report.json"
        if edit_report_path.exists():
            report = json.loads(edit_report_path.read_text(encoding="utf-8"))
            deck_path = out_dir / report.get("deck_out") if report.get("deck_out") else None
            if not report.get("ok"):
                limits.append("edit operation failed: " +
                              str(next((item.get("error") for item in report.get("operations")
                                        if not item.get("ok")), "unknown")))
            shutil.copyfile(starting_deck, out_dir / "starting_deck.pptx") \
                if (out_dir / "starting_deck.pptx").exists() is False else None
    elif starting_deck and not edit_plan_path:
        empty_plan = out_dir / "edit_plan.empty.json"
        empty_plan.write_text(json.dumps({
            "deck": {"file_name": "deck.pptx", "version": "v1",
                     "note": "no edits; layout elements (footer / slide number) normalised"},
            "operations": []}, ensure_ascii=False), encoding="utf-8")
        code = run_script("deck_edit.py", [str(starting_deck), str(empty_plan), str(out_dir)] +
                          (["--template", str(template_path)] if template_path else []) +
                          (["--plan", str(plan_path)] if plan_path else []), log)
        edit_report_path = out_dir / "edit_report.json"
        if edit_report_path.exists():
            report = json.loads(edit_report_path.read_text(encoding="utf-8"))
            deck_path = out_dir / report.get("deck_out") if report.get("deck_out") else None
        if deck_path is None:
            deck_name = starting_deck.name
            shutil.copyfile(starting_deck, out_dir / deck_name)
            deck_path = out_dir / deck_name
        limits.append("no edit_plan.json found: the deck was normalised (layout footer / "
                      "slide-number placeholders) and verified; no content edits")
        # record v0/v1 history for traceability
        versions = out_dir / "versions"
        versions.mkdir(exist_ok=True)
        shutil.copyfile(starting_deck, versions / "v0.pptx")
        history = [{"version": "v0", "file": "versions/v0.pptx",
                    "sha256": sha256_of(starting_deck), "timestamp":
                    dt.datetime.now().isoformat(), "note": "starting deck (unchanged)",
                    "operations": []}]
        (out_dir / "history.json").write_text(json.dumps(history, ensure_ascii=False, indent=1),
                                              encoding="utf-8")
    elif plan_path and not starting_deck:
        paper_arg = str(paper_json) if paper_json.exists() else ""
        if not paper_arg:
            limits.append("building from slide_plan requires paper.json; extraction failed")
        else:
            if template_path:
                run_script("template_profile.py", [str(template_path), str(out_dir)], log)
                code = run_script("adapt_template.py", [str(plan_path), str(template_path),
                                                        str(out_dir / "template_profile.json"),
                                                        str(out_dir)], log)
            else:
                code = run_script("build_deck.py", [str(plan_path), paper_arg, "none",
                                                    str(out_dir)], log)
            if code == 0:
                plan = json.loads(plan_path.read_text(encoding="utf-8"))
                deck_name = (plan.get("deck") or {}).get("file_name") or "deck.pptx"
                deck_path = out_dir / deck_name
                if deck_path.exists():
                    versions = out_dir / "versions"
                    versions.mkdir(exist_ok=True)
                    shutil.copyfile(deck_path, versions / "v1.pptx")
                    report_file = out_dir / "layout_report.json"
                    if not report_file.exists():
                        report_file = out_dir / "build_report.json"
                    records = []
                    if report_file.exists():
                        records = json.loads(report_file.read_text(
                            encoding="utf-8")).get("records", [])
                    history = [{"version": "v1", "file": "versions/v1.pptx",
                                "sha256": sha256_of(deck_path), "slides":
                                len(records) if records else None,
                                "timestamp": dt.datetime.now().isoformat(),
                                "note": "built from slide_plan.json", "operations": []}]
                    (out_dir / "history.json").write_text(
                        json.dumps(history, ensure_ascii=False, indent=1), encoding="utf-8")
    else:
        # extraction only: leave a fillable plan
        limits.append("no slide_plan.json, edit_plan.json or deck found: extraction only")

    validation = None
    layout_audit = None
    effective_plan = out_dir / "slide_plan.effective.json"
    if deck_path and deck_path.exists():
        if effective_plan.exists():
            plan_for_verify = effective_plan
        elif plan_path and Path(plan_path).exists() and Path(plan_path).suffix == ".json" and \
                Path(plan_path) not in (template_path, edit_plan_path):
            plan_for_verify = plan_path
        else:
            plan_for_verify = None
        code = run_script("verify_deck.py", [str(deck_path),
                                              str(paper_json) if paper_json.exists() else "none",
                                              str(plan_for_verify) if plan_for_verify else "none",
                                              str(out_dir)] +
                          (["--template", str(template_path)] if template_path else []), log)
        validation_file = out_dir / "validation.json"
        if validation_file.exists():
            validation = json.loads(validation_file.read_text(encoding="utf-8"))
            for failure in validation.get("failures") or []:
                limits.append("validation: " + failure)
            render = validation.get("render") or {}
            if not render.get("ok"):
                limits.append(render.get("reason") or "render failed")
        if (out_dir / "history.json").exists():
            try:
                history = json.loads((out_dir / "history.json").read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                pass
        elif history:
            (out_dir / "history.json").write_text(json.dumps(history, ensure_ascii=False,
                                                             indent=1), encoding="utf-8")
        if template_path:
            profile_path = out_dir / "template_profile.json"
            if not profile_path.exists():
                run_script("template_profile.py", [str(template_path), str(out_dir)], log)
            run_script("audit_layout.py", [str(deck_path), str(template_path), str(out_dir),
                                           "--profile", str(profile_path)], log)
            if (out_dir / "layout_audit.json").exists():
                layout_audit = json.loads((out_dir / "layout_audit.json").read_text(
                    encoding="utf-8"))
                for problem in layout_audit.get("problems") or []:
                    limits.append("layout: " + problem)

    (out_dir / "run.log").write_text("\n".join(log) + "\n", encoding="utf-8")
    contract = case.get("output_contract") or {}
    fields = list(contract.keys()) if isinstance(contract, dict) else (
        [str(item) for item in contract] if isinstance(contract, list) else [])
    results = map_contract(fields) if fields else {}
    results.update({"deck": deck_path.name if deck_path else None,
                    "history": "history.json", "versions": "versions/",
                    "evidence_map": "evidence_map.json" if (out_dir / "evidence_map.json").exists()
                    else None,
                    "template_profile": "template_profile.json" if (out_dir / "template_profile.json").exists() else None,
                    "layout_report": "layout_report.json" if (out_dir / "layout_report.json").exists() else None,
                    "layout_audit": "layout_audit.json" if (out_dir / "layout_audit.json").exists() else None,
                    "effective_plan": "slide_plan.effective.json" if (out_dir / "slide_plan.effective.json").exists() else None,
                    "validation": "validation.json", "report": "report.md", "paper": "paper.json",
                    "render": "render/", "log": "run.log"})
    ok = bool(deck_path and validation and validation.get("ok") and
              (layout_audit is None or layout_audit.get("ok")))
    status = "success" if ok else ("partial" if deck_path or paper_json.exists() else "failed")
    result = {"schema": "deck-skill/result/1.0", "case_id": case_id, "status": status,
              "output_contract": case.get("output_contract"), "results": results,
              "inputs": {"paper": paper_path.name if paper_path else None,
                         "template": template_path.name if template_path else None,
                         "starting_deck": starting_deck.name if starting_deck else None,
                         "slide_plan": plan_path.name if plan_path else None,
                         "edit_plan": edit_plan_path.name if edit_plan_path else None},
              "deck": {"file": deck_path.name if deck_path else None,
                       "slides": (validation or {}).get("n_slides"),
                       "versions": [item.get("version") for item in history]},
              "validation": validation, "layout_audit": layout_audit,
              "limits": limits, "sources": sources,
              "run": {"started": started.isoformat(),
                      "seconds": round((dt.datetime.now() - started).total_seconds(), 2),
                      "tool": "deck-skill/1.0"}}
    (out_dir / "result.json").write_text(json.dumps(jsonable(result), ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    print(json.dumps({"status": status, "deck": result["deck"]["file"],
                      "slides": result["deck"]["slides"], "versions": result["deck"]["versions"],
                      "limits": limits[:5]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
