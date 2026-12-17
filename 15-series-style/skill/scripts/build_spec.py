#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Draw a new (or replacement) figure from a figure spec and the series style kit.

Used when the case asks for an added or replaced figure rather than restyling an existing
SVG. Node boxes, labels, arrows and raster assets are drawn with matplotlib so the same
spec yields an editable SVG (text kept as text) and a PNG at 300 dpi.
"""

from __future__ import annotations

import json
from pathlib import Path

import stylekit


def _setup(style: dict):
    import matplotlib  # type: ignore
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt  # type: ignore
    from matplotlib import font_manager  # type: ignore
    names = {font.name for font in font_manager.fontManager.ttflist}
    family = next((name for name in style["font_family"] if name in names), "DejaVu Sans")
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": [family] + ["DejaVu Sans"],
        "font.size": style["font_sizes"].get("label", 10.0),
        "svg.fonttype": "none",
        "savefig.dpi": 300,
    })
    return plt


def _draw_box(ax, node: dict, style: dict, index: int) -> None:
    from matplotlib.patches import FancyBboxPatch  # type: ignore
    x, y = float(node.get("x", 0.1)), float(node.get("y", 0.1))
    w, h = float(node.get("w", 0.18)), float(node.get("h", 0.12))
    fill_index = int(node.get("color", index)) % max(1, len(style["palette"]))
    face = style["palette"][fill_index] if node.get("filled", True) else "none"
    box = FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0.005,rounding_size=0.02",
                         linewidth=style["stroke_widths"].get("normal", 1.2),
                         edgecolor=style.get("edge_color", "#333333"), facecolor=face,
                         alpha=0.85 if face != "none" else 1.0)
    ax.add_patch(box)
    label = node.get("label", node.get("id", ""))
    ax.text(x + w / 2, y + h / 2, label, ha="center", va="center", wrap=True,
            fontsize=style["font_sizes"].get("label", 10.0),
            color="#ffffff" if face != "none" else style.get("text_color", "#1a1a1a"))


def _draw_arrow(ax, edge: dict, nodes: dict, style: dict) -> None:
    source, target = nodes.get(edge.get("from")), nodes.get(edge.get("to"))
    if not source or not target:
        return
    sx, sy = float(source.get("x", 0.1)), float(source.get("y", 0.1))
    sw, sh = float(source.get("w", 0.18)), float(source.get("h", 0.12))
    tx, ty = float(target.get("x", 0.1)), float(target.get("y", 0.1))
    tw, th = float(target.get("w", 0.18)), float(target.get("h", 0.12))
    # connect the facing edges of the two boxes, never through their centres
    if abs((ty + th / 2) - (sy + sh / 2)) < max(sh, th) * 0.5:
        if tx > sx:
            start, end = (sx + sw, sy + sh / 2), (tx, ty + th / 2)
        else:
            start, end = (sx, sy + sh / 2), (tx + tw, ty + th / 2)
    elif ty > sy:
        start, end = (sx + sw / 2, sy + sh), (tx + tw / 2, ty)
    else:
        start, end = (sx + sw / 2, sy), (tx + tw / 2, ty + th)
    ax.annotate("", xy=end, xytext=start,
                arrowprops={"arrowstyle": "-|>", "color": style.get("edge_color", "#333333"),
                            "linewidth": style["stroke_widths"].get("normal", 1.2),
                            "shrinkA": 2, "shrinkB": 2})
    if edge.get("label"):
        ax.text((start[0] + end[0]) / 2, (start[1] + end[1]) / 2 + 0.02, edge["label"],
                ha="center", va="bottom", fontsize=style["font_sizes"].get("small", 8.0),
                color=style.get("text_color", "#1a1a1a"),
                bbox={"facecolor": "white", "edgecolor": "none", "pad": 1})


def build_figure(spec: dict, style: dict, out_dir: Path, input_dir: Path) -> dict:
    plt = _setup(style)
    name = spec.get("name") or "figure"
    width, height = float(spec.get("width", 6.0)), float(spec.get("height", 4.0))
    fig, ax = plt.subplots(figsize=(width, height))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    if spec.get("title"):
        ax.set_title(spec["title"], fontsize=style["font_sizes"].get("title", 12.0),
                     color=style.get("text_color", "#1a1a1a"))
    nodes = {node.get("id"): node for node in spec.get("nodes") or []}
    for index, (key, node) in enumerate(nodes.items()):
        _draw_box(ax, node, style, index)
    for edge in spec.get("edges") or []:
        _draw_arrow(ax, edge, nodes, style)
    if nodes:
        xs = [float(n.get("x", 0.1)) for n in nodes.values()]
        ys = [float(n.get("y", 0.1)) for n in nodes.values()]
        ws = [float(n.get("w", 0.18)) for n in nodes.values()]
        hs = [float(n.get("h", 0.12)) for n in nodes.values()]
        pad_x = max(0.04, 0.08 * (max(x + w for x, w in zip(xs, ws)) - min(xs)))
        pad_y = max(0.05, 0.12 * (max(y + h for y, h in zip(ys, hs)) - min(ys)))
        ax.set_xlim(min(xs) - pad_x, max(x + w for x, w in zip(xs, ws)) + pad_x)
        ax.set_ylim(min(ys) - pad_y, max(y + h for y, h in zip(ys, hs)) + pad_y)
    for note in spec.get("notes") or []:
        ax.text(float(note.get("x", 0.02)), float(note.get("y", 0.02)), note.get("text", ""),
                fontsize=style["font_sizes"].get("small", 8.0), ha="left", va="bottom",
                color=style.get("text_color", "#1a1a1a"))
    assets_used = []
    for node in nodes.values():
        if node.get("image"):
            image_path = input_dir / node["image"]
            if image_path.exists() and image_path.suffix.lower() in (".png", ".jpg", ".jpeg"):
                import matplotlib.image as mpimg  # type: ignore
                image = mpimg.imread(str(image_path))
                ax.imshow(image, extent=[float(node.get("x", 0.1)), float(node.get("x", 0.1)) +
                                         float(node.get("w", 0.18)),
                                         float(node.get("y", 0.1)), float(node.get("y", 0.1)) +
                                         float(node.get("h", 0.12))], zorder=2)
                assets_used.append(node["image"])
            else:
                assets_used.append(f"{node['image']} (not embedded: unsupported or missing)")
    out_dir.mkdir(parents=True, exist_ok=True)
    svg_path = out_dir / f"{name}.svg"
    png_path = out_dir / f"{name}.png"
    fig.savefig(svg_path, format="svg", bbox_inches="tight")
    fig.savefig(png_path, format="png", dpi=300, bbox_inches="tight")
    plt.close(fig)
    return {"name": name, "svg": svg_path.name, "png": png_path.name,
            "assets": assets_used, "nodes": len(nodes), "edges": len(spec.get("edges") or [])}
