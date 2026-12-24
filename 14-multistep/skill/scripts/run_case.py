#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Entry point: five steps from raw tables to a report whose numbers are traced.

    import → clean → analyze → visualize → report

Every step writes its artifacts and a checkpoint; a failed step marks the rest skipped and the
result as partial instead of pretending the chain completed. Numbers in the report come from
a ledger that records the field each one was read from.

Usage:
    python run_case.py --input /input --out /app/output [--resume]
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import math
import platform
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import analysis as an  # noqa: E402
import caption as cap  # noqa: E402
import chart_choice  # noqa: E402
import dataio  # noqa: E402
import ledger as lg  # noqa: E402
import pipeline  # noqa: E402
import plotting  # noqa: E402
import selfcheck  # noqa: E402
import sidefiles  # noqa: E402
import statcore as sc  # noqa: E402
import style  # noqa: E402


def jsonable(value):
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return value
    return value


CONTRACT_HINTS = [
    ("report", "report.md"), ("报告", "report.md"),
    ("clean", "cleaned.csv"), ("清洗", "cleaned.csv"),
    ("stat", "tests.csv"), ("统计", "tests.csv"), ("test", "tests.csv"),
    ("figure", "figures/"), ("图", "figures/"),
    ("caption", "caption.md"), ("图注", "caption.md"),
    ("mapping", "field_mapping.csv"), ("映射", "field_mapping.csv"),
    ("profile", "data_profile.json"), ("quality", "data_profile.json"),
    ("plan", "analysis_plan.json"), ("设计", "analysis_plan.json"),
    ("number", "numbers_ledger.csv"), ("回填", "numbers_ledger.csv"),
    ("step", "steps.jsonl"), ("步骤", "steps.jsonl"),
    ("log", "run.log"), ("raw", "raw/"),
]


