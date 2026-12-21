#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Entry point: content → target template adaptation → template/consistency audit.

Usage:
    python run_case.py --input /input --out /app/output

Chain
  1. discover paper (pdf/docx/md/txt), template (.pptx), slide_plan.json or a starting deck;
  2. extract the paper → paper.json/paper.md (for evidence and number checks);
  3. profile the template → template_profile.json (layouts, placeholders, theme fonts/colours);
  4. if needed convert a starting deck to slide_plan.json (deck_to_plan.py);
  5. adapt the content into the template (adapt_template.py) → deck.pptx + layout_report.json;
  6. verify (template audit, overflow, evidence, numbers, notes, render) and
     audit the layout consistency + export/PPTX agreement (audit_layout.py);
  7. write result.json with case_id, the output_contract mapping and all limits.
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
    ("template", "template_profile.json"), ("模板", "template_profile.json"),
    ("layout", "layout_report.json"), ("版式", "layout_report.json"),
    ("evidence", "evidence_map.json"), ("证据", "evidence_map.json"),
    ("valid", "validation.json"), ("audit", "layout_audit.json"),
    ("检查", "validation.json"), ("report", "report.md"), ("报告", "report.md"),
    ("render", "render/"), ("pdf", "render/"), ("paper", "paper.json"), ("log", "run.log"),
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
        out[field] = {"file": target, "note": f"produced by the template adaptation skill ({field})"}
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

    paper = None
    template = args.template
    plan = args.plan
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
        elif suffix == ".json" and name in ("slide_plan.json", "deck_plan.json"):
            plan = path
    priority = {".pdf": 0, ".docx": 1, ".doc": 1, ".md": 2, ".txt": 3}
    if paper_candidates:
        paper_candidates.sort(key=lambda item: priority.get(item.suffix.lower(), 9))
        paper = paper_candidates[0]
    for path in pptx_files:
        lowered = path.name.lower()
        if template is None and any(hint in lowered for hint in
                                    ("template", "模板", "master", "theme")):
            template = path
    if template is None and pptx_files:
        template = pptx_files[0]
    starting_deck = next((path for path in pptx_files if path != template), None)

    limits: list[str] = []
    sources = []
    for path in [paper, template, starting_deck]:
        if path and Path(path).exists():
            sources.append({"name": Path(path).name, "sha256": sha256_of(Path(path))})
    if paper:
        run_script("extract_paper.py", [str(paper), str(out_dir)], log)
    else:
        limits.append("no paper in the input: evidence and numbers are not checked")
    if template is None:
        limits.append("no template pptx found in the input: cannot adapt to a template")
    else:
        run_script("template_profile.py", [str(template), str(out_dir)], log)

    if plan is None and starting_deck is not None:
        run_script("deck_to_plan.py", [str(starting_deck), str(out_dir)], log)
        candidate = out_dir / "slide_plan.json"
        if candidate.exists():
            plan = candidate
            limits.append("no slide_plan.json in the input: the plan was derived from the "
                          "starting deck (text and notes only; picture paths must be supplied "
                          "to re-insert images)")
    if plan is None:
        limits.append("no slide content found (neither slide_plan.json nor a starting deck)")

    deck_path = None
    validation = None
    layout_audit = None
    if plan is not None and template is not None:
        profile_path = out_dir / "template_profile.json"
        code = run_script("adapt_template.py", [str(plan), str(template),
                                                str(profile_path) if profile_path.exists()
                                                else "none", str(out_dir)], log)
        if code == 0:
            plan_data = json.loads(Path(plan).read_text(encoding="utf-8"))
            deck_name = (plan_data.get("deck") or {}).get("file_name") or "deck.pptx"
            deck_path = out_dir / deck_name
        else:
            limits.append("adapt_template.py failed: deck not produced")
        if deck_path and deck_path.exists():
            effective = out_dir / "slide_plan.effective.json"
            verify_plan = effective if effective.exists() else Path(plan)
            run_script("verify_deck.py", [str(deck_path),
                                          str(out_dir / "paper.json")
                                          if (out_dir / "paper.json").exists() else "none",
                                          str(verify_plan), str(out_dir), "--template",
                                          str(template)], log)
            if (out_dir / "validation.json").exists():
                validation = json.loads((out_dir / "validation.json").read_text(encoding="utf-8"))
                for failure in validation.get("failures") or []:
                    limits.append("validation: " + failure)
                render = validation.get("render") or {}
                if not render.get("ok"):
                    limits.append(render.get("reason") or "render failed")
            run_script("audit_layout.py", [str(deck_path), str(template), str(out_dir),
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
    plan_name = "slide_plan.effective.json" if (out_dir / "slide_plan.effective.json").exists() \
        else (Path(plan).name if plan else None)
    results.update({"plan": plan_name, "effective_plan": plan_name,
                    "deck": deck_path.name if deck_path else None,
                    "template_profile": "template_profile.json", "layout_report": "layout_report.json",
                    "layout_audit": "layout_audit.json" if layout_audit else None,
                    "evidence_map": "evidence_map.json" if (out_dir / "evidence_map.json").exists()
                    else None, "validation": "validation.json", "report": "report.md",
                    "paper": "paper.json", "render": "render/", "log": "run.log"})
    ok = bool(deck_path and validation and validation.get("ok") and layout_audit and
              layout_audit.get("ok"))
    status = "success" if ok else ("partial" if deck_path else "failed")
    result = {"schema": "template-adapt/result/1.0", "case_id": case_id, "status": status,
              "output_contract": case.get("output_contract"), "results": results,
              "inputs": {"paper": paper.name if paper else None,
                         "template": template.name if template else None,
                         "starting_deck": starting_deck.name if starting_deck else None,
                         "plan": Path(plan).name if plan else None},
              "layout_report": json.loads((out_dir / "layout_report.json").read_text(
                  encoding="utf-8")) if (out_dir / "layout_report.json").exists() else None,
              "deck": {"file": deck_path.name if deck_path else None,
                       "slides": (validation or {}).get("n_slides"),
                       "layouts": (layout_audit or {}).get("slides_detail") and
                       sorted({item["layout"] for item in layout_audit["slides_detail"]})},
              "validation": validation, "layout_audit": layout_audit,
              "limits": limits, "sources": sources,
              "run": {"started": started.isoformat(),
                      "seconds": round((dt.datetime.now() - started).total_seconds(), 2),
                      "tool": "template-adapt/1.0"}}
    (out_dir / "result.json").write_text(json.dumps(jsonable(result), ensure_ascii=False,
                                                    indent=1), encoding="utf-8")
    print(json.dumps({"status": status, "deck": result["deck"]["file"],
                      "slides": result["deck"]["slides"],
                      "feedback": limits[:5]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
