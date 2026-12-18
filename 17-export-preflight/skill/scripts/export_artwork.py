#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Export a matplotlib figure to a specified file format and run a real preflight.

Usage:
    python export_artwork.py <requirements.json> <plot_script.py> <output_dir>

The plot script must define ``make_figure()`` returning a matplotlib Figure. The
requirements JSON names the output file, format (TIFF/PDF/EPS), physical size, dpi, colour
mode, compression, font, transparency, line width and file-size limit. Every check in
``preflight.json`` is measured from the file that was actually written (or from the figure
that was exported); nothing is reported as verified unless it was measured.
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import math
import platform
import re
import sys
import zlib
import traceback
from pathlib import Path

import matplotlib  # type: ignore
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # type: ignore
from matplotlib import font_manager  # type: ignore
from matplotlib.colors import to_rgba  # type: ignore
from matplotlib.lines import Line2D  # type: ignore
from matplotlib.patches import Patch  # type: ignore
from matplotlib.text import Text  # type: ignore

TIFF_COMPRESSION = {
    "lzw": "tiff_lzw", "tiff_lzw": "tiff_lzw",
    "deflate": "tiff_adobe_deflate", "zip": "tiff_adobe_deflate",
    "adobe_deflate": "tiff_adobe_deflate", "tiff_adobe_deflate": "tiff_adobe_deflate",
    "none": None, "raw": None, "": None,
    "packbits": "packbits", "tiff_packbits": "packbits",
    "jpeg": "jpeg", "jpg": "jpeg",
}


# --------------------------------------------------------------------------- requirements
def _first(payload: dict, *keys):
    for key in keys:
        if key in payload and payload[key] not in (None, "", []):
            return payload[key]
    return None


def normalise_format(value) -> str:
    text = str(value or "").lower().strip().lstrip(".")
    if "tif" in text:
        return "tiff"
    if "pdf" in text:
        return "pdf"
    if "eps" in text or text == "ps":
        return "eps"
    return text


def to_inches(value: float, unit: str) -> float:
    unit = (unit or "in").lower()
    if unit.startswith("mm"):
        return value / 25.4
    if unit.startswith("cm"):
        return value / 2.54
    if unit.startswith("pt"):
        return value / 72.0
    if unit.startswith("px"):
        return value / 96.0
    return value


def parse_size(req: dict) -> tuple[float | None, float | None, str]:
    unit = str(_first(req, "size_unit", "unit", "length_unit", "sizeUnit") or "in")
    size = _first(req, "size", "figure_size", "physical_size", "dimensions", "canvas")
    width = _first(req, "width", "width_in", "width_inches", "width_mm", "width_cm")
    height = _first(req, "height", "height_in", "height_inches", "height_mm", "height_cm")
    if isinstance(req.get("width_mm"), (int, float)):
        width, unit = to_inches(req["width_mm"], "mm"), "in"
    if isinstance(req.get("height_mm"), (int, float)):
        height, unit = to_inches(req["height_mm"], "mm"), "in"
    if isinstance(req.get("width_cm"), (int, float)):
        width, unit = to_inches(req["width_cm"], "cm"), "in"
    if isinstance(req.get("height_cm"), (int, float)):
        height, unit = to_inches(req["height_cm"], "cm"), "in"
    if isinstance(size, dict):
        unit = str(size.get("unit") or unit)
        width = size.get("width") or size.get("w") if width is None else width
        height = size.get("height") or size.get("h") if height is None else height
    elif isinstance(size, (list, tuple)) and len(size) == 2:
        width, height = size if width is None or height is None else (width, height)
    if isinstance(width, str):
        numbers = re.findall(r"[0-9.]+", width)
        width = float(numbers[0]) if numbers else None
    if isinstance(height, str):
        numbers = re.findall(r"[0-9.]+", height)
        height = float(numbers[0]) if numbers else None
    if width is None or height is None:
        return None, None, unit
    return to_inches(float(width), unit), to_inches(float(height), unit), "in"


def parse_dpi(req: dict) -> int | None:
    value = _first(req, "dpi", "resolution", "ppi", "output_dpi", "raster_dpi", "dpi_value")
    if isinstance(value, dict):
        value = value.get("value") or value.get("dpi") or value.get("ppi")
    if isinstance(value, str):
        numbers = re.findall(r"[0-9.]+", value)
        value = numbers[0] if numbers else None
    if value is None:
        return None
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return None


def parse_colour(req: dict) -> str | None:
    value = _first(req, "color_mode", "colour_mode", "color", "colour", "colorspace",
                   "color_space", "mode", "channel_mode")
    if isinstance(value, dict):
        value = value.get("value") or value.get("mode")
    if not value:
        return None
    text = str(value).lower()
    if "cmyk" in text:
        return "cmyk"
    if "gray" in text or "grey" in text or text in ("l", "k"):
        return "grayscale"
    if "rgba" in text:
        return "rgba"
    if "rgb" in text:
        return "rgb"
    return text


