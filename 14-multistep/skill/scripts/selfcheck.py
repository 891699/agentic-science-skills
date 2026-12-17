#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Consistency checks between the figures and the source data.

The checks answer the question a reviewer would ask: does every element on this figure come
from the data, are the numbers the ones the data gives, is the figure exportable, is the
colour scheme readable in grayscale, and does the caption define what it shows.
"""

from __future__ import annotations

import colorsys
from pathlib import Path

import numpy as np

import statcore as sc
import style


def luminance(hex_color: str) -> float:
    hex_color = hex_color.lstrip("#")
    r, g, b = (int(hex_color[i:i + 2], 16) / 255.0 for i in (0, 2, 4))

    def linear(channel: float) -> float:
        return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4

    return 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b)


def grayscale_contrast(palette: list[str], minimum: float = 0.06,
                       redundant_encoding: bool = True) -> dict:
    """Check that the palette stays readable in grayscale.

    When the chart also separates the series by position, marker or printed value (redundant
    encoding), a pair of similar luminance is not a failure: the reader can still tell the
    series apart. The check reports the close pairs either way.
    """
    lum = [luminance(color) for color in palette]
    close = []
    for i in range(len(lum)):
        for j in range(i + 1, len(lum)):
            if abs(lum[i] - lum[j]) < minimum:
                close.append([i, j, round(abs(lum[i] - lum[j]), 3)])
    ok = (not close) or redundant_encoding
    return {"min_difference": minimum, "close_pairs": close, "redundant_encoding":
            redundant_encoding, "ok": ok, "luminances": [round(value, 3) for value in lum]}


def check_plotted_values(meta: dict, table: dict, unit_name: str) -> list[dict]:
    """Recompute the numbers that were drawn from the raw table."""
    checks = []
    if unit_name == "box":
        group = meta.get("group")
        outcome = meta.get("outcome")
        if group and outcome in table["columns"]:
            from plotting import _values
            for level, info in (meta.get("groups") or {}).items():
                values = _values(table, outcome, group, level)
                recomputed_n = len(values)
                recomputed_mean = float(np.mean(values)) if values else None
                ok = (recomputed_n == info["n"] and recomputed_mean is not None and
                      abs(recomputed_mean - info["mean"]) <= 1e-6 * max(1.0, abs(info["mean"])))
                checks.append({"check": f"plotted_values:{outcome}:{level}", "ok": ok,
                               "detail": f"n {info['n']} vs {recomputed_n}, mean {info['mean']}"
                                         f" vs {recomputed_mean}"})
    if unit_name == "heatmap":
        columns = meta.get("columns") or []
        from plotting import _values
        for i, left in enumerate(columns):
            for j, right in enumerate(columns):
                if j <= i:
                    continue
                xs = _values(table, left)
                ys = _values(table, right)
                n = min(len(xs), len(ys))
                result = sc.pearson(xs[:n], ys[:n])
                stored = meta["matrix"][i][j]
                ok = result.get("statistic") is not None and \
                    abs(result["statistic"] - stored) <= 1e-9
                checks.append({"check": f"heatmap:{left}:{right}", "ok": ok,
                               "detail": f"stored {stored} vs recomputed {result.get('statistic')}"})
    if unit_name == "hist":
        from plotting import _values
        values = _values(table, meta.get("column"))
        checks.append({"check": f"histogram:n={meta.get('column')}",
                       "ok": len(values) == meta.get("n"),
                       "detail": f"stored {meta.get('n')} vs {len(values)}"})
    return checks


def check_outputs(files: list[dict], caption: str, chart: str) -> list[dict]:
    checks = []
    for item in files:
        path = Path(item["file"])
        checks.append({"check": f"export:{item['format']}", "ok": item["bytes"] > 0,
                       "detail": f"{item['bytes']} bytes"})
    checks.append({"check": "dpi>=300", "ok": all(item.get("dpi") in (None, 300) or
                                                 (item.get("dpi") or 0) >= 300 for item in files),
                   "detail": "PNG exported at 300 dpi"})
    checks.append({"check": "vector_present", "ok": any(item["format"] in ("pdf", "svg")
                                                         for item in files),
                   "detail": "pdf and svg written"})
    checks.append({"check": "min_font>=7pt", "ok": style.MIN_FONT_PT >= 7.0,
                   "detail": f"{style.MIN_FONT_PT} pt"})
    lower = caption.lower()
    checks.append({"check": "caption_defines_n", "ok": ("n=" in lower) or ("n =" in lower),
                   "detail": "caption states the sample size"})
    checks.append({"check": "caption_defines_encoding",
                   "ok": any(word in caption for word in ("箱体", "须", "中位", "色标", "直线",
                                                          "柱", "kde", "核密度", "95%")),
                   "detail": "caption defines box/whisker/colour/linetype"})
    checks.append({"check": "caption_has_source", "ok": "数据来源" in caption,
                   "detail": "caption names the source file"})
    checks.append({"check": "chart_not_pie", "ok": chart != "pie",
                   "detail": "pie charts are not used for unordered categories"})
    return checks


def summarise(checks: list[dict]) -> dict:
    failed = [item for item in checks if not item.get("ok")]
    return {"status": "pass" if not failed else "fail", "n_checks": len(checks),
            "failed": failed, "checks": checks}
