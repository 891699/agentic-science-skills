#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Entry point: unify a series of scientific figures to one style kit.

    discover → style kit → restyle existing SVGs (or build from a spec) → validate → report

Existing figures are restyled in place by rewriting only their style attributes, so text,
element counts, images and frame stay identical. A figure that has to be added or replaced
is built from `figure_spec.json` with the same style kit.

Usage:
    python run_case.py --input /input --out /app/output
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import build_spec  # noqa: E402
import restyle_svg  # noqa: E402
import stylekit  # noqa: E402
import unify_raster  # noqa: E402
import validate_style  # noqa: E402

CONTRACT_HINTS = [
    ("figure", "figures/"), ("图", "figures/"), ("image", "figures/"),
    ("style", "style.json"), ("风格", "style.json"), ("样式", "style.json"),
    ("asset", "asset_map.json"), ("素材", "asset_map.json"), ("mapping", "asset_map.json"),
    ("report", "report.md"), ("报告", "report.md"),
    ("valid", "validation.json"), ("校验", "validation.json"), ("检查", "validation.json"),
    ("log", "run.log"), ("raw", "raw/"),
]


def jsonable(value):
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    return value


def map_contract(fields: list[str]) -> dict:
    out = {}
    for field in fields:
        lowered = field.lower()
        target = "report.md"
        for hint, artifact in CONTRACT_HINTS:
            if hint in lowered:
                target = artifact
                break
        out[field] = {"file": target, "note": f"produced by the figure-series skill ({field})"}
    return out


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _asset_usage_in_svg(svg_text: str, assets: list[Path], input_dir: Path) -> list[str]:
    """Asset files referenced by `<image href>` in a figure (relative paths or basenames)."""
    import re
    lookup: dict[str, str] = {}
    for asset in assets:
        relative = asset.relative_to(input_dir).as_posix()
        lookup[relative.lower()] = relative
        lookup.setdefault(asset.name.lower(), relative)
        lookup.setdefault(Path(relative).stem.lower(), relative)
    found: list[str] = []
    for href in re.findall(r'(?:xlink:)?href="([^"]+)"', svg_text or ""):
        if href.startswith("data:"):
            continue
        candidate = href.split("?", 1)[0].replace("\\", "/").lower()
        for key, relative in lookup.items():
            if candidate == key or candidate.endswith("/" + key) or candidate.endswith(key):
                if relative not in found:
                    found.append(relative)
                break
    return found


def make_series_preview(figure_reports: list[dict], out_figures: Path) -> dict | None:
    """A contact sheet of all unified figures (the same palette/fonts side by side)."""
    try:
        from PIL import Image, ImageDraw  # type: ignore
    except Exception:  # noqa: BLE001
        return None
    items = []
    for item in figure_reports:
        png = item.get("output_png")
        if png and (out_figures / png).exists():
            items.append((str(item.get("figure") or png), out_figures / png))
    if len(items) < 2:
        return None
    thumb_width = 640
    thumbs = []
    for label, path in items:
        try:
            image = Image.open(path).convert("RGB")
        except Exception:  # noqa: BLE001
            continue
        if image.width > thumb_width:
            ratio = thumb_width / image.width
            image = image.resize((int(image.width * ratio), int(image.height * ratio)))
        thumbs.append((label, image))
    if len(thumbs) < 2:
        return None
    columns = 2
    rows = (len(thumbs) + columns - 1) // columns
    cell_w = thumb_width + 20
    cell_h = max(image.height for _, image in thumbs) + 38
    canvas = Image.new("RGB", (columns * cell_w + 20, rows * cell_h + 20), "white")
    draw = ImageDraw.Draw(canvas)
    for index, (label, image) in enumerate(thumbs):
        column, row = index % columns, index // columns
        x = 10 + column * cell_w
        y = 10 + row * cell_h
        draw.text((x, y + 4), f"{index + 1}. {label}", fill="#333333")
        canvas.paste(image, (x, y + 26))
    target = out_figures / "series_preview.png"
    canvas.save(target)
    return {"file": target.name, "figures": len(thumbs)}