def parse_compression(req: dict) -> str | None:
    value = _first(req, "compression", "tiff_compression", "compress", "compression_method")
    if isinstance(value, dict):
        value = value.get("value") or value.get("method")
    if value is None:
        return None
    return str(value).strip().lower()


def parse_fonts(req: dict) -> list[str]:
    value = _first(req, "font", "fonts", "font_family", "font_families", "typeface")
    if isinstance(value, dict):
        value = value.get("family") or value.get("name") or value.get("families")
    if isinstance(value, str):
        return [value.strip()]
    if isinstance(value, (list, tuple)):
        return [str(item).strip() for item in value if str(item).strip()]
    return []


def parse_bool(value) -> bool | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, dict):
        value = value.get("value", value.get("enabled", value.get("alpha")))
    text = str(value).lower()
    if text in ("true", "yes", "1", "on", "required"):
        return True
    if text in ("false", "no", "0", "off", "none", "not required"):
        return False
    return None


def parse_line_width(req: dict) -> dict:
    value = _first(req, "line_width", "linewidth", "stroke_width", "line_widths",
                   "line_width_pt", "min_line_width", "line_width_min")
    if value is None:
        return {}
    if isinstance(value, dict):
        return {"min": value.get("min") or value.get("min_pt") or value.get("minimum"),
                "max": value.get("max") or value.get("max_pt") or value.get("maximum"),
                "value": value.get("value") or value.get("pt") or value.get("target")}
    if isinstance(value, (int, float)):
        return {"min": float(value), "max": None, "value": float(value)}
    text = str(value)
    numbers = [float(item) for item in re.findall(r"[0-9.]+", text)]
    if not numbers:
        return {}
    if "min" in text.lower() or "≥" in text or ">=" in text:
        return {"min": numbers[0], "max": None, "value": None}
    if "max" in text.lower() or "≤" in text or "<=" in text:
        return {"min": None, "max": numbers[0], "value": None}
    return {"min": numbers[0] if len(numbers) > 1 else None,
            "max": numbers[-1] if len(numbers) > 1 else None,
            "value": numbers[0] if len(numbers) == 1 else None}


def parse_limit_bytes(req: dict) -> int | None:
    for key in ("max_file_size_kb", "max_size_kb", "file_size_limit_kb", "max_kb"):
        if isinstance(req.get(key), (int, float)):
            return int(req[key] * 1024)
    for key in ("max_file_size_mb", "max_size_mb", "file_size_limit_mb", "max_mb"):
        if isinstance(req.get(key), (int, float)):
            return int(req[key] * 1024 * 1024)
    value = _first(req, "max_file_size", "max_size", "file_size_limit", "file_size",
                   "max_bytes")
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return int(value)
    text = str(value).lower()
    numbers = re.findall(r"[0-9.]+", text)
    if not numbers:
        return None
    amount = float(numbers[0])
    if "mb" in text or "m" == text.strip()[-1:]:
        return int(amount * 1024 * 1024)
    if "kb" in text or "k" == text.strip()[-1:]:
        return int(amount * 1024)
    return int(amount)


WRAPPERS = ("requirements", "requirement", "spec", "specification", "config", "export",
            "artwork", "params", "settings")


def parse_requirements(req: dict) -> dict:
    raw_original = req
    if isinstance(req, dict):
        for wrapper in WRAPPERS:
            inner = req.get(wrapper)
            if isinstance(inner, dict):
                req = {**req, **inner}
                break
    file_name = _first(req, "file_name", "filename", "output_file", "output_name", "name")
    fmt = normalise_format(_first(req, "format", "file_format", "output_format", "type"))
    if not fmt and file_name:
        fmt = normalise_format(Path(str(file_name)).suffix)
    width, height, unit = parse_size(req)
    fonts = parse_fonts(req)
    embed = _first(req, "embed_fonts", "font_embed", "embed_font", "fonts_embedded")
    vector = _first(req, "vector", "vector_only", "keep_vector", "vector_content")
    transparency = _first(req, "transparency", "transparent", "alpha", "alpha_channel")
    background = _first(req, "background", "bg", "background_color")
    bit_depth = _first(req, "bit_depth", "bits_per_channel", "depth")
    return {
        "file_name": str(file_name) if file_name else None,
        "format": fmt, "width_in": width, "height_in": height,
        "dpi": parse_dpi(req), "colour": parse_colour(req),
        "compression": parse_compression(req), "fonts": fonts,
        "embed_fonts": parse_bool(embed), "transparency": parse_bool(transparency),
        "line_width": parse_line_width(req), "max_bytes": parse_limit_bytes(req),
        "vector": parse_bool(vector), "background": background,
        "bit_depth": int(bit_depth) if isinstance(bit_depth, (int, float)) else None,
        "raw": raw_original,
    }


# --------------------------------------------------------------------------- figure setup
def find_font(name: str) -> str | None:
    try:
        path = font_manager.findfont(font_manager.FontProperties(family=name),
                                     fallback_to_default=False)
        return path if Path(path).exists() else None
    except Exception:  # noqa: BLE001
        for font in font_manager.fontManager.ttflist:
            if font.name.lower() == name.lower():
                return font.fname
    return None


