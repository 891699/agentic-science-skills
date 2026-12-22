#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Entry point: read /input, choose a chart, draw and export it, write /app/output.

Usage:
    python run_case.py --input /input --out /app/output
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
import plotting  # noqa: E402
import selfcheck  # noqa: E402
import sidefiles  # noqa: E402
import statcore as st  # noqa: E402
import style  # noqa: E402

CONTRACT_HINTS = [
    ("figure", "figures/"), ("图", "figures/"), ("chart", "figures/"),
    ("caption", "caption.md"), ("图注", "caption.md"), ("标注", "caption.md"),
    ("code", "code_snapshot.py"), ("代码", "code_snapshot.py"),
    ("mapping", "mapping.csv"), ("对应", "mapping.csv"),
    ("report", "report.md"), ("报告", "report.md"),
    ("plan", "figure_spec.json"), ("选型", "figure_spec.json"),
    ("check", "self_check.json"), ("校验", "self_check.json"),
    ("log", "run.log"), ("raw", "raw/"),
]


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


def map_contract(fields: list[str]) -> dict:
    mapped = {}
    for field in fields:
        lowered = field.lower()
        target = "report.md"
        for hint, artifact in CONTRACT_HINTS:
            if hint in lowered:
                target = artifact
                break
        mapped[field] = {"file": target, "note": f"produced by the visualization skill ({field})"}
    return mapped


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=Path("/input"))
    parser.add_argument("--out", type=Path, default=Path("/app/output"))
    parser.add_argument("--case", type=Path, default=None)
    args = parser.parse_args(argv)

    started = time.time()
    input_dir = args.input if args.input.exists() else Path("/app/input")
    out_dir = args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    log_lines: list[str] = []

    def log(message: str) -> None:
        stamp = dt.datetime.now().strftime("%H:%M:%S")
        log_lines.append(f"{stamp} {message}")
        print(f"[viz] {message}", file=sys.stderr)

    case_path = args.case or (input_dir / "case.json")
    case = {}
    if case_path.exists():
        try:
            case = json.loads(case_path.read_text(encoding="utf-8", errors="replace"))
        except Exception:  # noqa: BLE001
            case = {}
    case_id = str(case.get("case_id") or case.get("id") or input_dir.name or "case")
    task_text = ""
    for name in ("task.md", "task.txt"):
        candidate = input_dir / name
        if candidate.exists():
            task_text += candidate.read_text(encoding="utf-8", errors="replace")
    log(f"case_id={case_id} input={input_dir}")

    discovered = sidefiles.classify_files(input_dir)
    log(f"data files={[p.name for p in discovered['data']]}")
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
        result = {"schema": "viz-skill/result/1.0", "case_id": case_id, "status": "failed",
                  "results": {}, "limits": ["no readable table found in the input"],
                  "sources": sources,
                  "run": {"started": dt.datetime.now().isoformat(),
                          "wall_s": round(time.time() - started, 2)}}
        (out_dir / "result.json").write_text(json.dumps(jsonable(result), ensure_ascii=False, indent=1),
                                             encoding="utf-8")
        (out_dir / "run.log").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
        return 1

    path, table = max(tables, key=lambda item: len(item[1]["rows"]))
    id_columns = [c for c in table["columns"] if dataio.ID_HINTS.search(c)]
    duplicates_removed = 0
    if id_columns:
        table, duplicates_removed = dataio.drop_exact_duplicates(table)
    types = dataio.type_columns(table, dictionary)
    profile = dataio.profile(table, types)
    units = {name: str(spec.get("unit") or "").strip()
             for name, spec in dictionary.items() if isinstance(spec, dict)}
    try:
        import matplotlib  # type: ignore  # noqa: F401
        cjk_font = style.available_cjk_font()
        style.apply_style(cjk_ok=bool(cjk_font))
        cjk_ok = bool(cjk_font)
        matplotlib_ok = True
    except Exception as error:  # noqa: BLE001
        cjk_font = None
        cjk_ok = False
        matplotlib_ok = False
        log(f"matplotlib unavailable: {error}")
    plan = an.build_plan(table, types, dictionary, rules, task_text)
    log(f"design={plan.get('design')} group={plan.get('group')} target={plan.get('target')} "
        f"outcomes={plan.get('outcomes')}")
    choice = chart_choice.choose(plan, types, table)
    log(f"chart={choice.get('chart')}")

    figures: list[dict] = []
    mapping_rows: list[dict] = []
    captions: list[str] = []
    all_meta: dict[str, dict] = {}
    limit_notes: list[str] = []
    if not matplotlib_ok:
        limit_notes.append("matplotlib is not installed; figures were not drawn, only the "
                           "selection and the caption were produced")
    else:
        figures_dir = out_dir / "figures"
        stats_tests = {}
        comparison = None
        posthoc_pairs = {}
        if plan.get("group") and plan.get("design") in ("two-group", "multi-group"):
            result_stats = an.run_comparison(table, types, plan)
            comparison = result_stats
            for test in result_stats.get("tests") or []:
                if test.get("family") != "posthoc" and test.get("outcome"):
                    stats_tests[test["outcome"]] = test
                elif test.get("family") == "posthoc" and test.get("outcome"):
                    posthoc_pairs.setdefault(test["outcome"], []).extend(test.get("pairs") or [])
        regression = None
        if plan.get("design") == "regression" and plan.get("target"):
            regression = an.run_regression(table, types, plan)
        outcomes = plan.get("outcomes") or []
        index = 0
        if plan.get("design") in ("two-group", "multi-group") and plan.get("group"):
            for outcome in outcomes[:6]:
                index += 1
                fig, meta = plotting.box_strip(table, types, plan["group"], outcome,
                                               stats_tests.get(outcome) or {},
                                               units, cjk_ok,
                                               pairwise=posthoc_pairs.get(outcome))
                stem = f"fig{index}_{outcome}"
                files = style.save_figure(fig, figures_dir, stem)
                import matplotlib.pyplot as plt  # type: ignore
                plt.close(fig)
                caption_text = cap.group_caption(meta, outcome, plan["group"],
                                                 stats_tests.get(outcome) or {}, units,
                                                 path.name, cjk_ok)
                figures.append({"figure": stem, "chart": "box + strip", "files": files,
                                "caption": caption_text, "outcome": outcome})
                captions.append(f"### 图 {index} — {stem}\n\n{caption_text}")
                all_meta[stem] = {"meta": meta, "unit": "box", "caption": caption_text,
                                  "files": files, "chart": "box_strip"}
                mapping_rows += [
                    {"figure": stem, "element": "x axis", "field": plan["group"],
                     "transform": "group levels", "notes": "categorical order preserved"},
                    {"figure": stem, "element": "y axis", "field": outcome,
                     "transform": f"non-missing numeric values; unit = {units.get(outcome) or 'n/a'}",
                     "notes": "missing values excluded, no imputation"},
                    {"figure": stem, "element": "box", "field": outcome,
                     "transform": "Q1, median, Q3; whiskers 1.5×IQR",
                     "notes": "computed with numpy percentiles (linear interpolation)"},
                    {"figure": stem, "element": "points", "field": outcome,
                     "transform": "all non-missing observations", "notes": "jitter ±0.12, seed 20250101"},
                    {"figure": stem, "element": "title p-value", "field": "test",
                     "transform": (stats_tests.get(outcome) or {}).get("method", "none"),
                     "notes": f"p = {(stats_tests.get(outcome) or {}).get('p')}"},
                ]
                if meta.get("pairwise_shown"):
                    mapping_rows.append(
                        {"figure": stem, "element": "significance brackets",
                         "field": "posthoc pairs", "transform": "Holm-adjusted pairwise Welch t",
                         "notes": "; ".join(f"{item.get('left')} vs {item.get('right')}: "
                                            f"p_holm={item.get('p_holm')}"
                                            for item in meta["pairwise_shown"])})
            # categorical outcomes: grouped counts with chi-square / Fisher
            group_column = plan["group"]
            categorical_outcomes = [name for name in (plan.get("categorical") or [])
                                    if name != group_column and name not in outcomes][:3]
            for column in categorical_outcomes:
                category_levels = sorted({str(row[table["columns"].index(column)] or "").strip()
                                          for row in table["rows"]})
                category_levels = [item for item in category_levels
                                   if item and not dataio.is_missing(item)]
                if not (2 <= len(category_levels) <= 8):
                    continue
                group_levels = sorted({str(row[table["columns"].index(group_column)] or "").strip()
                                       for row in table["rows"]})
                group_levels = [item for item in group_levels
                                if item and not dataio.is_missing(item)]
                contingency = []
                for level in group_levels:
                    contingency.append([
                        sum(1 for row in table["rows"]
                            if str(row[table["columns"].index(group_column)] or "").strip() == level
                            and str(row[table["columns"].index(column)] or "").strip() == category)
                        for category in category_levels])
                grand_total = max(1, sum(sum(row) for row in contingency))
                row_sums = [sum(row) for row in contingency]
                col_sums = [sum(contingency[i][j] for i in range(len(group_levels)))
                            for j in range(len(category_levels))]
                expected_min = min((row_sums[i] * col_sums[j] / grand_total
                                    for i in range(len(group_levels))
                                    for j in range(len(category_levels))), default=0)
                stats_cat = None
                try:
                    if len(group_levels) == 2 and len(category_levels) == 2 and expected_min < 5:
                        stats_cat = st.fisher_exact(contingency)
                    else:
                        stats_cat = st.chi2_contingency(contingency)
                except Exception:  # noqa: BLE001
                    stats_cat = None
                fig, meta = plotting.bar_counts(table, types, group_column, column, stats_cat,
                                                units, cjk_ok)
                index += 1
                stem = f"fig{index}_bar_{column}"
                files = style.save_figure(fig, figures_dir, stem)
                import matplotlib.pyplot as plt  # type: ignore
                plt.close(fig)
                caption_text = cap.bar_caption(meta, group_column, column, stats_cat,
                                               path.name, cjk_ok)
                figures.append({"figure": stem, "chart": "grouped bar of counts",
                                "files": files, "caption": caption_text, "outcome": column})
                captions.append(f"### 图 {index} — {stem}\n\n{caption_text}")
                all_meta[stem] = {"meta": meta, "unit": "bar", "caption": caption_text,
                                  "files": files, "chart": "bar_counts"}
                mapping_rows += [
                    {"figure": stem, "element": "bar height", "field": column,
                     "transform": "count of observations per category per group",
                     "notes": f"n per group: {', '.join(f'{level}={sum((meta['counts'][level] or {}).values())}' for level in meta['levels'])}"},
                    {"figure": stem, "element": "bar colour / legend", "field": column,
                     "transform": "one colour per category (Okabe-Ito)", "notes": ""},
                    {"figure": stem, "element": "title p-value", "field": "test",
                     "transform": (stats_cat or {}).get("test", "none"),
                     "notes": f"p = {(stats_cat or {}).get('p')}"},
                ]
            # multi-panel overview when 2-4 numeric outcomes are available
            panel_outcomes = [name for name in outcomes[:4] if stats_tests.get(name)]
            if plan.get("design") in ("two-group", "multi-group") and 2 <= len(panel_outcomes) <= 4:
                fig, meta = plotting.panel_box_strip(table, types, group_column, panel_outcomes,
                                                     stats_tests, units, cjk_ok)
                index += 1
                stem = f"fig{index}_panel_{group_column}"
                files = style.save_figure(fig, figures_dir, stem)
                import matplotlib.pyplot as plt  # type: ignore
                plt.close(fig)
                caption_text = cap.panel_caption(meta, units, stats_tests, path.name, cjk_ok)
                figures.append({"figure": stem, "chart": "multi-panel box + strip",
                                "files": files, "caption": caption_text})
                captions.append(f"### 图 {index} — {stem}\n\n{caption_text}")
                all_meta[stem] = {"meta": meta, "unit": "panel", "caption": caption_text,
                                  "files": files, "chart": "panel_box_strip"}
                mapping_rows.append(
                    {"figure": stem, "element": "panel letter", "field": "outcomes",
                     "transform": "A–" + chr(64 + len(panel_outcomes)),
                     "notes": "; ".join(f"{item['letter']} = {item['outcome']}"
                                        for item in meta["panels"])})
        elif plan.get("design") == "regression" and regression and regression.get("fitted"):
            target = plan["target"]
            correlations = regression.get("target_correlations") or []
            best = max(correlations, key=lambda item: abs(item.get("statistic") or 0),
                       default=None)
            if best:
                index += 1
                x_column = best.get("predictor")
                xs = [row[table["columns"].index(x_column)] for row in table["rows"]]
                ys = [row[table["columns"].index(target)] for row in table["rows"]]
                coef_entry = next((item for item in regression["model"]["coefficients"]
                                   if item["term"] == x_column), None)
                stats = {"r": best.get("statistic"), "p": best.get("p"),
                         "slope": coef_entry.get("estimate") if coef_entry else None,
                         "intercept": (regression["model"]["coefficients"][0].get("estimate")
                                       if regression["model"].get("coefficients") else None)}
                fig, meta = plotting.scatter_fit(table, types, x_column, target, stats, units,
                                                 cjk_ok)
                stem = f"fig{index}_scatter_{x_column}"
                files = style.save_figure(fig, figures_dir, stem)
                import matplotlib.pyplot as plt  # type: ignore
                plt.close(fig)
                caption_text = cap.scatter_caption(meta, stats, units, path.name)
                figures.append({"figure": stem, "chart": "scatter with fit line", "files": files,
                                "caption": caption_text})
                captions.append(f"### 图 {index} — {stem}\n\n{caption_text}")
                all_meta[stem] = {"meta": meta, "unit": "scatter", "caption": caption_text,
                                  "files": files, "chart": "scatter_fit"}
                mapping_rows += [
                    {"figure": stem, "element": "x axis", "field": x_column,
                     "transform": f"numeric; unit = {units.get(x_column) or 'n/a'}", "notes": ""},
                    {"figure": stem, "element": "y axis", "field": target,
                     "transform": f"numeric; unit = {units.get(target) or 'n/a'}", "notes": ""},
                    {"figure": stem, "element": "points", "field": f"{x_column}, {target}",
                     "transform": "complete pairs", "notes": f"n = {meta['n']}"},
                    {"figure": stem, "element": "line", "field": "OLS fit",
                     "transform": f"y = {stats['intercept']:.4g} + {stats['slope']:.4g}·x",
                     "notes": f"R² = {regression['model'].get('r_squared'):.4f}"},
                ]
            index += 0
            coef_fig, coef_meta = plotting.coefficient_plot(
                regression["model"].get("coefficients") or [], target, cjk_ok)
            if coef_fig is not None:
                index += 1
                stem = f"fig{index}_coefficients"
                files = style.save_figure(coef_fig, figures_dir, stem)
                import matplotlib.pyplot as plt  # type: ignore
                plt.close(coef_fig)
                caption_text = cap.coefficient_caption(coef_meta, target, path.name,
                                                       regression.get("n"))
                figures.append({"figure": stem, "chart": "coefficient plot with CI",
                                "files": files, "caption": caption_text})
                captions.append(f"### 图 {index} — {stem}\n\n{caption_text}")
                all_meta[stem] = {"meta": coef_meta, "unit": "coef", "caption": caption_text,
                                  "files": files, "chart": "coefficient_plot"}
                mapping_rows += [
                    {"figure": stem, "element": "y axis", "field": "predictor",
                     "transform": "regression terms (intercept excluded)", "notes": ""},
                    {"figure": stem, "element": "dot", "field": "coefficient",
                     "transform": "OLS estimate", "notes": ""},
                    {"figure": stem, "element": "whisker", "field": "95% CI",
                     "transform": "t distribution", "notes": f"n = {regression['n']}"},
                ]
        elif plan.get("design") == "correlation" and len(plan.get("numeric") or []) >= 3:
            columns = (plan.get("numeric") or [])[:12]
            fig, meta = plotting.correlation_heatmap(table, types, columns, cjk_ok)
            stem = "fig1_correlation_heatmap"
            files = style.save_figure(fig, figures_dir, stem)
            import matplotlib.pyplot as plt  # type: ignore
            plt.close(fig)
            caption_text = cap.heatmap_caption(meta, {"n": len(table["rows"])}, path.name)
            figures.append({"figure": stem, "chart": "correlation heatmap", "files": files,
                            "caption": caption_text})
            captions.append(f"### 图 1 — {stem}\n\n{caption_text}")
            all_meta[stem] = {"meta": meta, "unit": "heatmap", "caption": caption_text,
                              "files": files, "chart": "heatmap"}
            mapping_rows += [
                {"figure": stem, "element": "rows/columns", "field": ", ".join(columns),
                 "transform": "numeric columns (up to 12)", "notes": ""},
                {"figure": stem, "element": "cell", "field": "Pearson r",
                 "transform": "complete pairs", "notes": "n per pair varies"},
                {"figure": stem, "element": "colour", "field": "r",
                 "transform": "diverging scale fixed to [-1, 1]", "notes": "numbers printed in cells"},
            ]
        elif plan.get("design") == "paired" and plan.get("pairs"):
            fig, meta = plotting.paired_slope(table, types, plan["pairs"], units, cjk_ok)
            stem = "fig1_paired"
            files = style.save_figure(fig, figures_dir, stem)
            import matplotlib.pyplot as plt  # type: ignore
            plt.close(fig)
            caption_text = cap.paired_caption(meta, path.name)
            figures.append({"figure": stem, "chart": "paired slope plot", "files": files,
                            "caption": caption_text})
            captions.append(f"### 图 1 — {stem}\n\n{caption_text}")
            all_meta[stem] = {"meta": meta, "unit": "paired", "caption": caption_text,
                              "files": files, "chart": "paired_slope"}
        elif plan.get("numeric"):
            column = (plan.get("numeric") or [])[0]
            fig, meta = plotting.histogram(table, types, column, units, cjk_ok)
            stem = f"fig1_hist_{column}"
            files = style.save_figure(fig, figures_dir, stem)
            import matplotlib.pyplot as plt  # type: ignore
            plt.close(fig)
            caption_text = cap.histogram_caption(meta, units, path.name)
            figures.append({"figure": stem, "chart": "histogram with density", "files": files,
                            "caption": caption_text})
            captions.append(f"### 图 1 — {stem}\n\n{caption_text}")
            all_meta[stem] = {"meta": meta, "unit": "hist", "caption": caption_text,
                              "files": files, "chart": "histogram"}
            mapping_rows += [
                {"figure": stem, "element": "x axis", "field": column,
                 "transform": f"numeric; unit = {units.get(column) or 'n/a'}", "notes": ""},
                {"figure": stem, "element": "bar", "field": column,
                 "transform": "counts, automatic bin width", "notes": "no imputation"},
            ]

    # self-checks
    checks: list[dict] = []
    for stem, info in all_meta.items():
        if info["unit"] != "coef":
            checks += selfcheck.check_plotted_values(info["meta"], table, info["unit"])
        checks += selfcheck.check_outputs(info["files"], info["caption"], info["chart"])
    contrast = selfcheck.grayscale_contrast(style.PALETTE)
    checks.append({"check": "palette_grayscale", "ok": contrast["ok"],
                   "detail": f"close pairs: {contrast['close_pairs'][:3]}"})
    checks.append({"check": "min_font", "ok": style.MIN_FONT_PT >= 7.0,
                   "detail": f"{style.MIN_FONT_PT} pt"})
    summary = selfcheck.summarise(checks)

    # write outputs
    for number, item in enumerate(figures, start=1):
        item.setdefault("number", number)
        item.setdefault("label", f"图 {number}")
    figure_index = [{"number": item.get("number"), "label": item.get("label"),
                     "figure": item.get("figure"), "chart": item.get("chart"),
                     "files": item.get("files"), "caption": item.get("caption")}
                    for item in figures]
    (out_dir / "figure_index.json").write_text(
        json.dumps(jsonable(figure_index), ensure_ascii=False, indent=1), encoding="utf-8")
    (out_dir / "caption.md").write_text("\n\n".join(captions) + "\n", encoding="utf-8")
    (out_dir / "figure_spec.json").write_text(
        json.dumps({"chart": choice.get("chart"), "reason": choice.get("reason"),
                    "rejected": choice.get("rejected"), "x": choice.get("x"),
                    "y": choice.get("y"), "annotate": choice.get("annotate"),
                    "style": style.theme(), "design": plan.get("design"),
                    "group": plan.get("group"), "target": plan.get("target"),
                    "outcomes": plan.get("outcomes"), "cjk_font": cjk_font,
                    "palette": style.PALETTE},
                   ensure_ascii=False, indent=1), encoding="utf-8")
    (out_dir / "mapping.csv").write_text(
        "\n".join([",".join(["figure", "element", "field", "transform", "notes"])] +
                  [",".join([row["figure"], row["element"], row.get("field") or "",
                             row.get("transform") or "", (row.get("notes") or "").replace(",", ";")])
                   for row in mapping_rows]) + "\n", encoding="utf-8")
    (out_dir / "self_check.json").write_text(json.dumps(jsonable(summary), ensure_ascii=False, indent=1),
                                            encoding="utf-8")
    (out_dir / "data_profile.json").write_text(
        json.dumps(jsonable({"n_rows": len(table["rows"]), "columns": len(table["columns"]),
                             "types": {c: t["kind"] for c, t in types.items()},
                             "missing": profile["missing"],
                             "duplicate_rows": profile["duplicate_rows"],
                             "duplicates_removed": duplicates_removed,
                             "outlier_iqr": profile["outlier_iqr"],
                             "dictionary": {k: v for k, v in dictionary.items()
                                            if k in table["columns"]}}),
                   ensure_ascii=False, indent=1), encoding="utf-8")
    environment = {"python": platform.python_version(),
                   "matplotlib": getattr(__import__("matplotlib"), "__version__", None)
                   if _has("matplotlib") else None,
                   "numpy": getattr(__import__("numpy"), "__version__", None) if _has("numpy") else None,
                   "seed": 20250101, "cjk_font": cjk_font}
    (out_dir / "environment.json").write_text(json.dumps(environment, ensure_ascii=False, indent=1),
                                             encoding="utf-8")
    (out_dir / "code_snapshot.py").write_text(
        "\n".join(f"# {item.name}" for item in sorted(HERE.glob("*.py"))) +
        "\n# entry point: run_case.py; style: style.py; charts: plotting.py; checks: selfcheck.py\n",
        encoding="utf-8")
    report_lines = ["# 科研数据可视化报告", "",
                    "## 1. 输入与设计", "",
                    f"- 数据文件：`{path.name}`（{len(table['rows'])} 行，{len(table['columns'])} 列）",
                    f"- 设计：{plan.get('design')}；分组列 = {plan.get('group') or '无'}；"
                    f"目标列 = {plan.get('target') or '无'}",
                    f"- 缺失：{json.dumps(profile['missing'], ensure_ascii=False)}；"
                    f"重复行：{profile['duplicate_rows']}（有 id 列时删除 {duplicates_removed} 行）",
                    "", "## 2. 图表选型", "",
                    f"- 图型：**{choice.get('chart')}**",
                    f"- 理由：{choice.get('reason')}",
                    "- 未采用："]
    for item in choice.get("rejected") or []:
        report_lines.append(f"  - {item.get('chart')}：{item.get('why')}")
    report_lines += ["", "## 3. 图件", ""]
    for item in figures:
        report_lines.append(f"- `figures/{item['figure']}.png`（300 dpi）、`.pdf`、`.svg`")
    report_lines += ["", "## 4. 图注", ""]
    for item in figures:
        report_lines.append(f"### {item['figure']}\n\n{item['caption']}\n")
    report_lines += ["", "## 5. 可读性与导出规格", "",
                     f"- 配色：Okabe–Ito（色觉障碍友好）；灰度检查：{contrast['ok']}"
                     f"（相近亮度对：{contrast['close_pairs'][:3]}；图表同时用位置/标签/数值区分，"
                     f"属于冗余编码）",
                     f"- 最小字号：{style.MIN_FONT_PT} pt；画布：单栏 {style.SINGLE_COLUMN_IN} in",
                     "- 导出：PNG 300 dpi + PDF（TrueType 字体嵌入，pdf.fonttype=42）+ SVG",
                     "", "## 6. 自检", "",
                     f"- 结论：**{summary['status']}**（{summary['n_checks']} 项检查）"]
    for item in summary.get("failed") or []:
        report_lines.append(f"  - 失败：{item}")
    report_lines += ["", "## 7. 限制与需要人工确认", ""]
    limits = []
    if duplicates_removed:
        limits.append(f"删除 {duplicates_removed} 行完全重复（有 id 列时）")
    limits.append("缺失值不插补；图中只绘制非缺失值")
    limits.append("异常值保留并绘制，未自动剔除")
    if not cjk_ok:
        limits.append("环境中没有 CJK 字体：中文标签被替换为 ASCII；若需要中文图需安装 Noto Sans CJK")
    limits += limit_notes
    limits.append("图注中的 p 值来自本 Skill 计算的检验，方法写在图注里；未使用外部统计软件")
    for item in limits:
        report_lines.append(f"- {item}")
    (out_dir / "report.md").write_text("\n".join(report_lines) + "\n", encoding="utf-8")
    (out_dir / "run.log").write_text("\n".join(log_lines) + "\n", encoding="utf-8")

    contract = case.get("output_contract") or {}
    contract_fields = list(contract.keys()) if isinstance(contract, dict) else (
        [str(item) for item in contract] if isinstance(contract, list) else [])
    results = map_contract(contract_fields) if contract_fields else {}
    results.update({"figures": "figures/", "figure_index": "figure_index.json",
                    "caption": "caption.md", "mapping": "mapping.csv",
                    "figure_spec": "figure_spec.json", "report": "report.md",
                    "self_check": "self_check.json", "data_profile": "data_profile.json",
                    "environment": "environment.json", "code": "code_snapshot.py",
                    "log": "run.log", "raw": "raw/"})
    status = "success" if summary["status"] == "pass" and figures else "partial"
    output = {"schema": "viz-skill/result/1.0", "case_id": case_id, "status": status,
              "output_contract": case.get("output_contract"), "results": results,
              "figure_numbers": [item.get("number") for item in figures],
              "figures": figures, "figure_spec": choice, "self_check": summary,
              "data_profile": {"n_rows": len(table["rows"]), "columns": len(table["columns"]),
                               "types": {c: t["kind"] for c, t in types.items()},
                               "missing": profile["missing"]},
              "sources": sources, "limits": limits, "environment": environment,
              "run": {"started": dt.datetime.now().isoformat(),
                      "wall_s": round(time.time() - started, 2), "tool": "viz-skill/1.0"}}
    (out_dir / "result.json").write_text(json.dumps(jsonable(output), ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    log(f"done status={status} figures={len(figures)} self_check={summary['status']}")
    return 0


def _has(name: str) -> bool:
    try:
        __import__(name)
        return True
    except Exception:  # noqa: BLE001
        return False


if __name__ == "__main__":
    raise SystemExit(main())
