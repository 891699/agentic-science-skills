#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Figure captions that can be read without the main text.

A caption states what is plotted, how many observations are behind it, what the box, the
whiskers or the error bar mean, which test produced the p-value, the units and the source
file. Anything the figure does not define itself is defined here.
"""

from __future__ import annotations


def fmt_p(p) -> str:
    if p is None:
        return "n/a"
    if p < 1e-4:
        return "p < 0.0001"
    return f"p = {p:.4f}"


def group_caption(meta: dict, outcome: str, group: str, stats: dict, units: dict,
                  source: str, cjk_ok: bool) -> str:
    unit = (units or {}).get(outcome)
    unit_text = f"（单位 {unit}）" if unit else "（单位：数据字典未给出）"
    groups = meta.get("levels") or []
    n_text = "，".join(f"{level} n={meta['groups'][level]['n']}" for level in groups
                      if level in (meta.get("groups") or {}))
    p_text = ""
    if stats and stats.get("p") is not None:
        p_text = f"{stats.get('method')}，{fmt_p(stats.get('p'))}"
        if stats.get("p_holm") is not None:
            p_text += f"，Holm 校正后 p = {stats['p_holm']:.4f}"
        if stats.get("eta_squared") is not None:
            p_text += f"，η² = {stats['eta_squared']:.3f}"
        if (stats.get("effect") or {}).get("d") is not None:
            effect = stats["effect"]
            p_text += f"，Cohen's d = {effect['d']:.2f}"
            if effect.get("ci"):
                p_text += f"（95% CI {effect['ci'].get('low'):.2f}–{effect['ci'].get('high'):.2f}）"
    return (f"**按 {group} 分组的 {outcome} 分布**{unit_text}。箱体为四分位距（Q1–Q3），"
            f"中位线为中位数，须为 1.5×IQR，点表示每个观测（均匀抖动以免重叠）；"
            f"{n_text}。{p_text}。数据来源：{source}。")


def heatmap_caption(meta: dict, stats: dict, source: str) -> str:
    columns = meta.get("columns") or []
    return (f"**{len(columns)} 个数值变量的 Pearson 相关系数矩阵**。色标固定为 −1 到 1 的发散"
            f"配色（灰度下仍可辨认），单元格内标注 r 值；对角线为 1。"
            f"样本量 n = {stats.get('n') or '见数据概要'}。数据来源：{source}。")


def scatter_caption(meta: dict, stats: dict, units: dict, source: str) -> str:
    x, y = meta.get("x"), meta.get("y")
    unit_x = (units or {}).get(x) or "未给出"
    unit_y = (units or {}).get(y) or "未给出"
    r_value = meta.get("r")
    r_text = f"{r_value:.3f}" if isinstance(r_value, (int, float)) else "n/a"
    return (f"**{x} 与 {y} 的散点图**（单位分别为 {unit_x}、{unit_y}）。"
            f"n = {meta.get('n')}；每个点为一个观测；直线为最小二乘拟合。"
            f"Pearson r = {r_text}。数据来源：{source}。")


def coefficient_caption(meta: dict, target: str, source: str, n: int | None = None) -> str:
    n_text = f"n = {n}；" if n else ""
    return (f"**OLS 回归系数（{target} 为因变量）**。{n_text}"
            f"点为系数估计，须为 95% 置信区间，虚线为 0；每个自变量对应一个系数。"
            f"数据来源：{source}。")


def histogram_caption(meta: dict, units: dict, source: str) -> str:
    column = meta.get("column")
    return (f"**{column} 的分布**（单位：{(units or {}).get(column, '未给出')}）。"
            f"柱为计数，曲线为核密度估计（按柱宽缩放）；n = {meta.get('n')}，"
            f"中位数 = {meta.get('median')}。数据来源：{source}。")


def paired_caption(meta: dict, source: str) -> str:
    return (f"**配对观测（{meta.get('left')} → {meta.get('right')}）**。每条线为一个配对，"
            f"点为组均值；n = {meta.get('n')} 对。数据来源：{source}。")


def time_caption(meta: dict, units: dict, source: str) -> str:
    return (f"**{meta.get('value')} 的时间序列**（单位：{(units or {}).get(meta.get('value'), '未给出')}）。"
            f"横轴为 {meta.get('date')}，n = {meta.get('n')}；折线连接按时间排序的观测。"
            f"数据来源：{source}。")