def apply_font(fig, fonts: list[str]) -> dict:
    info = {"requested": fonts, "applied": None, "missing": [], "glyph_missing": []}
    if not fonts:
        return info
    available = []
    for name in fonts:
        path = find_font(name)
        if path:
            available.append((name, path))
        else:
            info["missing"].append(name)
    if not available:
        return info
    name, path = available[0]
    info["applied"] = name
    info["path"] = path
    matplotlib.rcParams["font.family"] = "sans-serif"
    matplotlib.rcParams["font.sans-serif"] = [name] + [item[0] for item in available[1:]] + \
        ["DejaVu Sans"]
    for text in fig.findobj(Text):
        try:
            text.set_fontname(name)
        except Exception:  # noqa: BLE001
            pass
    # check glyph coverage of every character used
    try:
        from matplotlib.ft2font import FT2Font  # type: ignore
        font = FT2Font(path)
        chars = set()
        for text in fig.findobj(Text):
            chars.update(text.get_text() or "")
        missing = sorted({char for char in chars if char.strip() and
                          font.get_char_index(ord(char)) == 0})
        info["glyph_missing"] = missing
    except Exception:  # noqa: BLE001
        pass
    return info


def apply_line_width(fig, spec: dict) -> dict:
    info = {"spec": spec, "min": None, "max": None, "adjusted": 0}
    if not spec:
        return info
    target = spec.get("value")
    low, high = spec.get("min"), spec.get("max")
    widths = []
    for artist in list(fig.findobj(Line2D)) + list(fig.findobj(Patch)):
        try:
            width = artist.get_linewidth()
        except Exception:  # noqa: BLE001
            continue
        if isinstance(width, (list, tuple)):
            width = width[0] if width else 0.0
        width = float(width)
        new = width
        if target is not None:
            new = float(target)
        else:
            if low is not None and new < float(low):
                new = float(low)
            if high is not None and new > float(high):
                new = float(high)
        if abs(new - width) > 1e-9:
            try:
                artist.set_linewidth(new)
                info["adjusted"] += 1
            except Exception:  # noqa: BLE001
                pass
        widths.append(new)
    if widths:
        info["min"] = round(min(widths), 3)
        info["max"] = round(max(widths), 3)
    return info


def to_gray(rgba) -> tuple:
    r, g, b, a = rgba
    value = 0.299 * r + 0.587 * g + 0.114 * b
    return (value, value, value, a)


def apply_colour_mode(fig, mode: str | None) -> dict:
    info = {"mode": mode, "converted": 0, "unsupported": []}
    if mode not in ("grayscale", "grey"):
        return info
    for artist in fig.findobj():
        try:
            if isinstance(artist, Text):
                artist.set_color(to_gray(to_rgba(artist.get_color())))
                info["converted"] += 1
            elif isinstance(artist, Line2D):
                artist.set_color(to_gray(to_rgba(artist.get_color())))
                artist.set_markerfacecolor(to_gray(to_rgba(artist.get_markerfacecolor())))
                artist.set_markeredgecolor(to_gray(to_rgba(artist.get_markeredgecolor())))
                info["converted"] += 1
            elif isinstance(artist, Patch):
                artist.set_facecolor(to_gray(to_rgba(artist.get_facecolor())))
                artist.set_edgecolor(to_gray(to_rgba(artist.get_edgecolor())))
                info["converted"] += 1
        except Exception:  # noqa: BLE001
            continue
    return info


def page_overflow(fig) -> dict:
    """Does any artist stick out of the figure canvas (would be clipped on export)?"""
    try:
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
        tight = fig.get_tightbbox(renderer)
        page_w, page_h = fig.get_size_inches()
        overshoot = {
            "left": round(max(0.0, -tight.x0), 3),
            "bottom": round(max(0.0, -tight.y0), 3),
            "right": round(max(0.0, tight.x1 - page_w), 3),
            "top": round(max(0.0, tight.y1 - page_h), 3),
        }
        return {"overshoot_in": overshoot, "clipped": any(value > 0.01 for value in
                                                          overshoot.values()),
                "tight_size_in": [round(tight.width, 3), round(tight.height, 3)]}
    except Exception as error:  # noqa: BLE001
        return {"overshoot_in": None, "clipped": None, "error": str(error)[:200]}


# --------------------------------------------------------------------------- export
def export_tiff(fig, path: Path, req: dict, dpi: int, transparent: bool) -> dict:
    from PIL import Image  # type: ignore
    compression = TIFF_COMPRESSION.get(req.get("compression") or "", None)
    temp = path.with_suffix(".tmp.tiff")
    fig.savefig(temp, format="tiff", dpi=dpi,
                facecolor="none" if transparent else (req.get("background") or "white"),
                edgecolor="none", pil_kwargs={"compression": compression} if compression else {})
    image = Image.open(temp)
    mode = req.get("colour")
    if transparent:
        target = "LA" if mode == "grayscale" else "RGBA"
    elif mode == "cmyk":
        target = "CMYK"
    elif mode == "grayscale":
        target = "L"
    else:
        target = "RGB"
    if image.mode != target:
        image = image.convert(target)
    save_kwargs = {"dpi": (dpi, dpi)}
    if compression:
        save_kwargs["compression"] = compression
    image.save(path, format="TIFF", **save_kwargs)
    temp.unlink(missing_ok=True)
    return {"mode": image.mode, "compression": compression, "dpi": dpi}


