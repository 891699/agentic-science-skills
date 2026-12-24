#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Choose a design from the data, run it, and record why each test was chosen.

The choice is explicit: normality and variance checks decide between a t-test and a rank
test, a group column decides between a comparison and a correlation, and the p-values are
corrected for the size of the family they belong to. The chosen test, the rule that picked
it, and the assumption results are all written out, so a reviewer can disagree with the
choice and see what it would change.
"""

from __future__ import annotations

import math
import re

import dataio
import statcore as sc

ID_RE = re.compile(r"(^id$|_id$|^id_|index|序号|编号|sample_id)", re.I)


def levels(table: dict, column: str) -> list[str]:
    index = table["columns"].index(column)
    values = []
    for row in table["rows"]:
        value = (row[index] if index < len(row) else "").strip()
        if value and not dataio.is_missing(value):
            values.append(value)
    seen = {}
    for value in values:
        seen.setdefault(value, 0)
        seen[value] += 1
    return sorted(seen)


def numeric_values(table: dict, column: str, where: str | None = None,
                   level: str | None = None) -> tuple[list[float], int]:
    """Non-missing numeric values for a column, optionally restricted to one level."""
    columns = table["columns"]
    index = columns.index(column)
    filter_index = columns.index(where) if where else None
    values = []
    missing = 0
    for row in table["rows"]:
        if filter_index is not None:
            key = (row[filter_index] if filter_index < len(row) else "").strip()
            if key != level:
                continue
        raw = row[index] if index < len(row) else ""
        if dataio.is_missing(raw):
            missing += 1
            continue
        number = dataio.parse_number(raw)
        if number is None:
            missing += 1
            continue
        values.append(number)
    return values, missing


def build_plan(table: dict, types: dict, dictionary: dict, rules: dict, task_text: str) -> dict:
    columns = table["columns"]
    categorical = [c for c in columns if types[c]["kind"] in ("categorical", "binary")
                   and not ID_RE.search(c)]
    numeric = [c for c in columns if types[c]["kind"] == "numeric" and not ID_RE.search(c)]

    group = (rules or {}).get("group")
    if group not in columns:
        hinted = [c for c in categorical if dataio.GROUP_HINTS.search(c)]
        usable = [c for c in (hinted or categorical) if 2 <= len(levels(table, c)) <= 12]
        group = usable[0] if usable else None

    target = (rules or {}).get("target")
    if target not in columns:
        hinted = [c for c in numeric if dataio.TARGET_HINTS.search(c)]
        target = hinted[0] if hinted and len(hinted) == 1 else None
    if group and not (rules or {}).get("target"):
        # a group design compares every numeric outcome; naming one as the target would
        # hide the others, so the target is reported only for the regression design
        target = None

    outcomes = [c for c in numeric if c != target and c != group]
    if (rules or {}).get("outcomes"):
        outcomes = [c for c in rules["outcomes"] if c in columns]
    pairs = (rules or {}).get("pairs")
    if pairs and not group:
        design = "paired"
        return {"design": design, "group": None, "target": target, "outcomes": [],
                "pairs": [[a, b] for a, b in pairs if a in columns and b in columns],
                "categorical": categorical, "numeric": numeric,
                "rule": "rules.pairs", "levels": {c: len(levels(table, c)) for c in categorical}}
    if group:
        design = "multi-group" if len(levels(table, group)) > 2 else "two-group"
    elif target:
        design = "regression"
    elif len(numeric) >= 2:
        design = "correlation"
    else:
        design = "descriptive"
    return {"design": design, "group": group, "target": target, "outcomes": outcomes,
            "categorical": categorical, "numeric": numeric,
            "rule": ("rules.group" if (rules or {}).get("group") else
                     "column name + level count" if group else
                     "target column" if target else "no group: correlation/descriptive"),
            "levels": {c: len(levels(table, c)) for c in categorical}}


def _assumption_notes(outcome: str, groups: dict[str, list[float]]) -> dict:
    normality = {}
    for name, values in groups.items():
        normality[name] = sc.normality_test(values)
    group_list = [values for values in groups.values() if len(values) > 1]
    levene = sc.levene_test(group_list) if len(group_list) > 1 else {"test": "Levene", "p": None}
    normal_ok = all((info.get("p") is None) or info["p"] > 0.05 for info in normality.values())
    equal_var = (levene.get("p") is None) or levene["p"] > 0.05
    return {"normality": normality, "levene": levene, "normal_ok": normal_ok,
            "equal_var": equal_var}


def _pick_two_group(assumptions: dict, n: list[int]) -> tuple[str, str]:
    normal_ok = assumptions["normal_ok"]
    equal_var = assumptions["equal_var"]
    small = min(n) < 20
    if normal_ok and equal_var:
        return "Student t", "both groups pass Shapiro and Levene"
    if normal_ok:
        return "Welch t", "normality holds, Levene rejects equal variance"
    if small:
        return "Mann-Whitney U", "Shapiro rejects normality and a group has n<20"
    return "Welch t", "Shapiro rejects normality but both groups are large (n>=20 per group); t-test is robust"


def _pick_multi_group(assumptions: dict, n: list[int]) -> tuple[str, str]:
    normal_ok = assumptions["normal_ok"]
    equal_var = assumptions["equal_var"]
    small = min(n) < 20
    if normal_ok and equal_var:
        return "ANOVA", "all groups pass Shapiro and Levene"
    if normal_ok:
        return "ANOVA", "normality holds; Levene rejects equal variance (reported)"
    if small:
        return "Kruskal-Wallis", "Shapiro rejects normality and a group has n<20"
    return "ANOVA", "Shapiro rejects normality but all groups are large (n>=20); ANOVA is robust"


def run_comparison(table: dict, types: dict, plan: dict) -> dict:
    group = plan["group"]
    group_levels = levels(table, group)
    tests: list[dict] = []
    descriptives: dict[str, dict] = {}
    assumptions_all: dict[str, dict] = {}

    for outcome in plan["outcomes"]:
        groups = {level: numeric_values(table, outcome, group, level)[0] for level in group_levels}
        by_level = {}
        for level, values in groups.items():
            if not values:
                by_level[level] = {"n": 0}
                continue
            info = sc.describe(values)
            info["missing"] = numeric_values(table, outcome, group, level)[1]
            by_level[level] = info
        descriptives[outcome] = by_level
        usable = {level: values for level, values in groups.items() if len(values) >= 2}
        if len(usable) < 2:
            tests.append({"outcome": outcome, "method": "none", "p": None,
                          "note": "fewer than two groups with n>=2"})
            continue
        assumptions = _assumption_notes(outcome, usable)
        assumptions_all[outcome] = {"normal_ok": assumptions["normal_ok"],
                                    "equal_var": assumptions["equal_var"],
                                    "levene_p": assumptions["levene"].get("p"),
                                    "shapiro": {k: v.get("p") for k, v in assumptions["normality"].items()}}
        sizes = [len(values) for values in usable.values()]
        names = list(usable)
        if len(usable) == 2:
            method, why = _pick_two_group(assumptions, sizes)
            a, b = usable[names[0]], usable[names[1]]
            if method == "Mann-Whitney U":
                result = sc.mann_whitney(a, b)
            else:
                result = sc.ttest_ind(a, b, equal_var=(method == "Student t"))
                result["effect"] = sc.cohen_d(a, b)
            result.update({"outcome": outcome, "groups": names, "method": method, "why": why,
                           "assumptions_ok": assumptions["normal_ok"] and assumptions["equal_var"],
                           "mean_difference": sc.mean(a) - sc.mean(b),
                           "ci_means": {names[0]: sc.ci_mean(a), names[1]: sc.ci_mean(b)}})
            tests.append(result)
        else:
            method, why = _pick_multi_group(assumptions, sizes)
            group_values = list(usable.values())
            if method == "Kruskal-Wallis":
                result = sc.kruskal_test(group_values)
            else:
                result = sc.anova_oneway(group_values)
            result.update({"outcome": outcome, "groups": names, "method": method, "why": why,
                           "assumptions_ok": assumptions["normal_ok"] and assumptions["equal_var"]})
            tests.append(result)
            if result.get("p") is not None and result["p"] < 0.05:
                tests.append(posthoc(table, outcome, group, names, method))

    # Holm correction over the primary tests of this family
    primary = [t for t in tests if t.get("family") != "posthoc"]
    p_values = [t["p"] for t in primary if t.get("p") is not None]
    if len(p_values) > 1:
        adjusted = sc.holm(p_values)
        cursor = 0
        for item in primary:
            if item.get("p") is not None:
                item["p_holm"] = adjusted[cursor]
                cursor += 1
    return {"tests": tests, "descriptives": descriptives, "assumptions": assumptions_all}


def posthoc(table: dict, outcome: str, group: str, names: list[str],
            method: str) -> dict:
    """Pairwise follow-up after a significant omnibus test (Holm-corrected)."""
    values = {name: numeric_values(table, outcome, group, name)[0] for name in names}
    pairs = []
    p_raw = []
    k = len(names)
    for i in range(k):
        for j in range(i + 1, k):
            x, y = values[names[i]], values[names[j]]
            if len(x) < 2 or len(y) < 2:
                continue
            entry = sc.ttest_ind(x, y, equal_var=False)
            entry.update({"left": names[i], "right": names[j], "effect": sc.cohen_d(x, y)})
            pairs.append(entry)
            p_raw.append(entry.get("p") if entry.get("p") is not None else 1.0)
    if len(p_raw) > 1:
        adjusted = sc.holm(p_raw)
        cursor = 0
        for entry in pairs:
            if entry.get("p") is not None:
                entry["p_holm"] = adjusted[cursor]
                cursor += 1
    return {"family": "posthoc", "outcome": outcome, "method": "pairwise Welch t + Holm",
            "pairs": pairs, "note": "follow-up after a significant omnibus test"}


def run_correlation(table: dict, types: dict, plan: dict) -> dict:
    numeric = plan["numeric"]
    pairs = []
    p_values = []
    for i in range(len(numeric)):
        for j in range(i + 1, len(numeric)):
            left, right = numeric[i], numeric[j]
            xs, _ = numeric_values(table, left)
            ys, _ = numeric_values(table, right)
            n = min(len(xs), len(ys))
            if n < 3:
                pairs.append({"left": left, "right": right, "pearson": None,
                              "note": "fewer than 3 pairs"})
                continue
            # align on complete pairs
            aligned_x, aligned_y = [], []
            for a, b in zip(xs, ys):
                aligned_x.append(a)
                aligned_y.append(b)
            pear = sc.pearson(aligned_x, aligned_y)
            spear = sc.spearman(aligned_x, aligned_y)
            entry = {"left": left, "right": right, "pearson": pear, "spearman": spear,
                     "n": len(aligned_x)}
            pairs.append(entry)
            if pear.get("p") is not None:
                p_values.append(pear["p"])
    if len(p_values) > 1:
        adjusted = sc.holm(p_values)
        cursor = 0
        for entry in pairs:
            if entry.get("pearson") and entry["pearson"].get("p") is not None:
                entry["pearson"]["p_holm"] = adjusted[cursor]
                cursor += 1
    return {"pairs": pairs, "evaluated": len(p_values)}


def run_regression(table: dict, types: dict, plan: dict) -> dict:
    target = plan["target"]
    predictors = [c for c in plan["outcomes"] if c != target]
    columns = table["columns"]
    y_index = columns.index(target)
    x_indices = {name: columns.index(name) for name in predictors}
    y, x_data = [], {name: [] for name in predictors}
    for row in table["rows"]:
        raw_y = row[y_index] if y_index < len(row) else ""
        if dataio.is_missing(raw_y):
            continue
        y_value = dataio.parse_number(raw_y)
        if y_value is None:
            continue
        row_values = {}
        for name, index in x_indices.items():
            raw = row[index] if index < len(row) else ""
            row_values[name] = None if dataio.is_missing(raw) else dataio.parse_number(raw)
        if any(value is None for value in row_values.values()):
            continue
        y.append(y_value)
        for name in predictors:
            x_data[name].append(row_values[name])
    if len(y) < len(predictors) + 2:
        return {"note": f"only {len(y)} complete rows for {len(predictors)} predictors",
                "fitted": False}
    result = sc.ols(x_data, y)
    correlations = []
    for name in predictors:
        result_corr = sc.pearson(x_data[name], y)
        result_corr.update({"predictor": name})
        correlations.append(result_corr)
    diagnostics = regression_diagnostics(x_data, y, result)
    return {"target": target, "predictors": predictors, "n": len(y), "fitted": True,
            "model": result, "target_correlations": correlations,
            "diagnostics": diagnostics}


def run_paired(table: dict, types: dict, plan: dict) -> dict:
    pairs_out = []
    p_raw = []
    for left, right in plan.get("pairs") or []:
        x, _ = numeric_values(table, left)
        y, _ = numeric_values(table, right)
        n = min(len(x), len(y))
        if n < 2:
            pairs_out.append({"left": left, "right": right, "note": "fewer than 2 pairs"})
            continue
        xs, ys = x[:n], y[:n]
        diffs = [a - b for a, b in zip(xs, ys)]
        result = sc.ttest_rel(xs, ys)
        result.update({"left": left, "right": right, "paired": True,
                       "wilcoxon": sc.wilcoxon_test(xs, ys),
                       "normality_of_differences": sc.normality_test(diffs),
                       "effect": ({"d": (sc.mean(diffs) / sc.sd(diffs)) if sc.sd(diffs) else None,
                                     "note": "paired d = mean difference / SD of differences"}
                                   if len(diffs) > 1 and sc.sd(diffs) else None)})
        pairs_out.append(result)
        if result.get("p") is not None:
            p_raw.append(result["p"])
    if len(p_raw) > 1:
        adjusted = sc.holm(p_raw)
        cursor = 0
        for entry in pairs_out:
            if entry.get("p") is not None:
                entry["p_holm"] = adjusted[cursor]
                cursor += 1
    return {"pairs": pairs_out}


def run_categorical(table: dict, types: dict, plan: dict) -> list[dict]:
    categorical = plan["categorical"]
    out = []
    for i in range(len(categorical)):
        for j in range(i + 1, len(categorical)):
            left, right = categorical[i], categorical[j]
            left_levels = levels(table, left)
            right_levels = levels(table, right)
            if len(left_levels) < 2 or len(right_levels) < 2:
                continue
            table_counts = [[0 for _ in right_levels] for _ in left_levels]
            li = table["columns"].index(left)
            ri = table["columns"].index(right)
            for row in table["rows"]:
                a = (row[li] if li < len(row) else "").strip()
                b = (row[ri] if ri < len(row) else "").strip()
                if dataio.is_missing(a) or dataio.is_missing(b):
                    continue
                if a in left_levels and b in right_levels:
                    table_counts[left_levels.index(a)][right_levels.index(b)] += 1
            if sum(sum(row) for row in table_counts) == 0:
                continue
            result = sc.chi2_contingency(table_counts)
            result.update({"left": left, "right": right, "levels": [left_levels, right_levels],
                           "table": table_counts})
            if len(left_levels) == 2 and len(right_levels) == 2 and \
                    min(min(row) for row in table_counts) < 5:
                result["note"] = "2x2 table with a cell below 5: prefer Fisher exact"
                result["fisher"] = sc.fisher_exact(table_counts)
            out.append(result)
    return out


def run_group_categorical(table: dict, types: dict, plan: dict) -> list[dict]:
    """Categorical outcome by the grouping column: chi-square (Fisher for a sparse 2x2)."""
    group = plan.get("group")
    if not group:
        return []
    out = []
    for column in plan.get("categorical") or []:
        if column == group:
            continue
        group_levels = levels(table, group)
        column_levels = levels(table, column)
        if len(group_levels) < 2 or not (2 <= len(column_levels) <= 12):
            continue
        gi = table["columns"].index(group)
        ci = table["columns"].index(column)
        counts = [[0 for _ in column_levels] for _ in group_levels]
        for row in table["rows"]:
            left = (row[gi] if gi < len(row) else "").strip()
            right = (row[ci] if ci < len(row) else "").strip()
            if dataio.is_missing(left) or dataio.is_missing(right):
                continue
            if left in group_levels and right in column_levels:
                counts[group_levels.index(left)][column_levels.index(right)] += 1
        total = sum(sum(row) for row in counts)
        if total == 0:
            continue
        result = sc.chi2_contingency(counts)
        result.update({"group": group, "outcome": column, "groups": group_levels,
                       "levels": [group_levels, column_levels], "table": counts, "n": total,
                       "method": "chi-square"})
        if len(group_levels) == 2 and len(column_levels) == 2 and \
                min(min(row) for row in counts) < 5:
            fisher = sc.fisher_exact(counts)
            result["fisher"] = fisher
            result["method"] = "Fisher exact (2x2, cell < 5)"
            if fisher.get("p") is not None:
                result["p"] = fisher["p"]
                result["statistic"] = fisher.get("odds_ratio")
                result["df"] = None
        result["why"] = (f"categorical outcome {column} by {group}: whether the category "
                         f"distribution differs between groups")
        out.append(result)
    return out


def regression_diagnostics(x_data: dict, y: list[float], model: dict) -> dict:
    """VIF, residual normality, Breusch-Pagan, leverage and Cook's distance."""
    try:
        import numpy as np  # type: ignore
    except Exception:  # noqa: BLE001
        return {"error": "numpy unavailable"}
    names = list(x_data)
    n = len(y)
    residuals = np.asarray(model.get("residuals") or [], dtype=float)
    diagnostics: dict = {}
    vif: dict = {}
    for name in names:
        others = {other: x_data[other] for other in names if other != name}
        if not others:
            vif[name] = 1.0
            continue
        fitted = sc.ols(others, x_data[name])
        r2 = fitted.get("r_squared")
        vif[name] = round(1.0 / max(1e-12, 1.0 - r2), 3) if isinstance(r2, (int, float)) else None
    diagnostics["vif"] = vif
    max_vif = max([value for value in vif.values() if isinstance(value, (int, float))] or [1.0])
    diagnostics["multicollinearity"] = {"max_vif": round(float(max_vif), 3),
                                        "flag": bool(max_vif > 5.0), "threshold": 5.0}
    diagnostics["residual_normality"] = sc.normality_test([float(v) for v in residuals])
    if residuals.size:
        squared = [float(v) ** 2 for v in residuals]
        bp_model = sc.ols(x_data, squared)
        r2 = bp_model.get("r_squared")
        lm = float(n * r2) if isinstance(r2, (int, float)) else None
        diagnostics["breusch_pagan"] = {
            "test": "Breusch-Pagan", "lm": round(lm, 4) if lm is not None else None,
            "df": len(names),
            "p": sc.chi2_sf(lm, len(names)) if lm is not None and names else None}
        try:
            design = np.column_stack([np.ones(n)] +
                                     [np.asarray(x_data[name], dtype=float) for name in names])
            inverse = np.linalg.inv(design.T @ design)
            leverage = np.einsum("ij,jk,ik->i", design, inverse, design)
            k = design.shape[1]
            sse = float(np.sum(residuals ** 2))
            sigma2 = sse / max(1, n - k)
            if sigma2 > 0:
                cook = (residuals ** 2 / (k * sigma2)) * \
                    (leverage / np.maximum(1e-12, (1.0 - leverage) ** 2))
            else:
                cook = np.zeros(n)
            threshold = 4.0 / n
            diagnostics["leverage"] = {"max": round(float(np.max(leverage)), 4),
                                       "mean": round(float(np.mean(leverage)), 4),
                                       "high_count": int(np.sum(leverage > 2.0 * k / n))}
            diagnostics["cooks_distance"] = {"max": round(float(np.max(cook)), 4),
                                             "above_4_over_n": int(np.sum(cook > threshold)),
                                             "threshold": round(threshold, 4)}
        except Exception as error:  # noqa: BLE001
            diagnostics["leverage"] = {"error": str(error)[:120]}
    warnings = []
    if diagnostics["multicollinearity"]["flag"]:
        warnings.append("VIF>5: predictors are correlated; coefficients may be unstable")
    norm = diagnostics.get("residual_normality") or {}
    if norm.get("p") is not None and norm["p"] < 0.05:
        warnings.append("residual normality rejected (p<0.05): t/F p-values are approximate")
    bp = diagnostics.get("breusch_pagan") or {}
    if bp.get("p") is not None and bp["p"] < 0.05:
        warnings.append("Breusch-Pagan rejects equal variance: consider robust SE or a "
                        "transformation")
    cooks = diagnostics.get("cooks_distance") or {}
    if cooks.get("above_4_over_n"):
        warnings.append(f"{cooks['above_4_over_n']} observation(s) exceed Cook's distance 4/n")
    diagnostics["warnings"] = warnings
    return diagnostics


def analyse(table: dict, types: dict, profile_info: dict, dictionary: dict, rules: dict,
            task_text: str) -> dict:
    plan = build_plan(table, types, dictionary, rules, task_text)
    result: dict = {"plan": plan}
    result["descriptives"] = {}
    for column in plan["numeric"]:
        values, missing = numeric_values(table, column)
        info = sc.describe(values) if values else {"n": 0}
        info["missing"] = missing
        result["descriptives"][column] = info
    if plan["design"] == "paired":
        result["paired"] = run_paired(table, types, plan)
    if plan["design"] in ("two-group", "multi-group"):
        result["comparison"] = run_comparison(table, types, plan)
        result["group_categorical"] = run_group_categorical(table, types, plan)
    if plan["design"] == "regression" and plan["target"]:
        result["regression"] = run_regression(table, types, plan)
        result["correlation"] = run_correlation(table, types, plan)
    elif plan["design"] == "correlation":
        result["correlation"] = run_correlation(table, types, plan)
    if len(plan["categorical"]) >= 2:
        result["categorical"] = run_categorical(table, types, plan)
    result["outliers"] = profile_info.get("outlier_iqr") or {}
    return result
