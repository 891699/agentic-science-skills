#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Figures for the statistics skill: pick the chart from the design, draw, caption, map.

Uses the shared visualization modules (style, chart_choice, plotting, caption) so the
statistics report gets publication-ready figures with a stated chart choice (and rejected
alternatives), a self-contained caption, and an element→field mapping. Figure files are
written as PNG (300 dpi) + PDF + SVG.
"""

from __future__ import annotations

import numpy as np
import dataio
import statcore as sc


def build_figures(table: dict, types: dict, result: dict, dictionary: dict, out_dir,
                  source_name: str, limit: int = 4) -> dict:
    import style
    import chart_choice
    import plotting
    import caption as cap

    plan = result.get("plan") or {}
    design = plan.get("design")
    units = {name: str(spec.get("unit") or "") for name, spec in dictionary.items()
             if isinstance(spec, dict)}
    figure_dir = out_dir / "figures"
    figure_dir.mkdir(parents=True, exist_ok=True)
    cjk_ok = False
    try:
        import matplotlib  # type: ignore
        matplotlib.use("Agg")
        cjk_ok = bool(style.available_cjk_font())
        style.apply_style(cjk_ok=cjk_ok)
    except Exception as error:  # noqa: BLE001
        return {"figures": [], "figure_spec": {"chart": None, "error": str(error)[:200]},
                "mapping": [], "captions": []}
    choice = chart_choice.choose(plan, types, table)
    tests_by_outcome = {}
    for test in (result.get("comparison") or {}).get("tests") or []:
        if test.get("family") != "posthoc" and test.get("outcome"):
            tests_by_outcome.setdefault(test["outcome"], test)
    figures: list[dict] = []
    mapping: list[dict] = []
    captions: list[str] = []

    def add(stem: str, chart: str, fig, cap_text: str, detail: str = "", meta=None) -> None:
        import matplotlib.pyplot as plt  # type: ignore
        files = style.save_figure(fig, figure_dir, stem)
        plt.close(fig)
        light = {key: value for key, value in (meta or {}).items()
                 if key not in ("plotted_values",)}
        figures.append({"figure": stem, "chart": chart, "files": files, "caption": cap_text,
                        "detail": detail, "meta": light})
        captions.append(cap_text)

    try:
        group = plan.get("group")
        outcomes = plan.get("outcomes") or []
        if design in ("two-group", "multi-group") and group and outcomes:
            posthoc_pairs: dict[str, list] = {}
            for test in (result.get("comparison") or {}).get("tests") or []:
                if test.get("family") == "posthoc" and test.get("outcome"):
                    posthoc_pairs.setdefault(test["outcome"], []).extend(test.get("pairs") or [])
            index = 0
            for outcome in outcomes[:limit]:
                index += 1
                stats = tests_by_outcome.get(outcome) or {}
                fig, meta = plotting.box_strip(table, types, group, outcome, stats, units, cjk_ok,
                                               pairwise=posthoc_pairs.get(outcome))
                text = cap.group_caption(meta, outcome, group, stats, units, source_name, cjk_ok)
                stem = f"fig{index}_{outcome}"
                add(stem, "box + strip", fig, text, f"{outcome} by {group}", meta=meta)
                mapping += [
                    {"figure": stem, "element": "x axis", "field": group,
                     "transform": "group levels", "notes": "categorical order preserved"},
                    {"figure": stem, "element": "y axis", "field": outcome,
                     "transform": f"non-missing values; unit={units.get(outcome) or 'n/a'}",
                     "notes": "missing excluded, no imputation"},
                    {"figure": stem, "element": "box", "field": outcome,
                     "transform": "Q1, median, Q3; whiskers 1.5×IQR",
                     "notes": "numpy percentiles (linear interpolation)"},
                    {"figure": stem, "element": "points", "field": outcome,
                     "transform": "all non-missing observations", "notes": "jitter seed 20250101"},
                    {"figure": stem, "element": "title statistic", "field": "test",
                     "transform": stats.get("method") or "none",
                     "notes": f"p = {stats.get('p')}"}]
                if meta.get("pairwise_shown"):
                    mapping.append({
                        "figure": stem, "element": "significance brackets",
                        "field": "posthoc pairs",
                        "transform": "Holm-adjusted pairwise Welch t",
                        "notes": "; ".join(f"{item.get('left')} vs {item.get('right')}: "
                                           f"p_holm={item.get('p_holm')}"
                                           for item in meta["pairwise_shown"])})
            panel_outcomes = [name for name in outcomes[:limit] if tests_by_outcome.get(name)]
            if 2 <= len(panel_outcomes) <= 4:
                fig, meta = plotting.panel_box_strip(table, types, group, panel_outcomes,
                                                     tests_by_outcome, units, cjk_ok)
                index += 1
                stem = f"fig{index}_panel_{group}"
                text = cap.panel_caption(meta, units, tests_by_outcome, source_name, cjk_ok)
                add(stem, "multi-panel box + strip", fig, text,
                    "panels: " + ", ".join(panel_outcomes), meta=meta)
                mapping.append({
                    "figure": stem, "element": "panel letter", "field": "outcomes",
                    "transform": "A–" + chr(64 + len(panel_outcomes)),
                    "notes": "; ".join(f"{item['letter']} = {item['outcome']}"
                                       for item in meta["panels"])})
            for test in result.get("group_categorical") or []:
                column = test.get("outcome")
                levels_lists = test.get("levels") or [[], []]
                category_levels = levels_lists[1] if len(levels_lists) > 1 else []
                if not column or column == group or not (2 <= len(category_levels) <= 8):
                    continue
                fig, meta = plotting.bar_counts(table, types, group, column, test, units, cjk_ok)
                index += 1
                stem = f"fig{index}_bar_{column}"
                text = cap.bar_caption(meta, group, column, test, source_name, cjk_ok)
                add(stem, "grouped bar of counts", fig, text, f"{column} by {group}", meta=meta)
                mapping += [
                    {"figure": stem, "element": "bar height", "field": column,
                     "transform": "count per category per group",
                     "notes": f"test = {test.get('method')}"},
                    {"figure": stem, "element": "bar colour / legend", "field": column,
                     "transform": "one colour per category (Okabe-Ito)", "notes": ""},
                    {"figure": stem, "element": "title statistic", "field": "test",
                     "transform": test.get("method") or "chi-square",
                     "notes": f"p = {test.get('p')}"}]
        elif design == "regression" and (result.get("regression") or {}).get("fitted"):
            regression = result["regression"]
            target = plan.get("target")
            correlations = regression.get("target_correlations") or []
            best = max(correlations, key=lambda item: abs(item.get("statistic") or 0), default=None)
            model = regression.get("model") or {}
            if best:
                x_column = best.get("predictor")
                coef = next((item for item in model.get("coefficients") or []
                             if item.get("term") == x_column), None)
                intercept = next((item.get("estimate") for item in model.get("coefficients") or []
                                  if item.get("term") == "intercept"), None)
                stats = {"r": best.get("statistic"), "p": best.get("p"),
                         "slope": coef.get("estimate") if coef else None,
                         "intercept": intercept}
                fig, meta = plotting.scatter_fit(table, types, x_column, target, stats, units,
                                                 cjk_ok)
                text = cap.scatter_caption(meta, stats, units, source_name)
                add("fig1_scatter", "scatter + OLS line", fig, text,
                    f"{target} vs {x_column}", meta=meta)
                mapping += [
                    {"figure": "fig1_scatter", "element": "x axis", "field": x_column,
                     "transform": "numeric", "notes": f"unit={units.get(x_column) or 'n/a'}"},
                    {"figure": "fig1_scatter", "element": "y axis", "field": target,
                     "transform": "numeric", "notes": f"unit={units.get(target) or 'n/a'}"},
                    {"figure": "fig1_scatter", "element": "line", "field": "OLS fit",
                     "transform": f"y = {intercept:.4g} + {stats['slope']:.4g}·x",
                     "notes": f"R² = {model.get('r_squared')}"}]
            coefficients = model.get("coefficients") or []
            if coefficients:
                fig, meta = plotting.coefficient_plot(coefficients, target, cjk_ok)
                if fig is not None:
                    text = cap.coefficient_caption(meta, target, source_name, regression.get("n"))
                    add("fig2_coefficients", "coefficient plot with 95% CI", fig, text,
                        f"{target} ~ predictors", meta=meta)
                    mapping += [
                        {"figure": "fig2_coefficients", "element": "y axis", "field": "predictor",
                         "transform": "regression terms (intercept excluded)", "notes": ""},
                        {"figure": "fig2_coefficients", "element": "dot", "field": "coefficient",
                         "transform": "OLS estimate", "notes": ""},
                        {"figure": "fig2_coefficients", "element": "whisker", "field": "95% CI",
                         "transform": "t distribution", "notes": f"n = {regression.get('n')}"}]
        elif design == "correlation" and len(plan.get("numeric") or []) >= 3:
            columns = (plan.get("numeric") or [])[:12]
            fig, meta = plotting.correlation_heatmap(table, types, columns, cjk_ok)
            text = cap.heatmap_caption(meta, {"n": len(table["rows"])}, source_name)
            add("fig1_correlation_heatmap", "correlation heatmap", fig, text, "Pearson r",
                meta=meta)
            mapping += [
                {"figure": "fig1_correlation_heatmap", "element": "rows/columns",
                 "field": ", ".join(columns), "transform": "numeric columns (up to 12)",
                 "notes": ""},
                {"figure": "fig1_correlation_heatmap", "element": "cell", "field": "Pearson r",
                 "transform": "complete pairs", "notes": "n per pair varies"},
                {"figure": "fig1_correlation_heatmap", "element": "colour", "field": "r",
                 "transform": "diverging scale fixed to [-1, 1]", "notes": "numbers printed"}]
        elif design == "paired" and plan.get("pairs"):
            fig, meta = plotting.paired_slope(table, types, plan["pairs"], units, cjk_ok)
            text = cap.paired_caption(meta, source_name)
            add("fig1_paired", "paired slope plot", fig, text, "paired observations",
                meta=meta)
        elif plan.get("numeric"):
            column = plan["numeric"][0]
            fig, meta = plotting.histogram(table, types, column, units, cjk_ok)
            text = cap.histogram_caption(meta, units, source_name)
            add(f"fig1_hist_{column}", "histogram + density", fig, text, column, meta=meta)
            mapping += [
                {"figure": f"fig1_hist_{column}", "element": "x axis", "field": column,
                 "transform": f"numeric; unit={units.get(column) or 'n/a'}", "notes": ""},
                {"figure": f"fig1_hist_{column}", "element": "bar", "field": column,
                 "transform": "counts, automatic bin width", "notes": "no imputation"}]
    except Exception as error:  # noqa: BLE001
        return {"figures": figures, "figure_spec": {"chart": choice.get("chart"),
                                                    "reason": choice.get("reason"),
                                                    "rejected": choice.get("rejected"),
                                                    "error": str(error)[:200]},
                "mapping": mapping, "captions": captions}

    figure_spec = {"chart": choice.get("chart"), "reason": choice.get("reason"),
                   "rejected": choice.get("rejected"), "x": choice.get("x"),
                   "y": choice.get("y"), "annotate": choice.get("annotate"),
                   "design": design, "group": plan.get("group"), "target": plan.get("target"),
                   "outcomes": plan.get("outcomes"), "cjk_font": cjk_ok,
                   "palette": style.PALETTE, "min_font_pt": style.MIN_FONT_PT, "dpi": style.DPI}
    return {"figures": figures, "figure_spec": figure_spec, "mapping": mapping,
            "captions": captions}