def export_pdf(fig, path: Path, req: dict, dpi: int, transparent: bool) -> dict:
    embed = req.get("embed_fonts") is not False
    matplotlib.rcParams["pdf.fonttype"] = 42 if embed else 3
    fig.savefig(path, format="pdf", dpi=dpi,
                facecolor="none" if transparent else (req.get("background") or "white"),
                edgecolor="none", metadata={"Creator": "export_artwork.py",
                                            "Producer": "matplotlib"})
    return {"fonttype": matplotlib.rcParams["pdf.fonttype"]}


def export_eps(fig, path: Path, req: dict, dpi: int, transparent: bool) -> dict:
    embed = req.get("embed_fonts") is not False
    matplotlib.rcParams["ps.fonttype"] = 42 if embed else 3
    fig.savefig(path, format="eps", dpi=dpi,
                facecolor=(req.get("background") or "white"), edgecolor="none")
    return {"fonttype": matplotlib.rcParams["ps.fonttype"],
            "transparency_flattened": bool(transparent)}


# --------------------------------------------------------------------------- measurement
def measure_tiff(path: Path, req: dict) -> dict:
    from PIL import Image  # type: ignore
    image = Image.open(path)
    dpi = image.info.get("dpi") or (0, 0)
    width_in = image.size[0] / float(dpi[0]) if dpi and dpi[0] else None
    height_in = image.size[1] / float(dpi[1]) if dpi and dpi[1] else None
    return {"measure": "tiff", "readable": True, "pixels": list(image.size), "dpi": list(dpi),
            "width_in": round(width_in, 3) if width_in else None,
            "height_in": round(height_in, 3) if height_in else None,
            "mode": image.mode, "compression": image.info.get("compression"),
            "frames": getattr(image, "n_frames", 1),
            "alpha": image.mode in ("RGBA", "LA", "PA"),
            "bits": 8 if image.mode in ("RGB", "RGBA", "CMYK", "L", "LA", "P") else None}


def pdf_streams(data: bytes) -> list[bytes]:
    out = []
    for match in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S):
        try:
            out.append(zlib.decompress(match.group(1)))
        except Exception:  # noqa: BLE001
            continue
    return out


def measure_pdf(path: Path, req: dict) -> dict:
    data = path.read_bytes()
    header = data[:8].decode("latin-1")
    media = re.search(rb"/MediaBox\s*\[\s*([-0-9.]+)\s+([-0-9.]+)\s+([-0-9.]+)\s+([-0-9.]+)", data)
    width_pt = height_pt = None
    if media:
        x0, y0, x1, y1 = (float(item) for item in media.groups())
        width_pt, height_pt = x1 - x0, y1 - y0
    fonts = sorted({item.decode("latin-1") for item in
                    re.findall(rb"/BaseFont\s*/([A-Za-z0-9+\-_,]+)", data)})
    embedded = b"/FontFile2" in data or b"/FontFile3" in data or b"/FontFile " in data or \
        b"/FontFile\n" in data
    colours = []
    for token in (b"/DeviceRGB", b"/DeviceCMYK", b"/DeviceGray", b"/ICCBased"):
        if token in data:
            colours.append(token[1:].decode("latin-1"))
    images = len(re.findall(rb"/Subtype\s*/Image", data))
    transparency = b"/SMask" in data or bool(re.search(rb"/ca\s+[0-9.]+", data)) or \
        bool(re.search(rb"/CA\s+[0-9.]+", data)) or b"/ExtGState" in data
    compression = []
    for token in (b"/FlateDecode", b"/DCTDecode", b"/LZWDecode", b"/JPXDecode"):
        if token in data:
            compression.append(token[1:].decode("latin-1"))
    pages = len(re.findall(rb"/Type\s*/Page[^s]", data))
    streams = pdf_streams(data)
    joined = b"\n".join(streams)
    text_ops = len(re.findall(rb"\bBT\b", joined))
    opaque_background = False
    if width_pt and height_pt:
        def num(value: float) -> bytes:
            text = f"{value:g}"
            return text.encode("ascii")
        pattern = (rb"0 0 m\s+" + num(width_pt) + rb" 0 l\s+" + num(width_pt) + rb" " +
                   num(height_pt) + rb" l\s+0 " + num(height_pt) + rb" l")
        match = re.search(pattern + rb"\s*(?:0 0 l\s*)?h\s*([a-zA-Z*]+)", joined)
        if match and match.group(1)[:1].lower() in (b"f", b"b"):
            opaque_background = True
    page_transparent = (not opaque_background) or b"/SMask" in data
    return {"measure": "pdf", "readable": header.startswith("%PDF") and pages >= 1,
            "header": header, "pages": pages, "width_pt": width_pt, "height_pt": height_pt,
            "width_in": round(width_pt / 72.0, 3) if width_pt else None,
            "height_in": round(height_pt / 72.0, 3) if height_pt else None,
            "fonts": fonts, "embedded_fonts": embedded, "colour_tokens": colours,
            "images": images, "transparency": page_transparent,
            "opaque_background": opaque_background,
            "compression": compression, "text_ops": text_ops}


