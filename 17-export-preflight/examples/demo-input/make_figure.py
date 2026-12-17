#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EXAMPLE ONLY synthetic plot script: defines make_figure() for export testing."""

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # type: ignore
import numpy as np  # type: ignore

plt.rcParams["svg.fonttype"] = "none"


def make_figure():
    fig, ax = plt.subplots(figsize=(4.2, 3.0))
    x = np.linspace(0, 10, 60)
    ax.plot(x, np.sin(x), lw=2.4, color="#0072B2", label="control")
    ax.plot(x, np.cos(x), lw=0.3, color="#D55E00", label="treated")
    ax.set_xlabel("Time (h)")
    ax.set_ylabel("Signal (µV)")
    ax.set_title("Response at 25 °C, p < 0.05")
    ax.legend(frameon=False, fontsize=8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    return fig
