#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Publication style: figure width, font sizes, colour palette, export settings.

The numbers here are the ones the checker later verifies: a single-column figure is 3.5 in
wide, the smallest text is 7 pt, panels are exported at 300 dpi as PNG plus vector PDF and
SVG with TrueType text embedded (``pdf.fonttype = 42``), so the text stays selectable and
looks the same on another machine.
"""

from __future__ import annotations

import json
import warnings
from pathlib import Path

# Okabe-Ito: distinguishable for the three common colour-vision deficiencies and in grayscale
PALETTE = ["#0072B2", "#E69F00", "#009E73", "#CC79A7", "#56B4E9", "#D55E00", "#F0E442",
           "#000000"]
MARKERS = ["o", "s", "^", "D", "v", "P", "X", "*"]

SINGLE_COLUMN_IN = 3.5
DOUBLE_COLUMN_IN = 7.0
MIN_FONT_PT = 7.0
DPI = 300
BASE_FONT_PT = 8.0
TICK_FONT_PT = 7.0

CJK_FONTS = ["Noto Sans CJK SC", "Noto Sans CJK JP", "Source Han Sans SC", "Microsoft YaHei",
             "SimHei", "WenQuanYi Micro Hei", "PingFang SC", "Heiti SC", "Arial Unicode MS"]


def theme() -> dict:
    return {
        "palette": PALETTE,
        "markers": MARKERS,
        "single_column_in": SINGLE_COLUMN_IN,
        "double_column_in": DOUBLE_COLUMN_IN,
        "min_font_pt": MIN_FONT_PT,
        "base_font_pt": BASE_FONT_PT,
        "tick_font_pt": TICK_FONT_PT,
        "dpi": DPI,
        "formats": ["png", "pdf", "svg"],
        "pdf_fonttype": 42,
        "font_stack": ["DejaVu Sans", "Arial", "Helvetica"] + CJK_FONTS,
    }


def has_cjk(text: str) -> bool:
    return any("\u4e00" <= char <= "\u9fff" for char in text or "")


def available_cjk_font() -> str | None:
    try:
        from matplotlib import font_manager  # type: ignore
    except Exception:  # noqa: BLE001
        return None
    names = {font.name for font in font_manager.fontManager.ttflist}
    for candidate in CJK_FONTS:
        if candidate in names:
            return candidate
    return None


def ascii_safe(text: str) -> str:
    """Drop CJK characters when no CJK font is available, so labels stay readable."""
    if not has_cjk(text):
        return text
    return "".join(char if ord(char) < 0x2E80 else "" for char in text).strip()


def apply_style(cjk_ok: bool = False) -> dict:
    """Set matplotlib rcParams for publication export; return what was applied."""
    import matplotlib  # type: ignore
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt  # type: ignore

    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": (["DejaVu Sans", "Arial", "Helvetica"] +
                            (["Noto Sans CJK SC"] if cjk_ok else [])),
        "font.size": BASE_FONT_PT,
        "axes.labelsize": BASE_FONT_PT,
        "axes.titlesize": BASE_FONT_PT + 0.5,
        "xtick.labelsize": TICK_FONT_PT,
        "ytick.labelsize": TICK_FONT_PT,
        "legend.fontsize": TICK_FONT_PT,
        "axes.linewidth": 0.6,
        "xtick.major.width": 0.5,
        "ytick.major.width": 0.5,
        "lines.linewidth": 1.2,
        "lines.markersize": 4,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "figure.dpi": 150,
        "savefig.dpi": DPI,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "svg.fonttype": "none",
        "savefig.bbox": "tight",
        "savefig.pad_inches": 0.02,
        "axes.grid": False,
        "legend.frameon": False,
    })
    return {"applied": True, "min_font_pt": MIN_FONT_PT, "dpi": DPI}


def save_figure(fig, out_dir: Path, stem: str) -> list[dict]:
    """Export PNG, PDF and SVG; return what was written with sizes."""
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for ext in ("png", "pdf", "svg"):
        path = out_dir / f"{stem}.{ext}"
        fig.savefig(path, format=ext, dpi=DPI)
        written.append({"format": ext, "file": path.name, "bytes": path.stat().st_size,
                        "dpi": DPI if ext == "png" else None})
    return written