def measure_eps(path: Path, req: dict) -> dict:
    text = path.read_bytes().decode("latin-1", errors="replace")
    bbox = re.search(r"%%BoundingBox:\s*([-0-9.]+)\s+([-0-9.]+)\s+([-0-9.]+)\s+([-0-9.]+)", text)
    width_pt = height_pt = None
    if bbox:
        x0, y0, x1, y1 = (float(item) for item in bbox.groups())
        width_pt, height_pt = x1 - x0, y1 - y0
    fonts = sorted(set(re.findall(r"/([A-Za-z0-9+\-_,]+)\s+(?:findfont|scalefont|def)", text)))
    embedded = "FontType 42" in text or "FontType 3" in text or "%%BeginResource: font" in text
    alpha = "setalpha" in text or "/Transparent" in text
    compression = "none" if "\n%!" in text[:200] or text.startswith("%!") else "unknown"
    return {"measure": "eps", "readable": text.startswith("%!PS-Adobe"),
            "header": text.splitlines()[0] if text else "",
            "width_pt": width_pt, "height_pt": height_pt,
            "width_in": round(width_pt / 72.0, 3) if width_pt else None,
            "height_in": round(height_pt / 72.0, 3) if height_pt else None,
            "fonts": fonts[:20], "embedded_fonts": embedded, "transparency": alpha,
            "compression": compression, "creator": re.search(r"%%Creator:\s*(.*)", text),
            "text_show": len(re.findall(r"\b(?:show|showp)\b", text))}


# --------------------------------------------------------------------------- preflight
def tolerance(value: float, required: float) -> float:
    return max(0.03, 0.01 * abs(required or 1))


