#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Turn test results into sentences a researcher can act on.

The interpretation says four things for every result: the estimate, how precise it is (the
interval), how strong the evidence is (the p-value, exact and corrected), and what the test
assumed. It separates statistical significance from practical size and records anything a
human still has to decide.
"""

from __future__ import annotations

import math


def fmt_p(p) -> str:
    if p is None:
        return "p = n/a"
    if p < 1e-4:
        return "p < 0.0001"
    return f"p = {p:.4f}"


def fmt_num(value, digits: int = 3) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "n/a"
    if abs(value) >= 1000:
        return f"{value:.1f}"
    if abs(value) >= 100:
        return f"{value:.2f}"
    return f"{value:.{digits}g}"


def ci_text(ci: dict | None) -> str:
    if not ci or ci.get("low") is None:
        return ""
    level = int(round((ci.get("level") or 0.95) * 100))
    return f"{level}% CI [{fmt_num(ci.get('low'))}, {fmt_num(ci.get('high'))}]"


def effect_size_text(effect: dict | None, name: str = "Cohen's d") -> str:
    if not effect or effect.get("d") is None:
        return ""
    text = f"{name} = {fmt_num(effect.get('d'))}"
    if effect.get("ci"):
        text += f" ({ci_text(effect['ci'])})"
    return text


def size_label(d: float | None) -> str:
    if d is None:
        return ""
    value = abs(d)
    if value < 0.2:
        return "极小效应"
    if value < 0.5:
        return "小效应"
    if value < 0.8:
        return "中等效应"
    return "大效应"


def describe_group_comparison(test: dict) -> str:
    lines = []
    groups = test.get("groups") or []
    method = test.get("method") or "test"
    if not groups:
        return f"方法 {method}：未能确定分组。"
    left = groups[0]
    right = groups[1] if len(groups) > 1 else ""
    n = test.get("n") or ([test.get("n")] if test.get("n") else None)
    p_text = fmt_p(test.get("p"))
    p_holm = test.get("p_holm")
    if p_holm is not None:
        p_text += f"（Holm 校正后 p = {p_holm:.4f}）" if p_holm >= 1e-4 else "（Holm 校正后 p < 0.0001）"
    stat = test.get("statistic")
    df = test.get("df")
    stat_text = ""
    if stat is not None:
        stat_text = f"{method}：统计量 = {fmt_num(stat)}"
        if isinstance(df, list):
            stat_text += f"，df = {df[0]}, {df[1]}"
        elif df is not None:
            stat_text += f"，df = {fmt_num(df)}"
        stat_text += f"，{p_text}"
    else:
        stat_text = f"{method}：{p_text}"
    means = test.get("means")
    if means and groups:
        lines.append("组均值：" + "; ".join(f"{g} = {fmt_num(m)}" for g, m in zip(groups, means)) + "。")
    lines.append(stat_text)
    if test.get("difference") is not None:
        diff = test["difference"]
        ci = ci_text(test.get("ci_difference"))
        lines.append(f"{left} − {right} 的均值差 = {fmt_num(diff)}；{ci}。")
    if test.get("mean_difference") is not None and test.get("difference") is None:
        lines.append(f"{left} − {right} 的均值差 = {fmt_num(test['mean_difference'])}。")
    if test.get("effect"):
        lines.append(f"效应量 {effect_size_text(test['effect'])}，{size_label(test['effect'].get('d'))}。")
    if test.get("rank_biserial_r") is not None:
        lines.append(f"秩双列相关 r = {fmt_num(test['rank_biserial_r'])}（分布重叠程度）。")
    if test.get("eta_squared") is not None:
        lines.append(f"η² = {fmt_num(test['eta_squared'])}：组别解释了约 "
                     f"{100 * test['eta_squared']:.1f}% 的总变异。")
    if test.get("epsilon_squared") is not None:
        lines.append(f"ε² = {fmt_num(test['epsilon_squared'])}（秩效应量）。")
    if test.get("why"):
        lines.append(f"方法依据：{test['why']}。")
    if test.get("assumptions_ok") is False:
        lines.append("注意：正态性/方差齐性检验未通过，已按上面规则改用稳健方法或保守判读。")
    if test.get("note"):
        lines.append(f"备注：{test['note']}。")
    return " ".join(part for part in lines if part)


def describe_correlation(entry: dict) -> str:
    pear = entry.get("pearson") or {}
    r = pear.get("statistic")
    p = pear.get("p")
    ci = pear.get("ci")
    n = entry.get("n")
    if r is None:
        return f"{entry.get('left')} 与 {entry.get('right')}：不足以计算相关（n={n}）。"
    text = f"{entry['left']} 与 {entry['right']}：Pearson r = {fmt_num(r)}"
    if ci:
        text += f"（{ci_text(ci)}）"
    text += f"，{fmt_p(p)}，n = {n}"
    if pear.get("p_holm") is not None:
        text += f"（Holm 校正后 p = {pear['p_holm']:.4f}）"
    spear = entry.get("spearman") or {}
    if spear.get("statistic") is not None:
        text += f"；Spearman ρ = {fmt_num(spear['statistic'])}，{fmt_p(spear.get('p'))}"
    return text + "。"


def describe_regression(regression: dict) -> list[str]:
    if not regression.get("fitted"):
        return [f"回归未拟合：{regression.get('note', '样本不足')}"]
    model = regression["model"]
    lines = []
    lines.append(f"OLS 回归 {regression['target']} ~ {' + '.join(regression['predictors'])}："
                 f"n = {regression['n']}，R² = {fmt_num(model.get('r_squared'))}，"
                 f"调整 R² = {fmt_num(model.get('adj_r_squared'))}，"
                 f"F({model.get('p')}, {model.get('df_resid')}) = {fmt_num(model.get('f'))}，"
                 f"{fmt_p(model.get('f_p'))}。")
    for coef in model.get("coefficients") or []:
        if coef["term"] == "intercept":
            continue
        ci = coef.get("ci")
        lines.append(f"- {coef['term']}：每增加 1 个单位，{regression['target']} 平均变化 "
                     f"{fmt_num(coef['estimate'])}（{ci_text(ci)}），{fmt_p(coef.get('p'))}。")
    diagnostics = regression.get("diagnostics") or {}
    if diagnostics:
        vif = diagnostics.get("vif") or {}
        if vif:
            lines.append("共线性（VIF）：" + "，".join(f"{name}={value}" for name, value in
                                                    vif.items()) + "。")
        norm = diagnostics.get("residual_normality") or {}
        if norm.get("p") is not None:
            lines.append(f"残差正态性（{norm.get('test')}）：{fmt_p(norm['p'])}。")
        bp = diagnostics.get("breusch_pagan") or {}
        if bp.get("p") is not None:
            lines.append(f"Breusch-Pagan 异方差检验：LM={fmt_num(bp.get('lm'))}，"
                         f"df={bp.get('df')}，{fmt_p(bp['p'])}。")
        cooks = diagnostics.get("cooks_distance") or {}
        if cooks:
            lines.append(f"影响点：Cook 距离阈值 {cooks.get('threshold')}，"
                         f"超过阈值的观测 {cooks.get('above_4_over_n')} 个"
                         f"（最大 {cooks.get('max')}）。")
        for warning in diagnostics.get("warnings") or []:
            lines.append(f"诊断提示：{warning}")
    lines.append("回归系数是模型内的条件关联，不自动等于因果关系；预测变量之间存在相关时，"
                 "单个系数的解释需谨慎。")
    return lines


def caveats(result: dict) -> list[str]:
    notes = []
    plan = result.get("plan") or {}
    comparison = result.get("comparison") or {}
    tests = comparison.get("tests") or []
    primary = [t for t in tests if t.get("family") != "posthoc" and t.get("p") is not None]
    if len(primary) > 1:
        notes.append(f"共检验 {len(primary)} 个假设，已用 Holm 方法校正多重比较；"
                     f"未校正的 p 值不能单独作为显著证据。")
    for test in primary:
        p = test.get("p")
        if p is not None and 0.01 <= p < 0.05:
            notes.append(f"{test.get('outcome')}：p = {p:.4f} 接近阈值，结论对样本变化敏感，"
                         f"建议报告区间并说明不确定性。")
        effect = test.get("effect") or {}
        ci = (effect.get("ci") or {})
        if ci.get("low") is not None and ci.get("high") is not None and \
                ci["low"] < 0 < ci["high"]:
            notes.append(f"{test.get('outcome')}：效应量的置信区间跨过 0，"
                         f"不能排除“无差异”。")
        if test.get("assumptions_ok") is False:
            notes.append(f"{test.get('outcome')}：假设检验未通过（Shapiro/Levene），"
                         f"已改用稳健方法或需保守解读。")
    for column, rows in (result.get("outliers") or {}).items():
        if rows:
            notes.append(f"{column}：IQR 规则标出 {len(rows)} 个可疑值（行 {rows[:5]}），"
                         f"主分析保留它们，可另行复核；不自动删除。")
    for column, info in (result.get("descriptives") or {}).items():
        if isinstance(info, dict) and info.get("n", 0) < 3:
            notes.append(f"{column}：有效观测仅 {info.get('n')} 个，描述统计不稳定。")
    return notes


def interpretation_block(result: dict) -> dict:
    """Return {'summary': [...], 'tests': [...], 'regression': [...], 'caveats': [...]}."""
    plan = result.get("plan") or {}
    summary = []
    design = plan.get("design")
    if plan.get("group"):
        summary.append(f"设计：按 {plan['group']} 分组比较 "
                       f"{len(plan.get('outcomes') or [])} 个数值指标"
                       f"（设计判断：{plan.get('rule')}；组数 {len(plan.get('levels') or {}) and list(plan.get('levels', {}).values())[0]}）。")
    elif plan.get("target"):
        summary.append(f"设计：以 {plan['target']} 为目标做相关与回归分析。")
    else:
        summary.append("设计：无明确分组，输出描述统计与相关分析。")

    test_lines = []
    comparison = result.get("comparison") or {}
    for test in comparison.get("tests") or []:
        if test.get("family") == "posthoc":
            for pair in test.get("pairs") or []:
                test_lines.append(
                    f"[事后比较 {test.get('outcome')}] {pair['left']} vs {pair['right']}："
                    f"均值差 {fmt_num(pair.get('difference'))}，"
                    f"{fmt_p(pair.get('p'))}，Holm p = "
                    f"{fmt_num(pair.get('p_holm'), 4) if pair.get('p_holm') is not None else 'n/a'}，"
                    f"{effect_size_text(pair.get('effect'))}。")
        else:
            test_lines.append(describe_group_comparison(test))

    for test in result.get("group_categorical") or []:
        if test.get("p") is None:
            continue
        fisher = test.get("fisher") or {}
        test_lines.append(
            f"[分类结局 {test.get('outcome')} × {test.get('group')}] {test.get('method')}："
            f"statistic={fmt_num(test.get('statistic'))}，{fmt_p(test.get('p'))}"
            + (f"，Fisher {fmt_p(fisher.get('p'))}" if fisher.get("p") is not None else "")
            + (f"，Cramér's V={fmt_num(test.get('cramers_v'))}"
               if test.get("cramers_v") is not None else "") + "。")

    regression_lines = []
    if result.get("regression"):
        regression_lines = describe_regression(result["regression"])

    corr_lines = []
    for entry in (result.get("correlation") or {}).get("pairs") or []:
        corr_lines.append(describe_correlation(entry))

    return {"summary": summary, "tests": test_lines, "regression": regression_lines,
            "correlations": corr_lines, "caveats": caveats(result)}
