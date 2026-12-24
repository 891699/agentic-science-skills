#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Figure builders. Each returns the figure and the numbers that were actually drawn.

The numbers returned are the ones the self-check compares against the source table: the
group sizes, means, medians and quartiles behind a box plot, the coefficients behind a
forest plot, the r values behind a heatmap.
"""

from __future__ import annotations

import datetime as dt
import math

import numpy as np

import dataio
import statcore as sc
import style


def _label(text: str, unit: str = "", cjk_ok: bool = True) -> str:
    base = text if cjk_ok else style.ascii_safe(text)
    if unit:
        return f"{base} ({unit})"
    return base


def _values(table: dict, column: str, where: str | None = None, level: str | None = None):
    columns = table["columns"]
    index = columns.index(column)
    w_index = columns.index(where) if where else None
    out = []
    for row in table["rows"]:
        if w_index is not None:
            key = (row[w_index] if w_index < len(row) else "").strip()
            if key != level:
                continue
        raw = row[index] if index < len(row) else ""
        if dataio.is_missing(raw):
            continue
        number = dataio.parse_number(raw)
        if number is not None:
            out.append(number)
    return out


def box_strip(table: dict, types: dict, group: str, outcome: str, stats_result: dict,
              units: dict, cjk_ok: bool, width: float = style.SINGLE_COLUMN_IN,
              pairwise: list | None = None):
    import matplotlib.pyplot as plt  # type: ignore
    levels = sorted({(row[table["columns"].index(group)] or "").strip()
                     for row in table["rows"]})
    levels = [level for level in levels if level and not dataio.is_missing(level)]
    groups = {level: _values(table, outcome, group, level) for level in levels}
    groups = {level: values for level, values in groups.items() if values}
    fig, ax = plt.subplots(figsize=(width, 2.7))
    data = [groups[level] for level in groups]
    positions = list(range(len(data)))
    bp = ax.boxplot(data, positions=positions, widths=0.5, patch_artist=True,
                    showfliers=False,
                    medianprops={"color": "black", "linewidth": 1.0},
                    whiskerprops={"color": "#444444", "linewidth": 0.8},
                    capprops={"color": "#444444", "linewidth": 0.8},
                    boxprops={"linewidth": 0.8})
    for patch, position in zip(bp["boxes"], positions):
        patch.set_facecolor(style.PALETTE[position % len(style.PALETTE)])
        patch.set_alpha(0.35)
    rng = np.random.default_rng(20250101)
    for position, values in zip(positions, data):
        jitter = rng.uniform(-0.12, 0.12, size=len(values))
        ax.scatter(np.full(len(values), position) + jitter, values, s=6, alpha=0.55,
                   color=style.PALETTE[position % len(style.PALETTE)],
                   edgecolors="none", zorder=3)
    ax.set_xticks(positions)
    ax.set_xticklabels([f"{level}\n(n={len(groups[level])})" for level in groups])
    unit = (units or {}).get(outcome, "")
    ax.set_ylabel(_label(outcome, unit, cjk_ok))
    ax.set_xlabel(_label(group, "", cjk_ok))
    if stats_result and stats_result.get("p") is not None:
        p = stats_result["p"]
        method = stats_result.get("method") or "test"
        text = f"{method}: p = {p:.4g}" if p >= 1e-4 else f"{method}: p < 0.0001"
        if stats_result.get("p_holm") is not None:
            text += f" (Holm {stats_result['p_holm']:.4g})"
        ax.set_title(text, fontsize=style.TICK_FONT_PT + 0.5)
    data_min = min(min(v) for v in data)
    data_max = max(max(v) for v in data)
    ax.set_ylim(bottom=data_min - 0.12 * (data_max - data_min + 1e-9))
    shown_pairs = []
    if pairwise and len(groups) >= 2:
        lookup = {level: index for index, level in enumerate(groups)}
        span = data_max - data_min + 1e-9
        step = 0.13 * span
        top = data_max + step
        for pair in pairwise:
            left, right = pair.get("left"), pair.get("right")
            if left not in lookup or right not in lookup:
                continue
            p_value = pair.get("p_holm") if pair.get("p_holm") is not None else pair.get("p")
            if p_value is None or p_value >= 0.05:
                continue
            x1, x2 = lookup[left], lookup[right]
            if x1 > x2:
                x1, x2 = x2, x1
            stars = "***" if p_value < 0.001 else ("**" if p_value < 0.01 else "*")
            ax.plot([x1, x1, x2, x2], [top - step * 0.3, top, top, top - step * 0.3],
                    color="#444444", linewidth=0.7)
            label = stars if p_value < 0.001 else f"{stars} p={p_value:.2g}"
            ax.text((x1 + x2) / 2, top + step * 0.05, label, ha="center", va="bottom",
                    fontsize=max(5.5, style.TICK_FONT_PT - 1.5), color="#333333")
            shown_pairs.append({"left": left, "right": right, "p_holm": pair.get("p_holm"),
                                "p": pair.get("p"), "mark": stars})
            top += step
        if shown_pairs:
            ax.set_ylim(top=top + step * 0.35)
    fig.tight_layout()
    drawn = {level: {"n": len(groups[level]), "mean": float(np.mean(groups[level])),
                     "median": float(np.median(groups[level])),
                     "q1": float(np.percentile(groups[level], 25)),
                     "q3": float(np.percentile(groups[level], 75))} for level in groups}
    return fig, {"groups": drawn, "levels": list(groups), "outcome": outcome,
                 "group": group, "pairwise_shown": shown_pairs,
                 "plotted_values": {k: [float(v) for v in vv]
                                    for k, vv in groups.items()}}


def scatter_fit(table: dict, types: dict, x_column: str, y_column: str, stats_result: dict,
                units: dict, cjk_ok: bool):
    import matplotlib.pyplot as plt  # type: ignore
    xs = _values(table, x_column)
    ys = _values(table, y_column)
    n = min(len(xs), len(ys))
    xs, ys = xs[:n], ys[:n]
    fig, ax = plt.subplots(figsize=(style.SINGLE_COLUMN_IN, 2.7))
    ax.scatter(xs, ys, s=8, alpha=0.55, color=style.PALETTE[0], edgecolors="none")
    coef = stats_result.get("slope")
    intercept = stats_result.get("intercept")
    if coef is not None and intercept is not None:
        grid = np.linspace(min(xs), max(xs), 100)
        ax.plot(grid, intercept + coef * grid, color=style.PALETTE[5], linewidth=1.2)
    ax.set_xlabel(_label(x_column, (units or {}).get(x_column, ""), cjk_ok))
    ax.set_ylabel(_label(y_column, (units or {}).get(y_column, ""), cjk_ok))
    note = []
    if stats_result.get("r") is not None:
        note.append(f"r = {stats_result['r']:.3f}")
    if stats_result.get("p") is not None:
        note.append(f"p = {stats_result['p']:.3g}" if stats_result["p"] >= 1e-4
                    else "p < 0.0001")
    note.append(f"n = {n}")
    ax.set_title("; ".join(note), fontsize=style.TICK_FONT_PT + 0.5)
    fig.tight_layout()
    return fig, {"x": x_column, "y": y_column, "n": n, "r": stats_result.get("r"),
                 "plotted_values": {"x": xs, "y": ys}}


def coefficient_plot(coefficients: list[dict], target: str, cjk_ok: bool):
    import matplotlib.pyplot as plt  # type: ignore
    terms = [c for c in coefficients if c["term"] != "intercept"]
    if not terms:
        return None, {"terms": []}
    names = [c["term"] for c in terms]
    estimates = [c["estimate"] for c in terms]
    lows = [(c.get("ci") or {}).get("low") for c in terms]
    highs = [(c.get("ci") or {}).get("high") for c in terms]
    height = max(1.8, 0.28 * len(terms) + 0.8)
    fig, ax = plt.subplots(figsize=(style.SINGLE_COLUMN_IN, height))
    positions = list(range(len(terms)))[::-1]
    for position, estimate, low, high in zip(positions, estimates, lows, highs):
        ax.plot([low, high], [position, position], color=style.PALETTE[0], linewidth=1.1)
        ax.plot([estimate], [position], "o", color=style.PALETTE[5], markersize=4)
    ax.axvline(0, color="#888888", linewidth=0.6, linestyle="--")
    ax.set_yticks(positions)
    ax.set_yticklabels(names, fontsize=style.TICK_FONT_PT)
    ax.set_xlabel(_label(f"coefficient on {target} (95% CI)", "", cjk_ok))
    ax.set_title("OLS coefficients", fontsize=style.TICK_FONT_PT + 0.5)
    fig.tight_layout()
    return fig, {"terms": names, "estimates": estimates, "lows": lows, "highs": highs}


def correlation_heatmap(table: dict, types: dict, columns: list[str], cjk_ok: bool):
    import matplotlib.pyplot as plt  # type: ignore
    matrix = []
    for i, left in enumerate(columns):
        row = []
        for j, right in enumerate(columns):
            xs = _values(table, left)
            ys = _values(table, right)
            n = min(len(xs), len(ys))
            result = sc.pearson(xs[:n], ys[:n]) if n >= 3 else {"statistic": None}
            row.append(result.get("statistic") if result.get("statistic") is not None else 0.0)
        matrix.append(row)
    height = max(2.2, 0.38 * len(columns) + 0.9)
    fig, ax = plt.subplots(figsize=(height, height))
    image = ax.imshow(matrix, vmin=-1, vmax=1, cmap="RdBu_r")
    ax.set_xticks(range(len(columns)))
    ax.set_xticklabels(columns, rotation=45, ha="right", fontsize=style.TICK_FONT_PT)
    ax.set_yticks(range(len(columns)))
    ax.set_yticklabels(columns, fontsize=style.TICK_FONT_PT)
    for i in range(len(columns)):
        for j in range(len(columns)):
            value = matrix[i][j]
            ax.text(j, i, f"{value:.2f}", ha="center", va="center",
                    fontsize=style.TICK_FONT_PT - 1, color="white" if abs(value) > 0.55 else "black")
    colorbar = fig.colorbar(image, ax=ax, fraction=0.046, pad=0.04)
    colorbar.set_label("Pearson r", fontsize=style.TICK_FONT_PT)
    colorbar.ax.tick_params(labelsize=style.TICK_FONT_PT - 1)
    fig.tight_layout()
    return fig, {"matrix": matrix, "columns": list(columns)}


def histogram(table: dict, types: dict, column: str, units: dict, cjk_ok: bool):
    import matplotlib.pyplot as plt  # type: ignore
    values = _values(table, column)
    fig, ax = plt.subplots(figsize=(style.SINGLE_COLUMN_IN, 2.6))
    ax.hist(values, bins="auto", color=style.PALETTE[0], alpha=0.55, edgecolor="white",
            linewidth=0.4)
    if len(values) > 3:
        try:
            from scipy import stats as _sp  # type: ignore
            density = _sp.gaussian_kde(values)
            grid = np.linspace(min(values), max(values), 200)
            ax.plot(grid, density(grid) * len(values) * (max(values) - min(values)) / 20,
                    color=style.PALETTE[5], linewidth=1.1)
        except Exception:  # noqa: BLE001
            pass
    ax.set_xlabel(_label(column, (units or {}).get(column, ""), cjk_ok))
    ax.set_ylabel("count")
    ax.set_title(f"n = {len(values)}, median = {np.median(values):.3g}",
                 fontsize=style.TICK_FONT_PT + 0.5)
    fig.tight_layout()
    return fig, {"column": column, "n": len(values), "median": float(np.median(values)),
                 "plotted_values": {"values": values}}


def paired_slope(table: dict, types: dict, pairs: list, units: dict, cjk_ok: bool):
    import matplotlib.pyplot as plt  # type: ignore
    left, right = pairs[0]
    xs = _values(table, left)
    ys = _values(table, right)
    n = min(len(xs), len(ys))
    fig, ax = plt.subplots(figsize=(style.SINGLE_COLUMN_IN, 2.7))
    for a, b in zip(xs[:n], ys[:n]):
        ax.plot([0, 1], [a, b], color=style.PALETTE[0], alpha=0.35, linewidth=0.8)
    ax.plot([0], [np.mean(xs[:n])], "o", color=style.PALETTE[5], markersize=5)
    ax.plot([1], [np.mean(ys[:n])], "o", color=style.PALETTE[5], markersize=5)
    ax.set_xticks([0, 1])
    ax.set_xticklabels([left, right])
    ax.set_xlim(-0.2, 1.2)
    ax.set_ylabel(_label("value", (units or {}).get(right, ""), cjk_ok))
    ax.set_title(f"paired, n = {n}", fontsize=style.TICK_FONT_PT + 0.5)
    fig.tight_layout()
    return fig, {"left": left, "right": right, "n": n,
                 "plotted_values": {"left": xs[:n], "right": ys[:n]}}


def time_line(table: dict, types: dict, date_column: str, value_column: str, units: dict,
              cjk_ok: bool):
    import matplotlib.pyplot as plt  # type: ignore
    import matplotlib.dates as mdates  # type: ignore
    columns = table["columns"]
    d_index = columns.index(date_column)
    v_index = columns.index(value_column)
    points = []
    for row in table["rows"]:
        raw_date = row[d_index] if d_index < len(row) else ""
        raw_value = row[v_index] if v_index < len(row) else ""
        if dataio.is_missing(raw_value):
            continue
        number = dataio.parse_number(raw_value)
        if number is None:
            continue
        parsed = dataio.parse_number(raw_date)
        try:
            if parsed is not None:
                when = dt.datetime.fromordinal(dt.date(1899, 12, 30).toordinal() + int(parsed))
            else:
                when = dt.datetime.fromisoformat(raw_date.replace("/", "-").strip()[:10])
        except Exception:  # noqa: BLE001
            continue
        points.append((when, number))
    points.sort()
    fig, ax = plt.subplots(figsize=(style.SINGLE_COLUMN_IN, 2.6))
    if points:
        px = [p[0] for p in points]
        py = [p[1] for p in points]
        ax.plot(px, py, marker="o", markersize=3, color=style.PALETTE[0], linewidth=1.0)
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m-%d"))
        ax.tick_params(axis="x", rotation=30)
    ax.set_xlabel(_label(date_column, "", cjk_ok))
    ax.set_ylabel(_label(value_column, (units or {}).get(value_column, ""), cjk_ok))
    ax.set_title(f"n = {len(points)}", fontsize=style.TICK_FONT_PT + 0.5)
    fig.tight_layout()
    return fig, {"date": date_column, "value": value_column, "n": len(points),
                 "plotted_values": {"dates": [p[0].isoformat() for p in points],
                                    "values": [p[1] for p in points]}}


def bar_counts(table: dict, types: dict, group: str, column: str, stats_result: dict | None,
               units: dict, cjk_ok: bool, width: float = style.SINGLE_COLUMN_IN):
    """Grouped bars of category counts per group (categorical outcome × group)."""
    import matplotlib.pyplot as plt  # type: ignore
    columns = table["columns"]
    g_index, c_index = columns.index(group), columns.index(column)
    levels = sorted({(row[g_index] or "").strip() for row in table["rows"]})
    levels = [level for level in levels if level and not dataio.is_missing(level)]
    categories = sorted({(row[c_index] or "").strip() for row in table["rows"]})
    categories = [item for item in categories if item and not dataio.is_missing(item)]
    counts = {level: {category: 0 for category in categories} for level in levels}
    for row in table["rows"]:
        level = (row[g_index] or "").strip()
        category = (row[c_index] or "").strip()
        if level in counts and category in counts[level]:
            counts[level][category] += 1
    fig, ax = plt.subplots(figsize=(width, 2.7))
    n_groups = len(levels)
    n_cats = max(1, len(categories))
    bar_width = 0.8 / n_cats
    for cat_index, category in enumerate(categories):
        values = [counts[level][category] for level in levels]
        positions = [i - 0.4 + bar_width / 2 + cat_index * bar_width for i in range(n_groups)]
        ax.bar(positions, values, width=bar_width,
               color=style.PALETTE[cat_index % len(style.PALETTE)], label=category,
               edgecolor="white", linewidth=0.3)
        for xpos, value in zip(positions, values):
            if value:
                ax.text(xpos, value, str(value), ha="center", va="bottom",
                        fontsize=max(5.5, style.TICK_FONT_PT - 1.5), color="#333333")
    ax.set_xticks(range(n_groups))
    ax.set_xticklabels([f"{level}\n(n={sum(counts[level].values())})" for level in levels],
                       fontsize=style.TICK_FONT_PT)
    ax.set_ylabel("count", fontsize=style.TICK_FONT_PT + 1)
    ax.set_xlabel(_label(group, "", cjk_ok), fontsize=style.TICK_FONT_PT + 1)
    ax.legend(title=_label(column, "", cjk_ok), frameon=False,
              fontsize=max(5.5, style.TICK_FONT_PT - 1.5), title_fontsize=max(5.5, style.TICK_FONT_PT - 1.5))
    if stats_result and stats_result.get("p") is not None:
        p_value = stats_result["p"]
        method = stats_result.get("method") or stats_result.get("test") or "test"
        text = f"{method}: p = {p_value:.4g}" if p_value >= 1e-4 else f"{method}: p < 0.0001"
        ax.set_title(text, fontsize=style.TICK_FONT_PT + 0.5)
    fig.tight_layout()
    meta = {"levels": levels, "categories": categories, "counts": counts, "group": group,
            "column": column, "n": len(table["rows"]),
            "plotted_values": {level: sum(counts[level].values()) for level in levels}}
    return fig, meta


def panel_box_strip(table: dict, types: dict, group: str, outcomes: list[str],
                    stats_by_outcome: dict, units: dict, cjk_ok: bool,
                    letters: str = "ABCDEF") -> tuple:
    """A multi-panel figure: one box+strip panel per outcome with panel letters."""
    import matplotlib.pyplot as plt  # type: ignore
    outcomes = outcomes[:6]
    n = len(outcomes)
    columns = 2 if n > 1 else 1
    rows = (n + columns - 1) // columns
    fig, axes = plt.subplots(rows, columns, figsize=(style.DOUBLE_COLUMN_IN,
                                                     max(2.4, 2.5 * rows)),
                             squeeze=False)
    panels = []
    for index, outcome in enumerate(outcomes):
        ax = axes[index // columns][index % columns]
        levels = sorted({(row[table["columns"].index(group)] or "").strip()
                         for row in table["rows"]})
        levels = [level for level in levels if level and not dataio.is_missing(level)]
        groups = {level: _values(table, outcome, group, level) for level in levels}
        groups = {level: values for level, values in groups.items() if values}
        positions = list(range(len(groups)))
        data = [groups[level] for level in groups]
        if not data:
            ax.axis("off")
            continue
        bp = ax.boxplot(data, positions=positions, widths=0.5, patch_artist=True,
                        showfliers=False,
                        medianprops={"color": "black", "linewidth": 0.9},
                        whiskerprops={"color": "#444444", "linewidth": 0.7},
                        capprops={"color": "#444444", "linewidth": 0.7},
                        boxprops={"linewidth": 0.7})
        for patch, position in zip(bp["boxes"], positions):
            patch.set_facecolor(style.PALETTE[position % len(style.PALETTE)])
            patch.set_alpha(0.35)
        rng = np.random.default_rng(20250101)
        for position, values in zip(positions, data):
            jitter = rng.uniform(-0.12, 0.12, size=len(values))
            ax.scatter(np.full(len(values), position) + jitter, values, s=4, alpha=0.5,
                       color=style.PALETTE[position % len(style.PALETTE)],
                       edgecolors="none", zorder=3)
        ax.set_xticks(positions)
        ax.set_xticklabels([f"{level}\n(n={len(groups[level])})" for level in groups],
                           fontsize=max(5, style.TICK_FONT_PT - 1.5))
        ax.set_ylabel(_label(outcome, (units or {}).get(outcome, ""), cjk_ok),
                      fontsize=style.TICK_FONT_PT)
        stats = stats_by_outcome.get(outcome) or {}
        if stats.get("p") is not None:
            p_value = stats["p"]
            text = f"{stats.get('method', 'test')}: p = {p_value:.4g}" if p_value >= 1e-4 \
                else f"{stats.get('method', 'test')}: p < 0.0001"
            ax.set_title(text, fontsize=style.TICK_FONT_PT)
        letter = letters[index] if index < len(letters) else str(index + 1)
        ax.text(-0.16, 1.08, letter, transform=ax.transAxes, fontsize=style.BASE_FONT_PT + 2,
                fontweight="bold", va="bottom", ha="left")
        panels.append({"letter": letter, "outcome": outcome, "p": stats.get("p"),
                       "method": stats.get("method"),
                       "n_per_group": {level: len(groups[level]) for level in groups}})
    for index in range(n, rows * columns):
        axes[index // columns][index % columns].axis("off")
    fig.tight_layout()
    return fig, {"panels": panels, "group": group, "outcomes": outcomes,
                 "plotted_values": {panel["outcome"]: panel["n_per_group"] for panel in panels}}