def run_preflight(path: Path, req: dict, fmt: str, fig_info: dict, dpi_used: int) -> dict:
    checks: list[dict] = []

    def add(item: str, required, measured, passed, detail: str = "") -> None:
        checks.append({"item": item, "required": required, "measured": measured,
                       "pass": bool(passed) if passed is not None else None,
                       "detail": detail})

    size = path.stat().st_size if path.exists() else 0
    add("file_name", req.get("file_name"), path.name,
        (req.get("file_name") is None) or (path.name == req.get("file_name")))
    add("file_exists", True, path.exists(), path.exists(), f"{size} bytes")

    measured: dict = {"tiff": measure_tiff, "pdf": measure_pdf, "eps": measure_eps}.get(
        fmt, lambda *_: {})(path, req)
    detected = {"tiff": "TIFF", "pdf": "PDF", "eps": "EPS"}.get(fmt, fmt.upper())
    if fmt == "tiff":
        detected = "TIFF" if measured.get("readable") else "unknown"
    elif fmt == "pdf":
        detected = "PDF" if str(measured.get("header", "")).startswith("%PDF") else "unknown"
    elif fmt == "eps":
        detected = "EPS" if str(measured.get("header", "")).startswith("%!PS") else "unknown"
    add("format", detected if req.get("format") else None, detected,
        req.get("format") is None or detected == {"tiff": "TIFF", "pdf": "PDF",
                                                  "eps": "EPS"}.get(req["format"]))
    add("file_readable", True, bool(measured.get("readable")), bool(measured.get("readable")),
        f"pages={measured.get('pages')}" if fmt == "pdf" else "")

    width_req, height_req = req.get("width_in"), req.get("height_in")
    if width_req and height_req:
        w = measured.get("width_in")
        h = measured.get("height_in")
        ok = (w is not None and h is not None and
              abs(w - width_req) <= tolerance(w, width_req) and
              abs(h - height_req) <= tolerance(h, height_req))
        add("physical_size_in", f"{width_req:.3f} x {height_req:.3f}",
            f"{w} x {h}" if w else None, ok)

    if req.get("dpi"):
        if fmt == "tiff":
            measured_dpi = measured.get("dpi") or [0, 0]
            ok = abs(float(measured_dpi[0]) - req["dpi"]) <= 0.5
            add("resolution_dpi", req["dpi"], measured_dpi, ok)
        elif fmt == "pdf":
            images = measured.get("images", 0)
            add("resolution_dpi", req["dpi"],
                f"vector (dpi not applicable); embedded images={images}",
                images == 0,
                "a vector PDF has no fixed dpi; the check passes when no raster image is "
                "embedded, otherwise the embedded pixels would need their own dpi review")
        else:
            add("resolution_dpi", req["dpi"], "vector (dpi not applicable)", None,
                "EPS is vector; dpi applies only to raster parts")

    if req.get("colour"):
        required_colour = req["colour"]
        mode = measured.get("mode")
        if fmt == "tiff":
            mapping = {"rgb": ("RGB",), "rgba": ("RGBA",), "cmyk": ("CMYK",),
                       "grayscale": ("L", "LA")}
            got = mapping.get(required_colour, (required_colour.upper(),))
            allowed = set(got)
            if req.get("transparency") and required_colour in ("rgb", "rgba"):
                allowed.add("RGBA")
            add("color_mode", required_colour, mode, mode in allowed)
        elif fmt == "pdf":
            tokens = measured.get("colour_tokens") or []
            wanted = {"rgb": "DeviceRGB", "rgba": "DeviceRGB", "cmyk": "DeviceCMYK",
                      "grayscale": "DeviceGray"}.get(required_colour)
            add("color_mode", required_colour, tokens,
                wanted in tokens if wanted else bool(tokens),
                "colour space tokens found in the PDF")
        else:
            text = path.read_bytes().decode("latin-1", errors="replace")
            token = {"rgb": "setrgbcolor", "cmyk": "setcmykcolor",
                     "grayscale": "setgray"}.get(required_colour)
            add("color_mode", required_colour, token if token in text else "unknown",
                bool(token and token in text))

    if req.get("compression") is not None:
        want = req["compression"]
        if fmt == "tiff":
            got = measured.get("compression")
            ok = (got or "").lower() == (TIFF_COMPRESSION.get(want, want) or "").lower() or \
                (want in ("none", "raw", "") and got in (None, "raw", "none"))
            add("compression", want, got, ok)
        elif fmt == "pdf":
            got = measured.get("compression") or []
            ok = (want in ("none", "raw", "") and not got) or \
                any(want.split("_")[-1].lower() in item.lower() for item in got) or \
                (want.lower() in ("zip", "deflate") and "FlateDecode" in got)
            add("compression", want, got, ok, "PDF stream filters present")
        else:
            add("compression", want, measured.get("compression"), None,
                "EPS is PostScript text; compression not applicable")

    if req.get("bit_depth"):
        add("bit_depth", req["bit_depth"], measured.get("bits"), measured.get("bits") ==
            req["bit_depth"])

    if req.get("transparency") is not None:
        want = bool(req["transparency"])
        if fmt == "tiff":
            got = bool(measured.get("alpha"))
            add("transparency", want, got, got == want)
        elif fmt == "pdf":
            got = bool(measured.get("transparency"))
            add("transparency", want, got, got == want,
                "transparency tokens in the PDF (/SMask, /ca, /CA, /ExtGState)")
        else:
            got = bool(measured.get("transparency"))
            add("transparency", want, got, got == want if not want else False,
                "EPS has no alpha channel; transparency must be flattened")

    if req.get("fonts"):
        font_info = fig_info.get("font") or {}
        applied = font_info.get("applied")
        missing = font_info.get("missing") or []
        add("font_installed", req["fonts"],
            applied if applied else ("missing: " + ", ".join(missing)),
            bool(applied) and not missing,
            "the requested font must be found on this machine before it can be used")
        if fmt == "pdf":
            got = measured.get("fonts") or []
            ok = any(font.split("+")[-1].startswith(req["fonts"][0].split()[0])
                     or req["fonts"][0].split()[0].lower() in font.lower()
                     for font in got)
            add("font_family", req["fonts"], got, ok)
        elif fmt == "eps":
            got = measured.get("fonts") or []
            ok = any(req["fonts"][0].split()[0].lower() in font.lower() for font in got)
            add("font_family", req["fonts"], got, ok)
        else:
            add("font_family", req["fonts"], "raster (glyphs baked into pixels)", None,
                "font family cannot be read from a raster TIFF; the exporter applied it "
                "before rendering")
        got_embed = bool(measured.get("embedded_fonts"))
        add("font_embedded", req.get("embed_fonts") if req.get("embed_fonts") is not None
            else True, got_embed, got_embed if fmt in ("pdf", "eps") else None,
            "font programs found in the file" if fmt in ("pdf", "eps") else
            "not applicable to raster output")

    if req.get("vector") is not None:
        want = bool(req["vector"])
        if fmt in ("pdf", "eps"):
            images = measured.get("images", 0) if fmt == "pdf" else 0
            has_vector = bool(measured.get("text_ops", 0) or measured.get("text_show", 0) or
                              measured.get("fonts"))
            add("vector_content", want, f"vector ops present={has_vector}, raster images={images}",
                has_vector and (not want or images == 0))
        else:
            add("vector_content", want, "raster", not want,
                "TIFF is raster by definition")

    line_spec = req.get("line_width") or {}
    widths = fig_info.get("line_width") or {}
    if line_spec:
        low, high = line_spec.get("min"), line_spec.get("max")
        target = line_spec.get("value")
        measured_min, measured_max = widths.get("min"), widths.get("max")
        ok = True
        if target is not None:
            ok = measured_min is not None and abs(measured_min - float(target)) < 0.01 and \
                abs((measured_max or 0) - float(target)) < 0.01
        if low is not None and measured_min is not None and measured_min < float(low) - 1e-6:
            ok = False
        if high is not None and measured_max is not None and measured_max > float(high) + 1e-6:
            ok = False
        add("line_width_pt", line_spec, {"min": measured_min, "max": measured_max}, ok,
            f"{widths.get('adjusted', 0)} artists adjusted")

    if fig_info.get("page_overflow") is not None:
        overflow = fig_info["page_overflow"]
        missing = fig_info.get("font", {}).get("glyph_missing") or []
        ok = (overflow.get("clipped") is False) and not missing
        add("content_complete", "no clipping, no missing glyphs",
            {"clipped": overflow.get("clipped"), "overshoot_in": overflow.get("overshoot_in"),
             "missing_glyphs": missing}, ok)
    if fig_info.get("error"):
        add("export", "success", f"error: {fig_info['error']}", False)

    if req.get("max_bytes"):
        add("file_size", f"<= {req['max_bytes']} bytes", size, size <= req["max_bytes"])
    else:
        add("file_size", None, size, None)

    all_items = [item for item in checks if item["pass"] is not None]
    all_pass = all(item["pass"] for item in all_items) if all_items else False
    items = {item["item"]: {"required": item["required"], "measured": item["measured"],
                            "pass": item["pass"]} for item in checks}
    aliases = {
        "size": "physical_size_in", "physical_size": "physical_size_in",
        "dimensions": "physical_size_in", "resolution": "resolution_dpi",
        "dpi": "resolution_dpi", "ppi": "resolution_dpi", "color": "color_mode",
        "colour": "color_mode", "colorspace": "color_mode",
        "color_space": "color_mode", "font": "font_family",
        "font_family": "font_family", "fonts": "font_family",
        "font_embed": "font_embedded", "embed_fonts": "font_embedded",
        "line_width": "line_width_pt", "linewidth": "line_width_pt",
        "max_file_size": "file_size", "file_size_limit": "file_size",
        "vector": "vector_content", "max_size": "file_size",
    }
    for alias, target in aliases.items():
        if target in items and alias not in items:
            items[alias] = dict(items[target])
    return {"checks": checks, "items": items, "all_pass": all_pass,
            "measurements": measured}