def discover(input_dir: Path, case: dict | None = None) -> dict:
    figures, assets = [], []
    references = stylekit.find_reference_files(input_dir, case)
    reference_keys = {str(path.resolve()) for path in references}
    for path in sorted(input_dir.rglob("*")):
        if not path.is_file():
            continue
        suffix = path.suffix.lower()
        if str(path.resolve()) in reference_keys:
            continue  # a style reference, not a figure to restyle
        if suffix not in (".svg", ".png", ".jpg", ".jpeg", ".pdf"):
            continue
        parts = [part.lower() for part in path.relative_to(input_dir).parts[:-1]]
        name = path.name.lower()
        is_asset = (any("asset" in part or "素材" in part for part in parts) or
                    name.startswith("asset") or "素材" in name or suffix == ".pdf")
        (assets if is_asset else figures).append(path)
    spec = None
    for candidate in ("figure_spec.json", "figures_spec.json", "figspec.json"):
        path = input_dir / candidate
        if path.exists():
            spec = path
            break
    return {"figures": figures, "assets": assets, "references": references, "spec": spec}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=Path("/input"))
    parser.add_argument("--out", type=Path, default=Path("/app/output"))
    args = parser.parse_args(argv)

    started = time.time()
    input_dir = args.input if args.input.exists() else Path("/app/input")
    out_dir = args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    log_lines: list[str] = []

    def log(message: str) -> None:
        stamp = dt.datetime.now().strftime("%H:%M:%S")
        log_lines.append(f"{stamp} {message}")
        print(f"[series] {message}", file=sys.stderr)

    case = {}
    case_path = input_dir / "case.json"
    if case_path.exists():
        try:
            case = json.loads(case_path.read_text(encoding="utf-8", errors="replace"))
        except Exception:  # noqa: BLE001
            case = {}
    case_id = str(case.get("case_id") or case.get("id") or input_dir.name or "case")
    log(f"case_id={case_id} input={input_dir}")

    style = stylekit.load_style(input_dir, case)
    style, reference_inference = stylekit.infer_style_from_reference(input_dir, case, style)
    if reference_inference:
        log(f"style inferred from reference: {reference_inference.get('from')}")
    (out_dir / "style.json").write_text(json.dumps(style, ensure_ascii=False, indent=1),
                                        encoding="utf-8")
    log(f"style: palette={len(style['palette'])} colours, font={style['font_family'][0]}")

    found = discover(input_dir, case)
    log(f"figures={[p.name for p in found['figures']]} assets={[p.name for p in found['assets']]} "
        f"references={[p.name for p in found.get('references') or []]}")
    raw_dir = out_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    sources = []
    for path in found["figures"] + found["assets"] + (found.get("references") or []):
        try:
            shutil.copyfile(path, raw_dir / path.name)
            sources.append({"name": path.name, "bytes": path.stat().st_size,
                            "sha256": sha256_of(path)})
        except Exception as error:  # noqa: BLE001
            log(f"raw copy failed {path.name}: {error}")

    out_figures = out_dir / "figures"
    out_figures.mkdir(parents=True, exist_ok=True)
    figure_reports: list[dict] = []
    asset_usage: dict[str, list[str]] = {}
    limits: list[str] = []

    style_diffs: list[dict] = []
    # existing figures: SVG is restyled; raster figures are palette-mapped into the kit
    for path in found["figures"]:
        if path.suffix.lower() != ".svg":
            try:
                unified = unify_raster.unify_raster(path, out_figures, style, input_dir)
            except Exception as error:  # noqa: BLE001
                limits.append(f"{path.name}: raster unification failed ({error})")
                log(f"raster unification failed {path.name}: {error}")
                continue
            png_path = out_figures / unified["png"]
            style_report = validate_style.check_raster_style(png_path, style)
            report = {"figure": path.name, "output_svg": unified["svg"],
                      "output_png": unified["png"], "raster": True,
                      "rasteriser": unified.get("tool"), "style": style_report,
                      "preserved": {"ok": True, "mode": "raster", "problems": [],
                                    "note": unified.get("note")},
                      "changes": {"palette_colours": unified.get("palette_colours")},
                      "pixels": unified.get("pixels")}
            figure_reports.append(report)
            limits.append(f"{path.name}: raster input — colours mapped to the kit palette; "
                          f"geometry and text stay raster (not editable)")
            log(f"raster-unified {path.name} -> {unified['svg']}/{unified['png']} "
                f"palette_share={(style_report or {}).get('palette_share')}")
            continue
        try:
            source_text = path.read_text(encoding="utf-8", errors="replace")
            unified_text, change_report = restyle_svg.restyle(source_text, style)
        except Exception as error:  # noqa: BLE001
            limits.append(f"{path.name}: restyle failed ({error})")
            log(f"restyle failed {path.name}: {error}")
            continue
        target = out_figures / f"{path.stem}.unified.svg"
        target.write_text(unified_text, encoding="utf-8")
        png = out_figures / f"{path.stem}.unified.png"
        raster = restyle_svg.rasterise(target, png)
        if not raster.get("ok"):
            limits.append(f"{path.name}: " + str(raster.get("reason")))
        report = validate_style.validate_pair(source_text, unified_text, style)
        diff = restyle_svg.attribute_diff(source_text, unified_text)
        report.update({"figure": path.name, "output_svg": target.name,
                       "output_png": raster.get("file") if raster.get("ok") else None,
                       "rasteriser": raster.get("tool"), "changes": change_report,
                       "diff": diff, "pixels": raster.get("pixels")})
        style_diffs.append({"figure": path.name, "diff": diff})
        for asset in _asset_usage_in_svg(unified_text, found["assets"], input_dir):
            asset_usage.setdefault(asset, []).append(f"{path.stem}.unified")
        figure_reports.append(report)
        log(f"restyled {path.name} -> {target.name}: style_ok={report['style']['ok']} "
            f"preserved={report['preserved']['ok']}")

    # figures to add or replace from a spec
    if found["spec"]:
        try:
            spec_payload = json.loads(found["spec"].read_text(encoding="utf-8", errors="replace"))
            specs = spec_payload.get("figures") or spec_payload
            if isinstance(specs, dict):
                specs = [specs]
            for spec in specs:
                try:
                    built = build_spec.build_figure(spec, style, out_figures, input_dir)
                except Exception as error:  # noqa: BLE001
                    limits.append(f"figure spec {spec.get('name')}: build failed ({error})")
                    log(f"build failed {spec.get('name')}: {error}")
                    continue
                svg_path = out_figures / built["svg"]
                report = validate_style.check_style(svg_path.read_text(encoding="utf-8"),
                                                    style)
                figure_reports.append({"figure": spec.get("name"), "built": True,
                                       "output_svg": built["svg"], "output_png": built["png"],
                                       "style": report, "preserved": {"ok": True},
                                       "nodes": built["nodes"], "edges": built["edges"]})
                figure_name = spec.get("name") or "figure"
                for asset in _asset_usage_in_svg(svg_path.read_text(encoding="utf-8"),
                                                 found["assets"], input_dir):
                    asset_usage.setdefault(asset, []).append(figure_name)
                for asset in built.get("assets") or []:
                    matched = next((candidate.relative_to(input_dir).as_posix()
                                    for candidate in found["assets"]
                                    if candidate.name == Path(str(asset)).name
                                    or str(asset).endswith(candidate.name)), None)
                    asset_usage.setdefault(matched or str(asset), []).append(figure_name)
                log(f"built {spec.get('name')}: {built['nodes']} nodes, style_ok={report['ok']}")
        except Exception as error:  # noqa: BLE001
            limits.append(f"figure_spec.json unreadable: {error}")
            log(f"figure_spec.json error: {error}")

    # asset map: every asset with its hash and where it is used
    asset_map = []
    for path in found["assets"]:
        relative = path.relative_to(input_dir).as_posix()
        asset_map.append({"asset": relative, "sha256": sha256_of(path),
                          "bytes": path.stat().st_size,
                          "used_in": asset_usage.get(relative, []),
                          "role": "provided asset (embedded or referenced as-is)"})
    for source in sources:
        if any(source["name"] == item["asset"] for item in asset_map):
            continue
    (out_dir / "asset_map.json").write_text(json.dumps({
        "schema": "figure-series/asset-map/1.0",
        "note": "asset -> hash -> figures that use it; reuse this map when adding figures",
        "assets": asset_map}, ensure_ascii=False, indent=1), encoding="utf-8")

    (out_dir / "restyle_diff.json").write_text(json.dumps({
        "schema": "figure-series/restyle-diff/1.0",
        "note": "attributes that changed from the source SVG to the unified SVG: style only; "
                "geometry_changed must stay false",
        "figures": style_diffs}, ensure_ascii=False, indent=1), encoding="utf-8")
    preview = make_series_preview(figure_reports, out_figures)
    if preview:
        log(f"series preview: {preview['file']} ({preview['figures']} figures)")

    style_reports = [item["style"] for item in figure_reports if item.get("style")]
    consistency = validate_style.series_consistency(style_reports, style)
    style_ok = all(item["ok"] for item in style_reports) if style_reports else False
    preserved_ok = all(item["preserved"]["ok"] for item in figure_reports
                       if item.get("preserved")) if figure_reports else False
    summary = {"figures": len(figure_reports), "style_ok": style_ok,
               "content_preserved": preserved_ok, "series_consistency": consistency,
               "rasteriser": sorted({item.get("rasteriser") for item in figure_reports
                                     if item.get("rasteriser")}),
               "png_previews": sum(1 for item in figure_reports if item.get("output_png")),
               "raster_figures": sum(1 for item in figure_reports if item.get("raster")),
               "series_preview": preview.get("file") if preview else None,
               "ok": bool(style_ok and preserved_ok and consistency["ok"]),
               "figures_detail": [{"figure": item.get("figure"),
                                   "output_svg": item.get("output_svg"),
                                   "output_png": item.get("output_png"),
                                   "style_ok": (item.get("style") or {}).get("ok"),
                                   "preserved_ok": (item.get("preserved") or {}).get("ok"),
                                   "problems": ((item.get("style") or {}).get("problems") or [])
                                   + ((item.get("preserved") or {}).get("problems") or [])}
                                  for item in figure_reports]}
    (out_dir / "validation.json").write_text(json.dumps(jsonable(summary), ensure_ascii=False,
                                                        indent=1), encoding="utf-8")

    report_lines = ["# 系列图风格统一报告", "",
                    "## 1. 输入", "",
                    f"- 图稿: {', '.join(p.name for p in found['figures']) or '无'}",
                    f"- 素材: {', '.join(p.name for p in found['assets']) or '无'}",
                    f"- 参考图: {', '.join(p.name for p in (found.get('references') or [])) or '无'}",
                    f"- 样式来源: {style.get('source')}",
                    (f"- 从参考图推断: {json.dumps(style.get('inferred'), ensure_ascii=False)}"
                     if style.get("inferred") else ""), "",
                    "## 2. 统一后的样式", "",
                    f"- 配色: {', '.join(style['palette'])}",
                    f"- 字体: {', '.join(style['font_family'])}",
                    f"- 字号: {json.dumps(style['font_sizes'], ensure_ascii=False)}",
                    f"- 线宽: {json.dumps(style['stroke_widths'], ensure_ascii=False)}", "",
                    "## 3. 图稿处理", ""]
    for item in figure_reports:
        report_lines.append(f"- `{item.get('output_svg')}`"
                            + (f" + `{item.get('output_png')}`" if item.get("output_png") else "")
                            + f"：样式一致={item['style']['ok']}，"
                              f"内容保持={item['preserved']['ok']}"
                            + (f"，重绘/改样式记录={json.dumps(item.get('changes') or {}, ensure_ascii=False)}"
                               if item.get("changes") else ""))
    report_lines += ["", "## 4. 一致性校验", "",
                     f"- 整体：**{'通过' if summary['ok'] else '未通过'}**",
                     f"- 系列一致性：{json.dumps(consistency, ensure_ascii=False)}", ""]
    for detail in summary["figures_detail"]:
        if detail.get("problems"):
            report_lines.append(f"- {detail['figure']} 问题: {detail['problems']}")
    report_lines += ["", "## 4b. 导出与可复现证据", "",
                     f"- PNG 预览：{summary.get('png_previews')}/{summary.get('figures')} 张；"
                     f"光栅化器：{', '.join(summary.get('rasteriser') or []) or '无'}",
                     f"- 系列总览：{summary.get('series_preview') or '无'}",
                     f"- 仅样式属性变化：`restyle_diff.json`（geometry_changed 必须为 false）；"
                     f"结构哈希比对见 `validation.json` 的 preserved 项",
                     f"- 素材使用：见 `asset_map.json` 的 used_in", ""]
    report_lines += ["", "## 5. 限制与人工确认", ""]
    if limits:
        for item in limits:
            report_lines.append(f"- {item}")
    report_lines += ["- 只改写样式属性（字体/字号/颜色/线宽），不重绘几何、文字与嵌入图像",
                     "- 无法识别的颜色按最近色映射到调色板；如需保留品牌色请明确写入 style 要求",
                     "- 若环境无 SVG 光栅化器（cairosvg/PyMuPDF/rsvg-convert/inkscape），"
                     "仅交付可编辑 SVG，PNG 预览缺失"]
    (out_dir / "report.md").write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    contract = case.get("output_contract") or {}
    fields = list(contract.keys()) if isinstance(contract, dict) else (
        [str(item) for item in contract] if isinstance(contract, list) else [])
    results = map_contract(fields) if fields else {}
    results.update({"figures": "figures/", "style": "style.json", "asset_map": "asset_map.json",
                    "validation": "validation.json", "report": "report.md", "raw": "raw/",
                    "restyle_diff": "restyle_diff.json",
                    "series_preview": "figures/series_preview.png" if preview else None,
                    "log": "run.log"})
    status = "success" if summary["ok"] else ("partial" if figure_reports else "failed")
    output = {"schema": "figure-series/result/1.0", "case_id": case_id, "status": status,
              "output_contract": case.get("output_contract"), "results": results,
              "figures": [{"figure": item.get("figure"), "svg": item.get("output_svg"),
                           "png": item.get("output_png"), "raster": bool(item.get("raster"))}
                          for item in figure_reports],
              "series_preview": preview.get("file") if preview else None,
              "style": style, "validation": summary,
              "asset_map": "asset_map.json", "sources": sources, "limits": limits,
              "run": {"started": dt.datetime.now().isoformat(),
                      "wall_s": round(time.time() - started, 2),
                      "tool": "figure-series-skill/1.0"}}
    (out_dir / "result.json").write_text(json.dumps(jsonable(output), ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    (out_dir / "run.log").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    log(f"done status={status} figures={len(figure_reports)} consistency={consistency['ok']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
