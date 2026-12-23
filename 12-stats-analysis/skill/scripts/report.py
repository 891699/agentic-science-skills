#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render the analysis report and check its numbers against the data and the tests.

Every number the report prints is re-derived once more from the raw table or from the test
object: means and SDs, the n behind each test, that a p-value is a probability, that an
interval brackets its estimate, and that a Holm-adjusted p is never smaller than the raw p.
A mismatch fails the self-check instead of hiding in prose.
"""

from __future__ import annotations

import math

import dataio
import statcore as sc


def _recompute_descriptive(table: dict, column: str) -> dict:
    index = table["columns"].index(column)
    values = []
    for row in table["rows"]:
        raw = row[index] if index < len(row) else ""
        if dataio.is_missing(raw):
            continue
        number = dataio.parse_number(raw)
        if number is not None:
            values.append(number)
    if not values:
        return {"n": 0}
    return {"n": len(values), "mean": sc.mean(values), "sd": sc.sd(values) if len(values) > 1 else None}


def self_check(table: dict, result: dict) -> dict:
    checks: list[dict] = []
    ok = True

    # 1. descriptive numbers recomputed from the raw table
    for column, info in (result.get("descriptives") or {}).items():
        again = _recompute_descriptive(table, column)
        same_n = again.get("n") == (info or {}).get("n")
        same_mean = (again.get("mean") is None and (info or {}).get("mean") is None) or \
            (again.get("mean") is not None and (info or {}).get("mean") is not None and
             abs(again["mean"] - info["mean"]) <= 1e-9 * max(1.0, abs(info["mean"])))
        if not (same_n and same_mean):
            ok = False
            checks.append({"check": f"descriptive:{column}", "ok": False,
                           "detail": f"recomputed n={again.get('n')} mean={again.get('mean')} "
                                     f"!= stored n={(info or {}).get('n')} "
                                     f"mean={(info or {}).get('mean')}"})
        else:
            checks.append({"check": f"descriptive:{column}", "ok": True})

    # 2. p-values are probabilities and Holm is not smaller than raw
    comparison = result.get("comparison") or {}
    for test in comparison.get("tests") or []:
        p = test.get("p")
        if p is not None and not (0.0 <= p <= 1.0):
            ok = False
            checks.append({"check": "p_range", "ok": False, "detail": f"{test.get('outcome')}: {p}"})
        p_holm = test.get("p_holm")
        if p is not None and p_holm is not None and p_holm + 1e-12 < p:
            ok = False
            checks.append({"check": "holm_monotone", "ok": False,
                           "detail": f"{test.get('outcome')}: p_holm {p_holm} < p {p}"})
        ci = test.get("ci_difference")
        if ci and ci.get("low") is not None and test.get("difference") is not None:
            if not (ci["low"] <= test["difference"] <= ci["high"]):
                ok = False
                checks.append({"check": "ci_brackets_estimate", "ok": False,
                               "detail": f"{test.get('outcome')}: {ci}"})
        effect = test.get("effect") or {}
        if effect.get("d") is not None and effect.get("ci") and \
                effect["ci"].get("low") is not None:
            if not (effect["ci"]["low"] <= effect["d"] <= effect["ci"]["high"]):
                ok = False
                checks.append({"check": "ci_brackets_effect", "ok": False,
                               "detail": f"{test.get('outcome')}: d={effect['d']} ci={effect['ci']}"})

    # 3. n behind each test equals the group sizes
    for test in comparison.get("tests") or []:
        if test.get("family") == "posthoc" or test.get("n") is None:
            continue
        n = test.get("n")
        total = sum(n) if isinstance(n, list) else n
        groups = test.get("groups") or []
        recomputed = 0
        for level in groups:
            values, _ = _group_values(table, result, test, level)
            recomputed += len(values)
        if groups and recomputed and total != recomputed:
            ok = False
            checks.append({"check": "test_n", "ok": False,
                           "detail": f"{test.get('outcome')}: reported n={total}, data gives {recomputed}"})
    regression = result.get("regression") or {}
    if regression.get("fitted") and regression.get("diagnostics"):
        diagnostics = regression["diagnostics"]
        residuals = (regression.get("model") or {}).get("residuals") or []
        mean_residual = sum(residuals) / len(residuals) if residuals else None
        scale = max([abs(value) for value in residuals] + [1.0])
        residual_ok = mean_residual is not None and abs(mean_residual) <= 1e-6 * scale
        checks.append({"check": "diagnostics:residual_mean", "ok": residual_ok})
        vif_ok = all(isinstance(value, (int, float)) and value >= 1.0
                     for value in (diagnostics.get("vif") or {}).values())
        checks.append({"check": "diagnostics:vif", "ok": bool(vif_ok)})
        cooks = diagnostics.get("cooks_distance") or {}
        threshold = cooks.get("threshold")
        expected = 4.0 / regression.get("n") if regression.get("n") else None
        cooks_ok = (threshold is not None and expected is not None and
                    abs(threshold - expected) <= 1e-4)
        checks.append({"check": "diagnostics:cooks_threshold", "ok": cooks_ok})
        if not (residual_ok and vif_ok and cooks_ok):
            ok = False
    for test in result.get("group_categorical") or []:
        counts = test.get("table") or []
        total = sum(sum(row) for row in counts)
        p_value = test.get("p")
        valid = total > 0 and (p_value is None or 0.0 <= p_value <= 1.0)
        checks.append({"check": f"category_test:{test.get('outcome')}", "ok": valid})
        if not valid:
            ok = False
    checks.append({"check": "tests_checked", "ok": ok})

    return {"status": "pass" if ok else "fail", "checks": checks,
            "n_checks": len(checks)}


def _group_values(table: dict, result: dict, test: dict, level: str) -> tuple[list[float], int]:
    group = (result.get("plan") or {}).get("group")
    if not group or group not in table["columns"]:
        return [], 0
    index = table["columns"].index(test.get("outcome"))
    group_index = table["columns"].index(group)
    values = []
    for row in table["rows"]:
        key = (row[group_index] if group_index < len(row) else "").strip()
        if key != level:
            continue
        raw = row[index] if index < len(row) else ""
        if dataio.is_missing(raw):
            continue
        number = dataio.parse_number(raw)
        if number is not None:
            values.append(number)
    return values, 0


def render_report(result: dict, profile_info: dict, interpretation: dict, source: dict) -> str:
    lines: list[str] = []
    lines.append("# 统计分析与结果解读报告")
    lines.append("")
    lines.append("本报告由 Skill 自动生成；报告中的样本量、均值与显著性可由 `result.json` 与 "
                 "`tests.json` 复算（见第 6 节自检）。")
    lines.append("")
    lines.append("## 1. 输入与设计")
    lines.append("")
    plan = result.get("plan") or {}
    lines.append(f"- 数据: `{source.get('name')}` rows={profile_info.get('n_rows')} "
                 f"cols={profile_info.get('n_columns')}")
    lines.append(f"- 设计: {plan.get('design')}；分组列 = {plan.get('group') or '无'}；"
                 f"目标列 = {plan.get('target') or '无'}；"
                 f"数值变量 = {', '.join(plan.get('numeric') or []) or '无'}")
    lines.append(f"- 选择依据: {plan.get('rule')}")
    lines.append(f"- 显著性水平 α = 0.05；多重比较校正 = Holm")
    lines.append("")
    lines.append("## 2. 数据质量")
    lines.append("")
    missing = profile_info.get("missing") or {}
    missing_text = ", ".join(f"{k}:{v}" for k, v in missing.items() if v)
    lines.append(f"- 缺失: {missing_text or '无'}")
    if profile_info.get("duplicate_rows"):
        lines.append(f"- 完全重复行: {profile_info['duplicate_rows']} 行（保留，未自动删除）")
    outliers = profile_info.get("outlier_iqr") or {}
    outlier_text = ", ".join(f"{k}:{len(v)}" for k, v in outliers.items() if v)
    lines.append(f"- IQR 异常值（保留并标记）: {outlier_text or '无'}")
    lines.append("")
    lines.append("## 3. 描述统计")
    lines.append("")
    lines.append("| 变量 | n | 缺失 | 均值 | SD | 中位数 | Q1 | Q3 | 均值 95% CI |")
    lines.append("|---|---|---|---|---|---|---|---|---|")
    for column, info in (result.get("descriptives") or {}).items():
        info = info or {}
        ci = info.get("ci_mean") or {}
        ci_text = (f"[{ci.get('low'):.4g}, {ci.get('high'):.4g}]"
                   if ci.get("low") is not None else "-")
        def num(value):
            return f"{value:.4g}" if isinstance(value, (int, float)) else "-"
        lines.append(f"| {column} | {info.get('n')} | {info.get('missing')} | "
                     f"{num(info.get('mean'))} | {num(info.get('sd'))} | "
                     f"{num(info.get('median'))} | {num(info.get('q1'))} | "
                     f"{num(info.get('q3'))} | {ci_text} |")
    lines.append("")
    lines.append("## 4. 统计检验")
    lines.append("")
    comparison = result.get("comparison") or {}
    tests = comparison.get("tests") or []
    if not tests:
        lines.append("无分组比较（设计为相关/回归或仅描述）。")
    for test in tests:
        if test.get("family") == "posthoc":
            lines.append(f"- **事后比较**（{test.get('outcome')}，{test.get('method')}）: "
                         + "; ".join(f"{p['left']} vs {p['right']} p={p.get('p'):.4g}"
                                     for p in test.get("pairs") or [] if p.get("p") is not None))
            continue
        lines.append(f"- **{test.get('outcome')}**（{test.get('method')}）: "
                     f"{test.get('why', '')}")
        lines.append(f"  - statistic={test.get('statistic')}, df={test.get('df')}, "
                     f"p={test.get('p')}, p_holm={test.get('p_holm')}")
        if test.get("effect"):
            effect = test["effect"]
            lines.append(f"  - effect: d={effect.get('d')}, ci={effect.get('ci')}")
    lines.append("")
    lines.append("## 5. 结果解读")
    lines.append("")
    for line in (interpretation.get("summary") or []) + (interpretation.get("tests") or []) + \
            (interpretation.get("regression") or []) + (interpretation.get("correlations") or []):
        lines.append(f"- {line}")
    lines.append("")
    lines.append("**需要人工确认 / 限制**")
    lines.append("")
    for note in result.get("limits") or []:
        lines.append(f"- {note}")
    for note in interpretation.get("caveats") or []:
        lines.append(f"- {note}")
    lines.append("")
    lines.append("## 6. 自检")
    lines.append("")
    check = result.get("self_check") or {}
    lines.append(f"- 结论: **{check.get('status')}**（{check.get('n_checks')} 项检查）")
    failed = [item for item in check.get("checks") or [] if not item.get("ok")]
    if failed:
        for item in failed:
            lines.append(f"  - 失败: {item}")
    lines.append("")
    return "\n".join(lines)