# --------------------------------------------------------------------------- main
def load_plot_script(path: Path):
    spec = importlib.util.spec_from_file_location("artwork_plot_script", str(path))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules["artwork_plot_script"] = module
    spec.loader.exec_module(module)
    if not hasattr(module, "make_figure"):
        raise RuntimeError(f"{path.name} does not define make_figure()")
    return module


def find_case(payload_path: Path, output_dir: Path) -> dict:
    candidates = [payload_path.parent / "case.json", payload_path.parent.parent / "case.json",
                  Path("/input/case.json"), output_dir / "case.json", Path.cwd() / "case.json"]
    for candidate in candidates:
        if candidate.exists():
            try:
                return json.loads(candidate.read_text(encoding="utf-8", errors="replace"))
            except Exception:  # noqa: BLE001
                continue
    return {}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("requirements", type=Path)
    parser.add_argument("plot_script", type=Path)
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args(argv)

    started = dt.datetime.now()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    raw_requirements = json.loads(args.requirements.read_text(encoding="utf-8",
                                                             errors="replace"))
    req = parse_requirements(raw_requirements)
    case = find_case(args.requirements, args.output_dir)
    case_id = str(case.get("case_id") or case.get("id") or args.requirements.parent.name
                  or "case")
    limits: list[str] = []
    notes: list[str] = []
    notes.append("preflight values are measured from the written file; no external "
                 "application was launched to verify compatibility")
    if req["format"] not in ("tiff", "pdf", "eps"):
        limits.append(f"unsupported format: {req['format']}")
        return finish(args, req, case, case_id, None, {"checks": [], "items": {},
                                                       "all_pass": False,
                                                       "notes": notes + limits},
                      {"error": f"unsupported format {req['format']}"}, limits, notes,
                      started)

    payload: dict = {"error": None}
    fig_info: dict = {"line_width": None, "page_overflow": None, "font": {}}
    target_name = req["file_name"] or f"figure.{req['format']}"
    target = args.output_dir / target_name
    try:
        module = load_plot_script(args.plot_script)
        fig = module.make_figure()
        if req["width_in"] and req["height_in"]:
            fig.set_size_inches(req["width_in"], req["height_in"])
        try:
            fig.tight_layout(pad=0.4)
        except Exception:  # noqa: BLE001
            pass
        fig_info["font"] = apply_font(fig, req["fonts"])
        if fig_info["font"].get("missing"):
            limits.append("font not installed: " + ", ".join(fig_info["font"]["missing"]) +
                          " (fallback used)")
        if fig_info["font"].get("glyph_missing"):
            limits.append("characters missing from the font: " +
                          " ".join(fig_info["font"]["glyph_missing"]))
        fig_info["line_width"] = apply_line_width(fig, req["line_width"])
        fig_info["colour"] = apply_colour_mode(fig, req["colour"])
        fig_info["page_overflow"] = page_overflow(fig)
        dpi = req["dpi"] or 300
        transparent = bool(req["transparency"])
        if req["format"] == "tiff":
            export_tiff(fig, target, req, dpi, transparent)
        elif req["format"] == "pdf":
            export_pdf(fig, target, req, dpi, transparent)
        else:
            if transparent:
                notes.append("EPS has no alpha channel: transparency was flattened to the "
                             "page background")
            export_eps(fig, target, req, dpi, transparent)
        plt.close(fig)
        payload["exported"] = target.name
    except Exception as error:  # noqa: BLE001
        fig_info["error"] = f"{type(error).__name__}: {error}"
        limits.append(f"export failed: {fig_info['error']}")
        notes.append(traceback.format_exc()[-800:])

    preflight = {"schema": "preflight/1.0", "file": target.name,
                 "generated_at": dt.datetime.now().isoformat(),
                 "checks": [], "items": {}, "all_pass": False, "notes": notes}
    if target.exists():
        preflight = run_preflight(target, req, req["format"], fig_info, req["dpi"] or 300)
        preflight.update({"schema": "preflight/1.0", "file": target.name,
                          "generated_at": dt.datetime.now().isoformat(),
                          "requirements_file": args.requirements.name,
                          "plot_script": args.plot_script.name,
                          "all_pass": preflight.get("all_pass", False),
                          "notes": notes,
                          "tools": {"python": platform.python_version(),
                                    "matplotlib": matplotlib.__version__,
                                    "pillow": getattr(__import__("PIL"), "__version__", None)
                                    if _has("PIL") else None,
                                    "font": fig_info.get("font", {}).get("applied")},
                          "raw_requirements": raw_requirements})
    return finish(args, req, case, case_id, target, preflight, payload, limits, notes, started)


