#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Classify one table cell: missing marker, censored value, number, date or text.

The categories matter more than the value. A blank cell, the string ``ND``, the code
``-999`` and a real zero are four different things, and a cleaning report that merges them
is wrong even if every number it prints is arithmetically fine. This module therefore
returns a category for every cell and never fills a gap.
"""

from __future__ import annotations

import datetime as _dt
import re
import unicodedata

MISSING_MARKERS = {
    "": "missing_empty",
    "na": "not_reported", "n/a": "not_reported", "n.a.": "not_reported", "n.a": "not_reported",
    "nan": "not_reported", "none": "not_reported", "null": "not_reported",
    "nil": "not_reported", "missing": "not_reported", "missingvalue": "not_reported",
    "notavailable": "not_reported", "notreported": "not_reported", "nr": "not_reported",
    "notapplicable": "not_applicable", "不适用": "not_applicable",
    "无": "not_reported", "未知": "unknown", "unknown": "unknown",
    "nd": "not_detected", "n.d.": "not_detected", "n.d": "not_detected",
    "notdetected": "not_detected", "未检测": "not_detected", "未检测到": "not_detected",
    "未测": "not_detected", "未检出": "not_detected",
    "bdl": "below_detection_limit", "belowdetectionlimit": "below_detection_limit",
    "低于检出限": "below_detection_limit", "低于检测限": "below_detection_limit",
    "nc": "not_collected", "notcollected": "not_collected", "未采集": "not_collected",
    "缺失": "missing_empty", "无数据": "missing_empty", "数据缺失": "missing_empty",
    "空": "missing_empty", "-": "not_reported", "--": "not_reported", "---": "not_reported",
    "—": "not_reported", "–": "not_reported", "?": "unknown", "？": "unknown",
}

DEFAULT_SENTINELS = ("-999", "-9999", "-99999", "-999.0", "-9999.0", "9999", "99999")

CENSOR_RE = re.compile(r"^\s*(<=|>=|<|>|≤|≥)\s*(.+?)\s*$")
PLUSMINUS_RE = re.compile(r"^\s*(.+?)\s*(?:±|\+/-|\+-)\s*(.+?)\s*$")
SCI_EPOW_RE = re.compile(r"^(.*?)[x×*]\s*10\s*\^?\s*([-+]?\d+)\s*$")
PAREN_NEG_RE = re.compile(r"^\((.*)\)$")
ISO_DATE_RE = re.compile(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:[ T](\d{2}):(\d{2})(?::(\d{2}))?)?$")
DMY_DATE_RE = re.compile(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})(?:[ T](\d{2}):(\d{2}))?$")
MONTH_NAME = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3, "apr": 4,
    "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7, "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9, "oct": 10, "october": 10, "nov": 11,
    "november": 11, "dec": 12, "december": 12,
}


def ascii_text(value) -> str:
    text = unicodedata.normalize("NFKC", str(value))
    for char in ("\u00a0", "\u2007", "\u202f", "\u2009", "\u200a", "\t"):
        text = text.replace(char, " ")
    for source, target in (("\uff0b", "+"), ("\uff0d", "-"), ("\uff0e", "."), ("\uff0c", ","),
                           ("\uff1a", ":"), ("\uff08", "("), ("\uff09", ")"), ("\uff1c", "<"),
                           ("\uff1e", ">"), ("\uff05", "%"), ("\uff5e", "~"), ("\uff1d", "=")):
        text = text.replace(source, target)
    return re.sub(r"\s+", " ", text).strip()


def normalise_marker(text: str) -> str:
    out = ascii_text(text).lower()
    for dash in ("\u2010", "\u2011", "\u2012", "\u2013", "\u2014", "\u2212"):
        out = out.replace(dash, "-")
    return out.replace(" ", "")


def classify_missing(text: str) -> str | None:
    norm = normalise_marker(text)
    if norm in MISSING_MARKERS:
        return MISSING_MARKERS[norm]
    if norm.startswith("n/a(") or norm.startswith("na("):
        return "not_applicable"
    if norm.startswith("<") and "lod" in norm:
        return "below_detection_limit"
    return None


def parse_number(text: str, decimal_comma: bool = False) -> dict | None:
    """Return {value, unit, sd} or None when the text is not numeric."""
    raw = ascii_text(text).strip().strip('"').strip("'").strip()
    if not raw:
        return None
    value = raw
    sci = SCI_EPOW_RE.match(value)
    if sci:
        value = f"{sci.group(1)}e{sci.group(2)}"
    unit = ""
    if value.endswith("%"):
        unit = "%"
        value = value[:-1].strip()
    sd = None
    plusminus = PLUSMINUS_RE.match(value)
    if plusminus:
        left, right = plusminus.group(1).strip(), plusminus.group(2).strip()
        value = left
        number = parse_number(right, decimal_comma)
        if number:
            sd = number["value"]
    paren = PAREN_NEG_RE.match(value)
    if paren:
        inner = parse_number(paren.group(1), decimal_comma)
        if inner:
            return {"value": -abs(inner["value"]), "sd": sd,
                    "unit": unit or inner.get("unit", "")}
    # thousand separators; German style 1.234,5 when decimal commas are in use
    cleaned = value.replace(" ", "")
    # 1,2E+1: the comma is a decimal point inside a number with an exponent
    if decimal_comma:
        cleaned = re.sub(r"(\d),(\d+)(?=[eE])", r"\1.\2", cleaned)
    if decimal_comma and re.fullmatch(r"[-+]?\d{1,3}(?:\.\d{3})+,\d+", cleaned):
        cleaned = cleaned.replace(".", "").replace(",", ".")
    elif decimal_comma and re.fullmatch(r"[-+]?\d+,\d+", cleaned):
        cleaned = cleaned.replace(",", ".")
    elif re.fullmatch(r"[-+]?\d{1,3}(?:[,_]\d{3})+(?:\.\d+)?", cleaned):
        cleaned = cleaned.replace(",", "").replace("_", "")
    elif re.fullmatch(r"[-+]?\d+\.\d+", cleaned):
        pass
    elif re.fullmatch(r"[-+]?\d+,\d{1,2}", cleaned):
        cleaned = cleaned.replace(",", ".")
    elif re.fullmatch(r"[-+]?\d+\.\d{1,3}(?:\.\d{3})+", cleaned):
        # 1.234.567 should be a grouping, never a decimal number
        return None
    cleaned = cleaned.replace("_", "")
    if re.fullmatch(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", cleaned):
        pass  # already a pure number, including a lower-case exponent such as 1.2e-2
    else:
        match = re.match(r"^([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*([A-Za-zµμ%°/][\wµμ%°/ .·\-^]*)$",
                         cleaned)
        if match:
            cleaned = match.group(1)
            unit = unit or match.group(2).strip()
    try:
        number = float(cleaned)
    except ValueError:
        return None
    return {"value": number, "sd": sd, "unit": unit}


def clean_string(value) -> str:
    if value is None:
        return ""
    text = str(value)
    for char in ("\u200b", "\u200c", "\u200d", "\ufeff", "\u2060"):
        text = text.replace(char, "")
    for char in ("\u00a0", "\u2007", "\u202f", "\u2009", "\u200a"):
        text = text.replace(char, " ")
    return re.sub(r"\s+", " ", text).strip()


def parse_date(text: str) -> dict | None:
    raw = ascii_text(text)
    iso = ISO_DATE_RE.match(raw)
    if iso:
        try:
            _dt.date(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)))
        except ValueError:
            return None
        out = f"{int(iso.group(1)):04d}-{int(iso.group(2)):02d}-{int(iso.group(3)):02d}"
        if iso.group(4):
            out += f"T{iso.group(4)}:{iso.group(5)}"
        return {"iso": out, "note": ""}
    dmy = DMY_DATE_RE.match(raw)
    if dmy:
        first, second, year = int(dmy.group(1)), int(dmy.group(2)), int(dmy.group(3))
        as_dmy = as_mdy = None
        for kind in ("dmy", "mdy"):
            day, month = (first, second) if kind == "dmy" else (second, first)
            try:
                _dt.date(year, month, day)
                if kind == "dmy":
                    as_dmy = (year, month, day)
                else:
                    as_mdy = (year, month, day)
            except ValueError:
                continue
        note = ""
        if as_dmy and as_mdy and as_dmy != as_mdy:
            note = "ambiguous day/month order; kept day-first and flagged"
            chosen = as_dmy
        elif as_dmy:
            chosen = as_dmy
        elif as_mdy:
            chosen = as_mdy
            note = "month-first order inferred because day-first is not a valid date"
        else:
            return None
        return {"iso": f"{chosen[0]:04d}-{chosen[1]:02d}-{chosen[2]:02d}", "note": note}
    words = re.split(r"[\s,]+", raw)
    if len(words) >= 2:
        month = None
        rest = []
        for word in words:
            key = word.strip(".").lower()
            if key in MONTH_NAME:
                month = MONTH_NAME[key]
            elif word.isdigit():
                rest.append(int(word))
        if month and rest:
            year = next((value for value in rest if value > 1900), None)
            day = next((value for value in rest if value <= 31), None)
            if year and day:
                try:
                    _dt.date(year, month, day)
                except ValueError:
                    return None
                return {"iso": f"{year:04d}-{month:02d}-{day:02d}", "note": "month name parsed"}
    return None


def parse_cell(text, column_kind: str = "auto", decimal_comma: bool = False,
               sentinels=DEFAULT_SENTINELS, bounds: dict | None = None) -> dict:
    """Classify one cell and say how it should be treated downstream."""
    raw = clean_string(text)
    result = {"raw": raw, "status": "ok", "category": "", "value": None, "unit": "",
              "note": "", "operator": "", "sd": None}
    if raw == "":
        result.update(status="missing", category="missing_empty")
        return result
    marker = classify_missing(raw)
    if marker:
        result.update(status="missing", category=marker,
                      note=f"marker {raw!r} classified as {marker}")
        if marker == "below_detection_limit":
            result.update(status="censored", operator="<", category="below_detection_limit")
        return result
    censor = CENSOR_RE.match(ascii_text(raw))
    if censor:
        op = censor.group(1).replace("≤", "<=").replace("≥", ">=")
        inner = parse_number(censor.group(2), decimal_comma)
        if inner:
            result.update(status="censored", category="censored_value",
                          value=inner["value"], operator=op, unit=inner.get("unit", ""),
                          note=f"bound only: {op}{inner['value']}")
            return result
    if column_kind == "date":
        parsed = parse_date(raw)
        if parsed:
            result.update(status="ok", category="date", value=parsed["iso"],
                          note=parsed.get("note", ""))
            return result
    sentinel_set = {str(s).strip() for s in (sentinels or DEFAULT_SENTINELS)}
    if ascii_text(raw).replace(",", "").replace("+", "") in sentinel_set:
        result.update(status="missing", category="missing_sentinel",
                      note=f"sentinel code {raw!r}")
        return result
    number = parse_number(raw, decimal_comma)
    if number is not None:
        result.update(status="ok", category="number", value=number["value"],
                      unit=number["unit"], sd=number["sd"])
        if bounds:
            low, high = bounds.get("min"), bounds.get("max")
            value = number["value"]
            if (low is not None and value < float(low)) or (high is not None and value > float(high)):
                result.update(status="out_of_range",
                              note=f"value {value} outside the physical range [{low}, {high}]")
        return result
    if column_kind in ("text", "date"):
        result.update(status="ok", category="text", value=raw)
        return result
    result.update(status="invalid", category="non_numeric",
                  note="numeric column contains text that is not a marker")
    return result
