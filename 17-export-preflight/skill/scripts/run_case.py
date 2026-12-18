#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Discover the export case in --input and run export_artwork.py on it.

Usage:
    python run_case.py --input /input --out /app/output
    python run_case.py --input /input --out /app/output --requirements requirements.json

Discovery:
  * requirements JSON: a *.json (not case.json) with export keys such as file_name / format /
    dpi / size / color_mode / compression / font / transparency / line_width / max_file_size;
    a nested {"requirements": {...}} / {"spec": {...}} wrapper is unwrapped too;
  * plot script: a *.py defining make_figure (first match), else the only .py besides case files.

Then it calls export_artwork.py <requirements> <plot script> <output_dir>, and makes sure
result.json exists with case_id and the output_contract fields mapped to actual files.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REQ_KEYS = ("file_name", "filename", "format", "file_format", "dpi", "resolution", "color_mode",
            "colour_mode", "color", "colorspace", "compression", "font", "fonts", "font_family",
            "transparency", "line_width", "linewidth", "max_file_size", "max_file_size_kb",
            "max_file_size_mb", "figure_size", "size", "physical_size", "vector", "embed_fonts",
            "width", "height", "bit_depth")
WRAPPERS = ("requirements", "requirement", "spec", "specification", "config", "export",
            "artwork", "params", "settings")


def looks_like_requirements(payload) -> bool:
    if not isinstance(payload, dict):
        return False
    for wrapper in WRAPPERS:
        inner = payload.get(wrapper)
        if isinstance(inner, dict) and looks_like_requirements(inner):
            return True
    return any(key in payload for key in REQ_KEYS)


def discovery(input_dir: Path) -> dict:
    requirements = []
    scripts = []
    for path in sorted(input_dir.rglob("*")):
        if not path.is_file():
            continue
        suffix = path.suffix.lower()
        name = path.name.lower()
        if suffix == ".json" and name not in ("case.json", "preflight.json", "result.json"):
            try:
                payload = json.loads(path.read_text(encoding="utf-8", errors="replace"))
            except Exception:  # noqa: BLE001
                continue
            if looks_like_requirements(payload):
                score = 0
                if "requirement" in name or "要求" in name or "spec" in name:
                    score += 2
                if "file_name" in payload or "format" in payload:
                    score += 1
                requirements.append((score, path))
        elif suffix == ".py" and name != "run_case.py":
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except Exception:  # noqa: BLE001
                continue
            if "make_figure" in text:
                scripts.append((2, path))
            elif "def " in text and "preflight" not in name:
                scripts.append((1, path))
    requirements.sort(key=lambda item: (-item[0], item[1].name))
    scripts.sort(key=lambda item: (-item[0], item[1].name))
    return {"requirements": [path for _, path in requirements],
            "plots": [path for _, path in scripts]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=Path("/input"))
    parser.add_argument("--out", type=Path, default=Path("/app/output"))
    parser.add_argument("--requirements", type=Path, default=None)
    parser.add_argument("--plot", type=Path, default=None)
    args = parser.parse_args(argv)

    input_dir = args.input if args.input.exists() else Path("/app/input")
    out_dir = args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    found = discovery(input_dir)
    requirements = args.requirements or (found["requirements"][0] if found["requirements"]
                                         else None)
    plot = args.plot or (found["plots"][0] if found["plots"] else None)
    case = {}
    case_path = input_dir / "case.json"
    if case_path.exists():
        try:
            case = json.loads(case_path.read_text(encoding="utf-8", errors="replace"))
        except Exception:  # noqa: BLE001
            case = {}
    case_id = str(case.get("case_id") or case.get("id") or input_dir.name or "case")
    summary: dict = {"case_id": case_id, "requirements": requirements.name if requirements
                     else None, "plot": plot.name if plot else None,
                     "requirements_candidates": [path.name for path in found["requirements"]],
                     "plot_candidates": [path.name for path in found["plots"]]}
    if requirements is None or plot is None:
        result = {"schema": "export-artwork/result/1.0", "case_id": case_id, "status": "failed",
                  "output_contract": case.get("output_contract"),
                  "results": {}, "limits": [
                      "no requirements JSON found" if requirements is None else
                      "no plot script with make_figure found" if plot is None else ""],
                  "discovery": summary}
        (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1),
                                             encoding="utf-8")
        print(json.dumps({"status": "failed", **summary}, ensure_ascii=False))
        return 1
    process = subprocess.run([sys.executable, str(HERE / "export_artwork.py"), str(requirements),
                              str(plot), str(out_dir)], capture_output=True, text=True,
                             encoding="utf-8", errors="replace")
    summary["export_stdout"] = process.stdout.strip()[-1200:]
    summary["export_stderr"] = process.stderr.strip()[-1200:]
    summary["export_exit"] = process.returncode
    (out_dir / "run.log").write_text(
        f"$ export_artwork.py {requirements.name} {plot.name} {out_dir} -> exit "
        f"{process.returncode}\n{process.stdout}\n{process.stderr}\n", encoding="utf-8")
    # make sure result.json exists and carries case_id + contract fields even if the
    # exporter failed before writing it
    result_path = out_dir / "result.json"
    if not result_path.exists():
        failed = {"schema": "export-artwork/result/1.0", "case_id": case_id, "status": "failed",
                  "output_contract": case.get("output_contract"), "results": {},
                  "limits": ["export_artwork.py did not write result.json"], "discovery": summary}
        result_path.write_text(json.dumps(failed, ensure_ascii=False, indent=1), encoding="utf-8")
    else:
        try:
            result = json.loads(result_path.read_text(encoding="utf-8"))
            result.setdefault("case_id", case_id)
            result["discovery"] = summary
            contract = case.get("output_contract") or {}
            fields = list(contract.keys()) if isinstance(contract, dict) else (
                [str(item) for item in contract] if isinstance(contract, list) else [])
            results = result.setdefault("results", {})
            preflight = out_dir / "preflight.json"
            exported = result.get("preflight", {}).get("file") if isinstance(
                result.get("preflight"), dict) else None
            if not exported:
                for path in out_dir.iterdir():
                    if path.suffix.lower() in (".tiff", ".tif", ".pdf", ".eps"):
                        exported = path.name
                        break
            for field in fields:
                if field in results:
                    continue
                lowered = field.lower()
                if "preflight" in lowered or "check" in lowered or "核对" in field or \
                        "报告" in field:
                    artifact = "preflight.json"
                elif any(hint in lowered for hint in ("file", "image", "figure", "export")) or \
                        any(hint in field for hint in ("文件", "图稿")):
                    artifact = exported
                else:
                    artifact = "preflight.json"
                results[field] = {"file": artifact,
                                  "note": f"produced by export_artwork.py ({field})"}
            result_path.write_text(json.dumps(result, ensure_ascii=False, indent=1),
                                   encoding="utf-8")
        except Exception as error:  # noqa: BLE001
            summary["result_repair_error"] = str(error)[:200]
    print(json.dumps({"status": (json.loads(result_path.read_text(encoding="utf-8")).get("status")
                                 if result_path.exists() else "failed"), **summary},
                     ensure_ascii=False))
    return process.returncode


if __name__ == "__main__":
    raise SystemExit(main())