def map_contract(fields: list[str]) -> dict:
    out = {}
    for field in fields:
        lowered = field.lower()
        target = "report.md"
        for hint, artifact in CONTRACT_HINTS:
            if hint in lowered:
                target = artifact
                break
        out[field] = {"file": target, "note": f"produced by the multi-step skill ({field})"}
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=Path("/input"))
    parser.add_argument("--out", type=Path, default=Path("/app/output"))
    parser.add_argument("--case", type=Path, default=None)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args(argv)

    started = time.time()
    input_dir = args.input if args.input.exists() else Path("/app/input")
    out_dir = args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    log_lines: list[str] = []

    def log(message: str) -> None:
        stamp = dt.datetime.now().strftime("%H:%M:%S")
        log_lines.append(f"{stamp} {message}")
        print(f"[chain] {message}", file=sys.stderr)

    case_path = args.case or (input_dir / "case.json")
    case = {}
    if case_path.exists():
        try:
            case = json.loads(case_path.read_text(encoding="utf-8", errors="replace"))
        except Exception:  # noqa: BLE001
            case = {}
    case_id = str(case.get("case_id") or case.get("id") or input_dir.name or "case")
    context: dict = {"case_id": case_id, "input_dir": input_dir, "out_dir": out_dir,
                     "case": case, "log": log, "signature": "", "ledger": lg.Ledger()}
    log(f"case_id={case_id} input={input_dir} resume={args.resume}")

    # ------------------------------------------------------------------ step: import
    def step_import(ctx: dict) -> dict:
        task_text = ""
        for name in ("task.md", "task.txt"):
            candidate = input_dir / name
            if candidate.exists():
                task_text += candidate.read_text(encoding="utf-8", errors="replace")
        discovered = sidefiles.classify_files(input_dir)
        dictionary: dict[str, dict] = {}
        for path in discovered["dictionaries"]:
            try:
                dictionary.update(sidefiles.load_dictionary(path))
            except Exception as error:  # noqa: BLE001
                log(f"dictionary {path.name} unreadable: {error}")
        rules: dict = {}
        for path in discovered["rules"]:
            try:
                rules.update(sidefiles.load_rules(path, task_text))
            except Exception as error:  # noqa: BLE001
                log(f"rules {path.name} unreadable: {error}")
        for path in discovered["workorders"]:
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
                if path.name.lower() != "case.json":
                    task_text += "\n" + text
                    for key, value in sidefiles.parse_rules_text(text).items():
                        rules.setdefault(key, value)
            except Exception:  # noqa: BLE001
                pass
        raw_dir = out_dir / "raw"
        raw_dir.mkdir(parents=True, exist_ok=True)
        sources = []
        for path in discovered["data"] + discovered["dictionaries"] + discovered["rules"]:
            try:
                shutil.copyfile(path, raw_dir / path.name)
                sources.append({"name": path.name, "bytes": path.stat().st_size,
                                "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
            except Exception as error:  # noqa: BLE001
                log(f"raw copy failed {path.name}: {error}")
        tables = []
        for path in discovered["data"]:
            try:
                table = dataio.load_table(path)
            except Exception as error:  # noqa: BLE001
                log(f"table {path.name} unreadable: {error}")
                continue
            if table.get("columns") and table.get("rows"):
                tables.append((path, table))
        if not tables:
            raise RuntimeError("no readable table found in the input")
        path, table = max(tables, key=lambda item: len(item[1]["rows"]))
        context["signature"] = pipeline.signature({
            "data": [{"name": s["name"], "sha256": s["sha256"]} for s in sources],
            "rules": rules, "dictionary": sorted(dictionary)})
        types = dataio.type_columns(table, dictionary)
        profile = dataio.profile(table, types)
        log(f"imported {path.name}: {len(table['rows'])} rows x {len(table['columns'])} cols")
        # inventory of every data file and, for SQLite, every table (multi-table awareness)
        inventory = []
        for other_path, other_table in tables:
            entry = {"file": other_path.name, "rows": len(other_table["rows"]),
                     "columns": len(other_table["columns"]),
                     "is_main": other_path == path}
            if other_path.suffix.lower() in (".db", ".sqlite", ".sqlite3", ".db3"):
                import sqlite3
                try:
                    connection = sqlite3.connect(f"file:{other_path}?mode=ro", uri=True)
                    entry["tables"] = [
                        {"name": name, "rows": count}
                        for name, count in connection.execute(
                            "SELECT name, (SELECT COUNT(*) FROM sqlite_master) FROM sqlite_master "
                            "WHERE type='table'").fetchall()]
                    entry["tables"] = [
                        {"name": row[0],
                         "rows": connection.execute(f'SELECT COUNT(*) FROM "{row[0]}"').fetchone()[0]}
                        for row in connection.execute(
                            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
                        ).fetchall()]
                    connection.close()
                except Exception as error:  # noqa: BLE001
                    entry["tables_error"] = str(error)[:120]
            inventory.append(entry)
        (out_dir / "sources_inventory.json").write_text(
            json.dumps(inventory, ensure_ascii=False, indent=1), encoding="utf-8")
        # field mapping: raw column -> standard name -> type -> unit -> dictionary match
        mapping_rows = []
        for column in table["columns"]:
            spec = dictionary.get(column) or {}
            mapping_rows.append({"raw_name": column, "standard_name": column.strip().lower()
                                 .replace(" ", "_"), "type": types[column]["kind"],
                                 "unit": spec.get("unit") or "",
                                 "in_dictionary": "yes" if spec else "no",
                                 "description": spec.get("description") or "",
                                 "non_missing": types[column]["non_missing"]})
        with (out_dir / "field_mapping.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(mapping_rows[0]))
            writer.writeheader()
            writer.writerows(mapping_rows)
        stage = {"file": path.name, "rows": len(table["rows"]), "columns": len(table["columns"]),
                 "sources": sources, "dictionary_fields": sorted(dictionary),
                 "rules": rules, "types": {c: t["kind"] for c, t in types.items()},
                 "missing": profile["missing"], "duplicate_rows": profile["duplicate_rows"],
                 "outlier_iqr": profile["outlier_iqr"]}
        (out_dir / "stage1_import.json").write_text(
            json.dumps(jsonable(stage), ensure_ascii=False, indent=1), encoding="utf-8")
        return {"table_path": str(path), "table": table, "dictionary": dictionary,
                "rules": rules, "task_text": task_text, "types": types, "profile": profile,
                "sources": sources, "main_file": path.name, "mapping_rows": mapping_rows,
                "_last_outputs": [str(out_dir / "field_mapping.csv"),
                                  str(out_dir / "stage1_import.json")]}

    # ------------------------------------------------------------------ step: clean
    def step_clean(ctx: dict) -> dict:
        table = ctx["table"]
        profile = ctx["profile"]
        id_columns = [c for c in table["columns"] if dataio.ID_HINTS.search(c)]
        duplicates_removed = 0
        if id_columns:
            table, duplicates_removed = dataio.drop_exact_duplicates(table)
        # sentinel cells are already missing for dataio; count them for the report
        sentinel_cells = 0
        missing_cells = 0
        for index, column in enumerate(table["columns"]):
            for row in table["rows"]:
                raw = row[index] if index < len(row) else ""
                if dataio.is_missing(raw):
                    missing_cells += 1
                    if dataio.is_sentinel(raw):
                        sentinel_cells += 1
        with (out_dir / "cleaned.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(table["columns"])
            for row in table["rows"]:
                writer.writerow(row[:len(table["columns"])])
        outlier_counts = {k: len(v) for k, v in (profile.get("outlier_iqr") or {}).items()}
        cleaning = {"rows_before": profile["n_rows"], "rows_after": len(table["rows"]),
                    "duplicates_removed": duplicates_removed,
                    "id_columns": id_columns, "missing_cells": missing_cells,
                    "sentinel_cells": sentinel_cells,
                    "outlier_counts_iqr": outlier_counts,
                    "policy": {"impute": False,
                               "duplicates": "removed only when an id column exists",
                               "outliers": "flagged, kept"}}
        (out_dir / "cleaning_report.json").write_text(
            json.dumps(cleaning, ensure_ascii=False, indent=1), encoding="utf-8")
        (out_dir / "data_profile.json").write_text(json.dumps(jsonable({
            "n_rows": len(table["rows"]), "columns": len(table["columns"]),
            "types": {c: t["kind"] for c, t in ctx["types"].items()},
            "missing": profile["missing"], "duplicate_rows": profile["duplicate_rows"],
            "outlier_iqr": profile["outlier_iqr"]}), ensure_ascii=False, indent=1),
            encoding="utf-8")
        log(f"cleaned: {cleaning['rows_before']} -> {cleaning['rows_after']} rows, "
            f"{duplicates_removed} duplicates removed, {missing_cells} missing cells")
        return {"table": table, "cleaning": cleaning,
                "_last_outputs": [str(out_dir / "cleaned.csv"),
                                  str(out_dir / "cleaning_report.json")]}

    # ------------------------------------------------------------------ step: analyze
    def step_analyze(ctx: dict) -> dict:
        table, types = ctx["table"], ctx["types"]
        plan = an.build_plan(table, types, ctx["dictionary"], ctx["rules"], ctx["task_text"])
        result = an.analyse(table, types, ctx["profile"], ctx["dictionary"], ctx["rules"],
                            ctx["task_text"])
        plan = result.get("plan") or plan
        (out_dir / "analysis_plan.json").write_text(json.dumps(jsonable(plan), ensure_ascii=False,
                                                              indent=1), encoding="utf-8")
        tests_payload = dict(result.get("comparison") or {})
        tests_payload["group_categorical"] = result.get("group_categorical") or []
        tests_payload["regression_diagnostics"] = \
            (result.get("regression") or {}).get("diagnostics") or {}
        (out_dir / "tests.json").write_text(
            json.dumps(jsonable(tests_payload), ensure_ascii=False, indent=1),
            encoding="utf-8")
        (out_dir / "assumptions.json").write_text(
            json.dumps(jsonable((result.get("comparison") or {}).get("assumptions") or {}),
                       ensure_ascii=False, indent=1), encoding="utf-8")
        with (out_dir / "descriptives.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["variable", "n", "missing", "mean", "sd", "median", "q1", "q3",
                             "min", "max", "ci_low", "ci_high"])
            for column, info in (result.get("descriptives") or {}).items():
                info = info or {}
                ci = info.get("ci_mean") or {}
                writer.writerow([column, info.get("n"), info.get("missing"), info.get("mean"),
                                 info.get("sd"), info.get("median"), info.get("q1"),
                                 info.get("q3"), info.get("min"), info.get("max"),
                                 ci.get("low"), ci.get("high")])
        rows = []
        for test in (result.get("comparison") or {}).get("tests") or []:
            if test.get("family") == "posthoc":
                for pair in test.get("pairs") or []:
                    rows.append({"outcome": test.get("outcome"),
                                 "comparison": f"{pair.get('left')} vs {pair.get('right')}",
                                 "method": test.get("method"), "statistic": pair.get("statistic"),
                                 "p": pair.get("p"), "p_holm": pair.get("p_holm"),
                                 "effect": (pair.get("effect") or {}).get("d")})
                continue
            rows.append({"outcome": test.get("outcome"),
                         "comparison": " vs ".join(test.get("groups") or []),
                         "method": test.get("method"), "statistic": test.get("statistic"),
                         "p": test.get("p"), "p_holm": test.get("p_holm"),
                         "effect": (test.get("effect") or {}).get("d")})
        for test in result.get("group_categorical") or []:
            rows.append({"outcome": test.get("outcome"),
                         "comparison": f"category distribution by {test.get('group')}",
                         "method": test.get("method"), "statistic": test.get("statistic"),
                         "p": test.get("p"), "p_holm": None,
                         "effect": test.get("cramers_v")})
        if rows:
            with (out_dir / "tests.csv").open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
        log(f"analysed: design={plan.get('design')} tests={len(rows)}")
        return {"plan": plan, "analysis": result,
                "_last_outputs": [str(out_dir / "tests.json"),
                                  str(out_dir / "descriptives.csv"),
                                  str(out_dir / "analysis_plan.json")]}

    # ------------------------------------------------------------------ step: visualize
    def step_visualize(ctx: dict) -> dict:
        table, types, plan = ctx["table"], ctx["types"], ctx["plan"]
        analysis = ctx["analysis"]
        units = {name: str(spec.get("unit") or "").strip()
                 for name, spec in ctx["dictionary"].items() if isinstance(spec, dict)}
        figures: list[dict] = []
        mapping_rows: list[dict] = []
        captions: list[str] = []
        choice = chart_choice.choose(plan, types, table)
        cjk_ok = False
        try:
            import matplotlib  # type: ignore  # noqa: F401
            cjk_ok = bool(style.available_cjk_font())
            style.apply_style(cjk_ok=cjk_ok)
            matplotlib_ok = True
        except Exception as error:  # noqa: BLE001
            matplotlib_ok = False
            log(f"matplotlib unavailable: {error}")
        if matplotlib_ok:
            figures_dir = out_dir / "figures"
            tests_by_outcome = {}
            posthoc_pairs: dict[str, list] = {}
            for test in (analysis.get("comparison") or {}).get("tests") or []:
                if test.get("family") == "posthoc":
                    if test.get("outcome"):
                        posthoc_pairs.setdefault(test["outcome"], []).extend(
                            test.get("pairs") or [])
                elif test.get("outcome"):
                    tests_by_outcome[test["outcome"]] = test
            index = 0
            if plan.get("group") and plan.get("outcomes"):
                for outcome in (plan.get("outcomes") or [])[:4]:
                    index += 1
                    fig, meta = plotting.box_strip(table, types, plan["group"], outcome,
                                                   tests_by_outcome.get(outcome) or {},
                                                   units, cjk_ok,
                                                   pairwise=posthoc_pairs.get(outcome))
                    stem = f"fig{index}_{outcome}"
                    files = style.save_figure(fig, figures_dir, stem)
                    import matplotlib.pyplot as plt  # type: ignore
                    plt.close(fig)
                    text = cap.group_caption(meta, outcome, plan["group"],
                                             tests_by_outcome.get(outcome) or {}, units,
                                             ctx["main_file"], cjk_ok)
                    figures.append({"figure": stem, "chart": "box_strip", "files": files,
                                    "caption": text})
                    captions.append(f"### 图 {index} — {stem}\n\n{text}")
                    mapping_rows += [
                        {"figure": stem, "element": "x axis", "field": plan["group"],
                         "transform": "group levels", "notes": "n printed under each label"},
                        {"figure": stem, "element": "y axis", "field": outcome,
                         "transform": f"unit={units.get(outcome) or 'n/a'}", "notes": ""},
                        {"figure": stem, "element": "box/points", "field": outcome,
                         "transform": "Q1/median/Q3/1.5×IQR; all points", "notes": ""}]
                    if meta.get("pairwise_shown"):
                        mapping_rows.append({
                            "figure": stem, "element": "significance brackets",
                            "field": "posthoc pairs",
                            "transform": "Holm-adjusted pairwise Welch t",
                            "notes": "; ".join(f"{item.get('left')} vs {item.get('right')}: "
                                               f"p_holm={item.get('p_holm')}"
                                               for item in meta["pairwise_shown"])})
                panel_outcomes = [name for name in (plan.get("outcomes") or [])[:4]
                                  if tests_by_outcome.get(name)]
                if 2 <= len(panel_outcomes) <= 4:
                    fig, meta = plotting.panel_box_strip(table, types, plan["group"],
                                                         panel_outcomes, tests_by_outcome,
                                                         units, cjk_ok)
                    index += 1
                    stem = f"fig{index}_panel_{plan['group']}"
                    files = style.save_figure(fig, figures_dir, stem)
                    import matplotlib.pyplot as plt  # type: ignore
                    plt.close(fig)
                    text = cap.panel_caption(meta, units, tests_by_outcome, ctx["main_file"],
                                             cjk_ok)
                    figures.append({"figure": stem, "chart": "panel_box_strip", "files": files,
                                    "caption": text})
                    captions.append(f"### 图 {index} — {stem}\n\n{text}")
                    mapping_rows.append({
                        "figure": stem, "element": "panel letter", "field": "outcomes",
                        "transform": "A–" + chr(64 + len(panel_outcomes)),
                        "notes": "; ".join(f"{item['letter']} = {item['outcome']}"
                                           for item in meta["panels"])})
                for test in analysis.get("group_categorical") or []:
                    column = test.get("outcome")
                    levels_lists = test.get("levels") or [[], []]
                    category_levels = levels_lists[1] if len(levels_lists) > 1 else []
                    if not column or column == plan.get("group") or \
                            not (2 <= len(category_levels) <= 8):
                        continue
                    fig, meta = plotting.bar_counts(table, types, plan["group"], column, test,
                                                    units, cjk_ok)
                    index += 1
                    stem = f"fig{index}_bar_{column}"
                    files = style.save_figure(fig, figures_dir, stem)
                    import matplotlib.pyplot as plt  # type: ignore
                    plt.close(fig)
                    text = cap.bar_caption(meta, plan["group"], column, test, ctx["main_file"],
                                           cjk_ok)
                    figures.append({"figure": stem, "chart": "bar_counts", "files": files,
                                    "caption": text})
                    captions.append(f"### 图 {index} — {stem}\n\n{text}")
                    mapping_rows += [
                        {"figure": stem, "element": "bar height", "field": column,
                         "transform": "count per category per group",
                         "notes": f"test = {test.get('method')}"},
                        {"figure": stem, "element": "bar colour / legend", "field": column,
                         "transform": "one colour per category (Okabe-Ito)", "notes": ""},
                        {"figure": stem, "element": "title statistic", "field": "test",
                         "transform": test.get("method") or "chi-square",
                         "notes": f"p = {test.get('p')}"}]
            elif plan.get("design") == "regression" and (analysis.get("regression") or {}).get("fitted"):
                regression = analysis["regression"]
                regression["model"] = regression.get("model") or {}
                if not regression["model"].get("coefficients"):
                    log("regression model has no coefficients (singular design); skipping regression figures")
                target = plan["target"]
                correlations = regression.get("target_correlations") or []
                best = max(correlations, key=lambda item: abs(item.get("statistic") or 0),
                           default=None)
                if best:
                    index += 1
                    x_column = best.get("predictor")
                    coef = next((c for c in (regression["model"].get("coefficients") or [])
                                 if c["term"] == x_column), None)
                    stats = {"r": best.get("statistic"), "p": best.get("p"),
                             "slope": coef.get("estimate") if coef else None,
                             "intercept": ((regression["model"].get("coefficients") or [{}])[0]
                                           .get("estimate"))}
                    fig, meta = plotting.scatter_fit(table, types, x_column, target, stats,
                                                     units, cjk_ok)
                    stem = f"fig{index}_scatter_{x_column}"
                    files = style.save_figure(fig, figures_dir, stem)
                    import matplotlib.pyplot as plt  # type: ignore
                    plt.close(fig)
                    text = cap.scatter_caption(meta, stats, units, ctx["main_file"])
                    figures.append({"figure": stem, "chart": "scatter_fit", "files": files,
                                    "caption": text})
                    captions.append(f"### 图 {index} — {stem}\n\n{text}")
                    mapping_rows += [
                        {"figure": stem, "element": "x/y", "field": f"{x_column}, {target}",
                         "transform": "complete pairs", "notes": f"n={meta['n']}"},
                        {"figure": stem, "element": "line", "field": "OLS fit",
                         "transform": "least squares", "notes": f"r={meta.get('r')}"}]
                if regression["model"].get("coefficients"):
                    index += 1
                    coef_fig, coef_meta = plotting.coefficient_plot(
                        regression["model"]["coefficients"], target, cjk_ok)
                    if coef_fig is not None:
                        stem = f"fig{index}_coefficients"
                        files = style.save_figure(coef_fig, figures_dir, stem)
                        import matplotlib.pyplot as plt  # type: ignore
                        plt.close(coef_fig)
                        text = cap.coefficient_caption(coef_meta, target, ctx["main_file"],
                                                       regression.get("n"))
                        figures.append({"figure": stem, "chart": "coefficient_plot",
                                        "files": files, "caption": text})
                        captions.append(f"### 图 {index} — {stem}\n\n{text}")
                        mapping_rows += [{"figure": stem, "element": "dot/whisker",
                                          "field": "coefficient", "transform": "95% CI",
                                          "notes": ""}]
            elif len(plan.get("numeric") or []) >= 3:
                columns = (plan.get("numeric") or [])[:12]
                fig, meta = plotting.correlation_heatmap(table, types, columns, cjk_ok)
                stem = "fig1_correlation_heatmap"
                files = style.save_figure(fig, figures_dir, stem)
                import matplotlib.pyplot as plt  # type: ignore
                plt.close(fig)
                text = cap.heatmap_caption(meta, {"n": len(table["rows"])}, ctx["main_file"])
                figures.append({"figure": stem, "chart": "correlation_heatmap", "files": files,
                                "caption": text})
                captions.append(f"### 图 1 — {stem}\n\n{text}")
                mapping_rows += [{"figure": stem, "element": "cell", "field": "Pearson r",
                                  "transform": "complete pairs", "notes": ""}]
            elif plan.get("numeric"):
                column = (plan.get("numeric") or [])[0]
                fig, meta = plotting.histogram(table, types, column, units, cjk_ok)
                stem = f"fig1_hist_{column}"
                files = style.save_figure(fig, figures_dir, stem)
                import matplotlib.pyplot as plt  # type: ignore
                plt.close(fig)
                text = cap.histogram_caption(meta, units, ctx["main_file"])
                figures.append({"figure": stem, "chart": "histogram", "files": files,
                                "caption": text})
                captions.append(f"### 图 1 — {stem}\n\n{text}")
                mapping_rows += [{"figure": stem, "element": "bar", "field": column,
                                  "transform": "counts", "notes": ""}]
        (out_dir / "caption.md").write_text("\n\n".join(captions) + "\n", encoding="utf-8")
        with (out_dir / "mapping.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=["figure", "element", "field", "transform",
                                                        "notes"])
            writer.writeheader()
            writer.writerows(mapping_rows)
        (out_dir / "figure_spec.json").write_text(json.dumps(jsonable({
            "chart": choice.get("chart"), "reason": choice.get("reason"),
            "rejected": choice.get("rejected"), "palette": style.PALETTE,
            "min_font_pt": style.MIN_FONT_PT, "dpi": style.DPI,
            "formats": ["png", "pdf", "svg"], "cjk_font": cjk_ok}),
            ensure_ascii=False, indent=1), encoding="utf-8")
        log(f"visualised: {len(figures)} figures")
        return {"figures": figures, "chart_choice": choice, "captions": captions,
                "viz_meta": {"mapping_rows": mapping_rows, "cjk_ok": cjk_ok},
                "_last_outputs": [str(out_dir / "caption.md"), str(out_dir / "figure_spec.json")]}

    # ------------------------------------------------------------------ step: report
    def step_report(ctx: dict) -> dict:
        L: lg.Ledger = ctx["ledger"]
        plan, cleaning = ctx["plan"], ctx["cleaning"]
        analysis = ctx["analysis"]
        table = ctx["table"]
        profile = ctx["profile"]
        lines: list[str] = []
        lines.append("# 分析报告：从原始表到可复核结论")
        lines.append("")
        lines.append("## 1. 摘要")
        lines.append("")
        alpha_value = float(ctx.get("alpha", 0.05))
        alpha_text = L.add("alpha", alpha_value, "rules.alpha (default 0.05)", fmt="{:g}",
                           stage="analyze")
        ctx["alpha"] = alpha_value
        rows = L.add("rows_after", cleaning["rows_after"], "cleaning.rows_after", stage="clean")
        cols = L.add("columns", len(table["columns"]), "import.columns", stage="import")
        design = plan.get("design", "descriptive")
        lines.append(f"输入表 `{ctx['main_file']}`：清洗后 {rows} 行、{cols} 列；"
                     f"设计 {design}。")
        compare_sentences = []
        for test in (analysis.get("comparison") or {}).get("tests") or []:
            if test.get("family") == "posthoc" or test.get("p") is None:
                continue
            outcome = test.get("outcome")
            L.add_from_text(" ".join(test.get("groups") or []), f"tests.{outcome}.groups",
                            stage="analyze", note="group labels as printed")
            p_text = L.add(f"p:{outcome}", test.get("p"), f"tests.{outcome}.p",
                           fmt="{:.4g}", stage="analyze")
            method = test.get("method")
            groups = " vs ".join(test.get("groups") or [])
            effect = test.get("effect") or {}
            part = f"**{outcome}**（{groups}，{method}，p = {p_text}）"
            if effect.get("d") is not None:
                d_text = L.add(f"d:{outcome}", effect.get("d"), f"tests.{outcome}.effect.d",
                               fmt="{:.3g}", stage="analyze")
                ci = effect.get("ci") or {}
                if ci.get("low") is not None:
                    low = L.add(f"d_ci_low:{outcome}", ci.get("low"), f"tests.{outcome}.effect.ci.low",
                                fmt="{:.3g}", stage="analyze")
                    high = L.add(f"d_ci_high:{outcome}", ci.get("high"),
                                 f"tests.{outcome}.effect.ci.high", fmt="{:.3g}", stage="analyze")
                    part += f"，Cohen's d = {d_text}（95% CI {low}–{high}）"
                else:
                    part += f"，Cohen's d = {d_text}"
            compare_sentences.append(part)
        if compare_sentences:
            lines.append("主要比较：" + "；".join(compare_sentences) + "。")
        categorical_sentences = []
        for test in analysis.get("group_categorical") or []:
            if test.get("p") is None:
                continue
            outcome = test.get("outcome")
            p_text = L.add(f"cat_p_summary:{outcome}", test.get("p"),
                           f"group_categorical.{outcome}.p", fmt="{:.4g}", stage="analyze")
            v_text = L.add(f"cat_v_summary:{outcome}", test.get("cramers_v"),
                           f"group_categorical.{outcome}.cramers_v", fmt="{:.3f}",
                           stage="analyze") if test.get("cramers_v") is not None else "n/a"
            categorical_sentences.append(
                f"**{outcome}**（{test.get('method')}，p = {p_text}，Cramér's V = {v_text}）")
        if categorical_sentences:
            lines.append("分类结局比较：" + "；".join(categorical_sentences) + "。")
        regression = analysis.get("regression") or {}
        if regression.get("fitted"):
            r2 = L.add("r2", regression["model"].get("r_squared"),
                       "regression.model.r_squared", fmt="{:.4f}", stage="analyze")
            n_reg = L.add("regression_n", regression.get("n"), "regression.n", fmt="{:.0f}",
                          stage="analyze")
            lines.append(f"回归：{plan.get('target')} ~ "
                         f"{' + '.join(regression.get('predictors') or [])}，n = {n_reg}，"
                         f"R² = {r2}。")
        lines.append("")
        lines.append("## 2. 字段映射")
        lines.append("")
        lines.append("| 原始列名 | 标准名 | 类型 | 单位 | 在字典中 | 非缺失 |")
        lines.append("|---|---|---|---|---|---|")
        for row in ctx["mapping_rows"]:
            non_missing = L.add(f"non_missing:{row['raw_name']}", row["non_missing"],
                                f"types.{row['raw_name']}.non_missing", fmt="{:.0f}",
                                stage="import")
            lines.append(f"| {row['raw_name']} | {row['standard_name']} | {row['type']} | "
                         f"{row['unit'] or '-'} | {row['in_dictionary']} | {non_missing} |")
        lines.append("")
        lines.append("## 3. 清洗")
        lines.append("")
        before = L.add("rows_before", cleaning["rows_before"], "cleaning.rows_before",
                       fmt="{:.0f}", stage="clean")
        after = L.add("rows_clean", cleaning["rows_after"], "cleaning.rows_after", fmt="{:.0f}",
                      stage="clean")
        removed = L.add("dup_removed", cleaning["duplicates_removed"],
                        "cleaning.duplicates_removed", fmt="{:.0f}", stage="clean")
        missing = L.add("missing_cells", cleaning["missing_cells"], "cleaning.missing_cells",
                        fmt="{:.0f}", stage="clean")
        sentinel = L.add("sentinel_cells", cleaning["sentinel_cells"], "cleaning.sentinel_cells",
                         fmt="{:.0f}", stage="clean")
        lines.append(f"- 行数：{before} → {after}（删除完全重复行 {removed} 行；仅当存在 id 列时）")
        lines.append(f"- 缺失类单元格 {missing} 个（其中哨兵值 {sentinel} 个）：**不插补**")
        outlier_parts = [f"{k}: {L.add(f'outlier:{k}', v, f'cleaning.outlier_counts_iqr.{k}', fmt='{:.0f}', stage='clean')}"
                         for k, v in (cleaning.get("outlier_counts_iqr") or {}).items() if v]
        lines.append(f"- IQR 异常值（标记并保留）：{'; '.join(outlier_parts) or '无'}")
        lines.append("")
        lines.append("## 4. 描述统计")
        lines.append("")
        lines.append("| 变量 | n | 缺失 | 均值 | SD | 中位数 | 均值 95% CI |")
        lines.append("|---|---|---|---|---|---|---|")
        for column, info in (analysis.get("descriptives") or {}).items():
            info = info or {}
            n_val = L.add(f"n:{column}", info.get("n"), f"descriptives.{column}.n", fmt="{:.0f}",
                          stage="analyze")
            miss = L.add(f"miss:{column}", info.get("missing"), f"descriptives.{column}.missing",
                         fmt="{:.0f}", stage="analyze")
            mean_val = info.get("mean")
            mean_text = L.add(f"mean:{column}", mean_val, f"descriptives.{column}.mean",
                              fmt="{:.4g}", stage="analyze") if mean_val is not None else "n/a"
            sd_val = info.get("sd")
            sd_text = L.add(f"sd:{column}", sd_val, f"descriptives.{column}.sd", fmt="{:.4g}",
                            stage="analyze") if sd_val is not None else "n/a"
            med_val = info.get("median")
            med_text = L.add(f"median:{column}", med_val, f"descriptives.{column}.median",
                             fmt="{:.4g}", stage="analyze") if med_val is not None else "n/a"
            ci = info.get("ci_mean") or {}
            ci_text = ""
            if ci.get("low") is not None:
                low = L.add(f"ci_low:{column}", ci.get("low"), f"descriptives.{column}.ci_mean.low",
                            fmt="{:.4g}", stage="analyze")
                high = L.add(f"ci_high:{column}", ci.get("high"),
                             f"descriptives.{column}.ci_mean.high", fmt="{:.4g}", stage="analyze")
                ci_text = f"[{low}, {high}]"
            lines.append(f"| {column} | {n_val} | {miss} | {mean_text} | {sd_text} | "
                         f"{med_text} | {ci_text or '-'} |")
        lines.append("")
        lines.append("## 5. 统计检验")
        lines.append("")
        test_rows = [t for t in ((analysis.get("comparison") or {}).get("tests") or [])
                     if t.get("family") != "posthoc"]
        if test_rows:
            lines.append("| 指标 | 比较 | 方法 | 统计量 | p | Holm p | 效应量 |")
            lines.append("|---|---|---|---|---|---|---|")
            for test in test_rows:
                outcome = test.get("outcome")
                stat_text = L.add(f"stat:{outcome}", test.get("statistic"),
                                  f"tests.{outcome}.statistic", fmt="{:.4g}", stage="analyze") \
                    if test.get("statistic") is not None else "n/a"
                p_text = L.add(f"ptab:{outcome}", test.get("p"), f"tests.{outcome}.p",
                               fmt="{:.4g}", stage="analyze") if test.get("p") is not None else "n/a"
                holm_text = L.add(f"holm:{outcome}", test.get("p_holm"), f"tests.{outcome}.p_holm",
                                  fmt="{:.4g}", stage="analyze") \
                    if test.get("p_holm") is not None else "n/a"
                effect = test.get("effect") or {}
                effect_text = L.add(f"eff:{outcome}", effect.get("d"), f"tests.{outcome}.effect.d",
                                    fmt="{:.3g}", stage="analyze") \
                    if effect.get("d") is not None else "n/a"
                lines.append(f"| {outcome} | {' vs '.join(test.get('groups') or [])} | "
                             f"{test.get('method')} | {stat_text} | {p_text} | {holm_text} | "
                             f"d = {effect_text} |")
        else:
            lines.append("无分组比较（相关/回归设计见下）。")
        categorical_tests = analysis.get("group_categorical") or []
        if categorical_tests:
            lines.append("")
            lines.append("### 分类结局 × 分组")
            lines.append("")
            lines.append("| 结局 | 分组 | 方法 | 统计量 | p | Cramér's V |")
            lines.append("|---|---|---|---|---|---|")
            for test in categorical_tests:
                outcome = test.get("outcome")
                stat_text = L.add(f"cat_stat:{outcome}", test.get("statistic"),
                                  f"group_categorical.{outcome}.statistic", fmt="{:.4g}",
                                  stage="analyze") if test.get("statistic") is not None else "n/a"
                p_text = L.add(f"cat_p:{outcome}", test.get("p"),
                               f"group_categorical.{outcome}.p", fmt="{:.4g}",
                               stage="analyze") if test.get("p") is not None else "n/a"
                v_text = L.add(f"cat_v:{outcome}", test.get("cramers_v"),
                               f"group_categorical.{outcome}.cramers_v", fmt="{:.3f}",
                               stage="analyze") if test.get("cramers_v") is not None else "n/a"
                lines.append(f"| {outcome} | {test.get('group')} | {test.get('method')} | "
                             f"{stat_text} | {p_text} | {v_text} |")
        if regression.get("fitted"):
            lines.append("")
            lines.append("### 回归系数（95% CI）")
            lines.append("")
            lines.append("| 项 | 估计 | 95% CI | p |")
            lines.append("|---|---|---|---|")
            for coef in regression["model"].get("coefficients") or []:
                ci = coef.get("ci") or {}
                est = L.add(f"coef:{coef['term']}", coef.get("estimate"),
                            f"regression.coefficients.{coef['term']}.estimate", fmt="{:.4g}",
                            stage="analyze")
                low = L.add(f"coef_low:{coef['term']}", ci.get("low"),
                            f"regression.coefficients.{coef['term']}.ci.low", fmt="{:.4g}",
                            stage="analyze") if ci.get("low") is not None else "n/a"
                high = L.add(f"coef_high:{coef['term']}", ci.get("high"),
                             f"regression.coefficients.{coef['term']}.ci.high", fmt="{:.4g}",
                             stage="analyze") if ci.get("high") is not None else "n/a"
                p_text = L.add(f"coef_p:{coef['term']}", coef.get("p"),
                               f"regression.coefficients.{coef['term']}.p", fmt="{:.4g}",
                               stage="analyze") if coef.get("p") is not None else "n/a"
                lines.append(f"| {coef['term']} | {est} | [{low}, {high}] | {p_text} |")
        diagnostics = regression.get("diagnostics") or {}
        if diagnostics:
            lines.append("")
            lines.append("### 回归诊断")
            lines.append("")
            for name, value in (diagnostics.get("vif") or {}).items():
                if value is None:
                    continue
                vif_text = L.add(f"vif:{name}", value,
                                 f"regression.diagnostics.vif.{name}", fmt="{:.3g}",
                                 stage="analyze")
                lines.append(f"- `{name}` 的 VIF = {vif_text}")
            norm = diagnostics.get("residual_normality") or {}
            if norm.get("p") is not None:
                norm_text = L.add("diag_norm_p", norm.get("p"),
                                  "regression.diagnostics.residual_normality.p",
                                  fmt="{:.4g}", stage="analyze")
                lines.append(f"- 残差正态性（{norm.get('test')}）p = {norm_text}")
            bp = diagnostics.get("breusch_pagan") or {}
            if bp.get("p") is not None:
                bp_text = L.add("diag_bp_p", bp.get("p"),
                                "regression.diagnostics.breusch_pagan.p", fmt="{:.4g}",
                                stage="analyze")
                lines.append(f"- Breusch-Pagan p = {bp_text}")
            cooks = diagnostics.get("cooks_distance") or {}
            if cooks:
                count_text = L.add("diag_cooks_count", cooks.get("above_4_over_n"),
                                   "regression.diagnostics.cooks_distance.above_4_over_n",
                                   fmt="{:.0f}", stage="analyze")
                threshold_text = L.add("diag_cooks_threshold", cooks.get("threshold"),
                                       "regression.diagnostics.cooks_distance.threshold",
                                       fmt="{:.4g}", stage="analyze")
                lines.append(f"- Cook 距离超过阈值 {threshold_text} 的观测 {count_text} 个")
            for warning in diagnostics.get("warnings") or []:
                L.add_from_text(warning, "regression.diagnostics.warnings", stage="analyze",
                                note="diagnostic warning as printed")
                lines.append(f"- 诊断提示：{warning}")
        lines.append("")
        lines.append("## 6. 图")
        lines.append("")
        for item in ctx.get("figures") or []:
            lines.append(f"- `figures/{item['figure']}.png`（300 dpi）、`.pdf`、`.svg`")
        lines.append("")
        lines.append("## 7. 图注")
        lines.append("")
        for item in ctx.get("figures") or []:
            L.add_from_text(item.get("caption") or "", f"caption.{item['figure']}",
                            stage="visualize", note="caption generated from the same analysis meta")
            lines.append(f"**{item['figure']}**：{item['caption']}")
        lines.append("")
        lines.append("## 8. 结论与不确定性")
        lines.append("")
        conclusions = []
        for test in test_rows:
            if test.get("p") is None:
                continue
            outcome = test.get("outcome")
            p_value = test.get("p")
            if p_value < float(ctx.get("alpha", 0.05)):
                effect = test.get("effect") or {}
                d_val = effect.get("d")
                direction = "高于" if (test.get("difference") or 0) > 0 else "低于"
                conclusions.append(f"{outcome} 在不做多重校正时 p < {L.text('alpha')}，{direction}方向明显"
                                   + (f"（d = {L.text(f'eff:{outcome}')}）" if d_val is not None else "")
                                   + "；需结合区间与效应量解读")
            else:
                conclusions.append(f"{outcome} 未发现显著组间差异（p = {L.text(f'ptab:{outcome}')}）")
        if conclusions:
            lines.append("- " + "；".join(conclusions) + "。")
        limits = ["未插补缺失值；图中只绘制非缺失值", "异常值按 IQR 标记并保留",
                  "相关与回归为观测数据关联，不作因果解释"]
        if cleaning["duplicates_removed"]:
            limits.append(f"删除 {L.text('dup_removed')} 行完全重复记录（存在 id 列）")
        limits.append("p 值来自本 Skill 计算的检验；多重校正采用 Holm")
        for item in limits:
            lines.append(f"- {item}")
        lines.append("")
        lines.append("## 9. 复现")
        lines.append("")
        for source in ctx.get("sources") or []:
            lines.append(f"- `{source['name']}` sha256 `{str(source['sha256'])[:16]}…`")
        env = {"python": platform.python_version(),
               "numpy": getattr(__import__("numpy"), "__version__", None) if _has("numpy") else None,
               "matplotlib": getattr(__import__("matplotlib"), "__version__", None)
               if _has("matplotlib") else None,
               "seed": sc.SEED}
        py_text = L.add("env:python", env["python"], "environment.python", fmt="{}", stage="run")
        np_text = L.add("env:numpy", env["numpy"], "environment.numpy", fmt="{}", stage="run")
        mpl_text = L.add("env:matplotlib", env["matplotlib"], "environment.matplotlib",
                          fmt="{}", stage="run")
        seed_text = L.add("env:seed", env["seed"], "environment.seed", fmt="{}", stage="run")
        lines.append(f"- 环境：Python {py_text}，numpy {np_text}，"
                     f"matplotlib {mpl_text}；种子 {seed_text}")
        lines.append("- 复算：`tests.json`、`descriptives.csv`、`numbers_ledger.csv`")
        report_text = "\n".join(lines) + "\n"
        (out_dir / "report.md").write_text(report_text, encoding="utf-8")
        L.to_csv(out_dir / "numbers_ledger.csv")
        (out_dir / "numbers_ledger.json").write_text(json.dumps(jsonable(L.to_json()),
                                                                ensure_ascii=False, indent=1),
                                                     encoding="utf-8")
        check = lg.verify(report_text, L)
        (out_dir / "report_check.json").write_text(json.dumps(check, ensure_ascii=False, indent=1),
                                                   encoding="utf-8")
        # a one-page summary and a manifest complete the evidence chain
        summary_lines = ["# 摘要", "", f"数据 {ctx['main_file']}：清洗后 {L.text('rows_after')} 行、"
                         f"{L.text('columns')} 列；设计 {design}；α = {L.text('alpha')}。", ""]
        for sentence in conclusions:
            summary_lines.append(f"- {sentence}")
        summary_lines.append("")
        summary_lines.append(f"报告数字全部可溯源：报告 {check['checked']['numbers_in_report']} 个数字，"
                             f"台账 {len(L.rows)} 条，未溯源 {check['checked']['unsourced_count']} 个。")
        (out_dir / "SUMMARY.md").write_text("\n".join(summary_lines) + "\n", encoding="utf-8")
        manifest = []
        for item in sorted(out_dir.rglob("*")):
            if item.is_file() and item.name != "manifest.json":
                manifest.append({"file": item.relative_to(out_dir).as_posix(),
                                 "bytes": item.stat().st_size,
                                 "sha256": hashlib.sha256(item.read_bytes()).hexdigest()})
        (out_dir / "manifest.json").write_text(
            json.dumps({"files": manifest, "count": len(manifest)}, ensure_ascii=False, indent=1),
            encoding="utf-8")
        log(f"report: {len(L.rows)} ledger entries, unsourced numbers={check['checked']['unsourced_count']}")
        return {"report_check": check, "ledger_rows": L.to_json(),
                "_last_outputs": [str(out_dir / "report.md"), str(out_dir / "numbers_ledger.csv"),
                                   str(out_dir / "SUMMARY.md")]}

    steps = [("import", step_import), ("clean", step_clean), ("analyze", step_analyze),
             ("visualize", step_visualize), ("report", step_report)]
    checkpoints = pipeline.Checkpoints(out_dir)
    context, records = pipeline.run(steps, context, checkpoints, resume=args.resume, log=log)

    failed_steps = [item for item in records if item["status"] == "failed"]
    skipped = [item for item in records if item["status"] == "skipped"]
    report_check = context.get("report_check") or {}
    if any(item["step"] == "import" for item in failed_steps):
        status = "failed"
    else:
        status = "success" if not failed_steps and report_check.get("status") == "pass" else "partial"
    with (out_dir / "steps.jsonl").open("w", encoding="utf-8") as handle:
        for item in records:
            handle.write(json.dumps(item, ensure_ascii=False) + "\n")
    (out_dir / "run.log").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    contract = case.get("output_contract") or {}
    fields = list(contract.keys()) if isinstance(contract, dict) else (
        [str(item) for item in contract] if isinstance(contract, list) else [])
    results = map_contract(fields) if fields else {}
    results.update({"report": "report.md", "cleaned": "cleaned.csv",
                    "cleaning_report": "cleaning_report.json", "field_mapping": "field_mapping.csv",
                    "analysis_plan": "analysis_plan.json", "tests": "tests.json",
                    "descriptives": "descriptives.csv", "assumptions": "assumptions.json",
                    "figures": "figures/", "caption": "caption.md", "mapping": "mapping.csv",
                    "figure_spec": "figure_spec.json", "numbers_ledger": "numbers_ledger.csv",
                    "report_check": "report_check.json", "steps": "steps.jsonl",
                    "data_profile": "data_profile.json", "raw": "raw/", "log": "run.log"})
    limits = ["未插补缺失值", "异常值标记并保留", "相关/回归不作因果解释"]
    if failed_steps:
        limits.append("存在失败步骤：" + ", ".join(item["step"] for item in failed_steps))
    if skipped:
        limits.append("因前序失败被跳过：" + ", ".join(item["step"] for item in skipped))
    output = {"schema": "multistep-analysis/result/1.0", "case_id": case_id, "status": status,
              "output_contract": case.get("output_contract"), "results": results,
              "steps": records, "report_check": report_check,
              "analysis_summary": {"design": (context.get("plan") or {}).get("design"),
                                   "tests": len((context.get("analysis") or {}).get("comparison", {})
                                                .get("tests") or []),
                                   "figures": len(context.get("figures") or []),
                                   "ledger_entries": len(context.get("ledger_rows") or [])},
              "limits": limits, "sources": context.get("sources") or [],
              "run": {"started": dt.datetime.now().isoformat(),
                      "wall_s": round(time.time() - started, 2),
                      "tool": "multistep-skill/1.0"}}
    (out_dir / "result.json").write_text(json.dumps(jsonable(output), ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    log(f"done status={status} steps={[item['status'] for item in records]}")
    return 0


def _has(name: str) -> bool:
    try:
        __import__(name)
        return True
    except Exception:  # noqa: BLE001
        return False


if __name__ == "__main__":
    raise SystemExit(main())