def _has(name: str) -> bool:
    try:
        __import__(name)
        return True
    except Exception:  # noqa: BLE001
        return False


def finish(args, req, case, case_id, target, preflight, payload, limits, notes, started) -> int:
    out_dir: Path = args.output_dir
    # each item also appears at the top level: {"format": {"required", "measured", "pass"}, ...}
    for name, entry in (preflight.get("items") or {}).items():
        if isinstance(entry, dict):
            preflight.setdefault(name, entry)
    (out_dir / "preflight.json").write_text(
        json.dumps(preflight, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    contract = case.get("output_contract") or {}
    fields = list(contract.keys()) if isinstance(contract, dict) else (
        [str(item) for item in contract] if isinstance(contract, list) else [])
    results = {}
    for field in fields:
        lowered = field.lower()
        if "preflight" in lowered or "check" in lowered or "检查" in field or "报告" in field:
            artifact = "preflight.json"
        elif any(hint in lowered for hint in ("file", "image", "figure", "export", "图")) or \
                any(hint in field for hint in ("文件", "图稿")):
            artifact = target.name if target else None
        else:
            artifact = "preflight.json"
        results[field] = {"file": artifact,
                          "note": f"produced by export_artwork.py ({field})"}
    status = "success" if preflight.get("all_pass") else ("partial" if preflight.get("checks")
                                                          else "failed")
    result = {
        "schema": "export-artwork/result/1.0", "case_id": case_id, "status": status,
        "output_contract": case.get("output_contract"),
        "results": results,
        "files": [{"name": preflight.get("file"),
                   "bytes": (out_dir / preflight.get("file")).stat().st_size
                   if preflight.get("file") and (out_dir / preflight.get("file")).exists()
                   else None},
                  {"name": "preflight.json",
                   "bytes": (out_dir / "preflight.json").stat().st_size}],
        "preflight": {"file": "preflight.json", "all_pass": preflight.get("all_pass"),
                      "checks": len(preflight.get("checks") or []),
                      "failed": [item["item"] for item in preflight.get("checks") or []
                                 if item.get("pass") is False]},
        "requirements": {"file_name": req.get("file_name"), "format": req.get("format"),
                         "width_in": req.get("width_in"), "height_in": req.get("height_in"),
                         "dpi": req.get("dpi"), "colour": req.get("colour"),
                         "compression": req.get("compression"), "fonts": req.get("fonts"),
                         "transparency": req.get("transparency"),
                         "line_width": req.get("line_width"),
                         "max_bytes": req.get("max_bytes")},
        "limits": limits, "notes": notes,
        "run": {"started": started.isoformat(),
                "seconds": round((dt.datetime.now() - started).total_seconds(), 2),
                "tool": "export-artwork/1.0"},
    }
    for field, mapping in results.items():
        if isinstance(mapping, dict) and "file" in mapping and field not in result:
            result[field] = mapping["file"]
    result.setdefault("preflight_file", "preflight.json")
    result["all_pass"] = preflight.get("all_pass")
    (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1,
                                                    default=str), encoding="utf-8")
    summary = {"status": status, "exported": preflight.get("file"), "all_pass":
               preflight.get("all_pass"), "checks": len(preflight.get("checks") or []),
               "failed": result["preflight"]["failed"], "limits": limits}
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if status == "success" else 1


if __name__ == "__main__":
    raise SystemExit(main())
