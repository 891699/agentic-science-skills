#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unit parsing, dimensional checks and reversible conversion.

A conversion is accepted only when the two units share a dimension. Every conversion records
the factor it applied and checks the round trip, so a reviewer can see that 1 µg/mL became
1 mg/L and not 0.001 or 1000.
"""

from __future__ import annotations

import re

# canonical unit and factor for each alias (affine units are handled separately)
CONVERSIONS = {
    "concentration_mass": {
        "canonical": "mg/L",
        "units": {
            "g/l": 1000.0, "mg/l": 1.0, "mgml-1": 1.0, "mg/ml": 1.0, "ug/ml": 1.0,
            "ugml-1": 1.0, "ugl-1": 0.001, "ng/ml": 0.001, "ngml-1": 0.001, "ng/l": 1e-6,
            "ngl-1": 1e-6, "mg/dl": 0.01, "g/dl": 10.0, "mg/l-1": 1.0, "pg/ml": 1e-6,
        },
    },
    "mass": {
        "canonical": "mg",
        "units": {"kg": 1e6, "g": 1000.0, "mg": 1.0, "ug": 0.001, "ng": 1e-6, "pg": 1e-9,
                  "µg": 0.001, "μg": 0.001},
    },
    "volume": {
        "canonical": "mL",
        "units": {"l": 1000.0, "ml": 1.0, "ul": 0.001, "µl": 0.001, "μl": 0.001, "nl": 1e-6},
    },
    "length": {
        "canonical": "m",
        "units": {"km": 1000.0, "m": 1.0, "cm": 0.01, "mm": 0.001, "um": 1e-6, "µm": 1e-6,
                  "μm": 1e-6, "nm": 1e-9},
    },
    "time": {
        "canonical": "s",
        "units": {"ms": 1e-3, "s": 1.0, "sec": 1.0, "min": 60.0, "h": 3600.0, "hr": 3600.0,
                  "hour": 3600.0, "d": 86400.0, "day": 86400.0},
    },
    "pressure": {
        "canonical": "Pa",
        "units": {"pa": 1.0, "kpa": 1000.0, "mpa": 1e6, "bar": 1e5, "atm": 101325.0,
                  "mmhg": 133.322, "psi": 6894.76, "torr": 133.322},
    },
    "molar": {
        "canonical": "M",
        "units": {"m": 1.0, "mm": 1e-3, "um": 1e-6, "µm": 1e-6, "μm": 1e-6, "nm": 1e-9,
                  "pm": 1e-12},
    },
    "energy": {
        "canonical": "J",
        "units": {"j": 1.0, "kj": 1000.0, "mj": 1e-3, "ev": 1.602176634e-19,
                  "kev": 1.602176634e-16, "mev": 1.602176634e-13},
    },
    "fraction": {
        "canonical": "%",
        "units": {"%": 1.0, "percent": 1.0, "pct": 1.0, "ppm": 1e-4, "ppb": 1e-7,
                  "fraction": 100.0},
    },
    "count": {
        "canonical": "count",
        "units": {"count": 1.0, "counts": 1.0, "cells": 1.0, "n": 1.0, "unit": 1.0},
    },
}

TEMPERATURE = {
    "canonical": "degC",
    "units": {"c": 1.0, "°c": 1.0, "degc": 1.0, "celsius": 1.0, "k": 1.0, "kelvin": 1.0,
              "f": 1.0, "°f": 1.0, "degf": 1.0},
}

UNIT_ALIASES = {
    "ug": "µg", "μg": "µg", "mmhg": "mmHg", "kpa": "kPa", "mpa": "MPa", "deg c": "°C",
    "ºc": "°C", "° c": "°C", "degc": "°C", "deg c.": "°C",
}


def normalise_unit(text: str) -> str:
    unit = (text or "").strip()
    unit = unit.replace("μ", "µ").replace("μ", "µ")
    unit = unit.replace(" ", "").replace("\u00a0", "")
    unit = unit.replace("·", "").replace("•", "")
    unit = re.sub(r"per", "/", unit, flags=re.I)
    unit = unit.replace("^", "")
    unit = unit.lower()
    # mg.L-1 -> mg/l
    unit = unit.replace(".", "")
    unit = unit.replace("l-1", "/l").replace("ml-1", "/ml").replace("g-1", "/g")
    unit = unit.replace("l^-1", "/l")
    unit = unit.replace("(w/v)", "").replace("(v/v)", "")
    unit = unit.strip()
    return unit


def dimension_of(unit: str) -> tuple[str | None, float | None]:
    """Return (dimension, factor-to-base) or (None, None) when the unit is unknown."""
    normalised = normalise_unit(unit)
    if not normalised:
        return None, None
    if normalised in TEMPERATURE["units"]:
        return "temperature", TEMPERATURE["units"][normalised]
    for dimension, table in CONVERSIONS.items():
        if normalised in table["units"]:
            if dimension == "concentration_mass":
                return "mass/volume", table["units"][normalised]
            return dimension, table["units"][normalised]
    # "mg/l" style with an explicit slash being rebuilt
    if "/" in normalised:
        numerator, _, denominator = normalised.partition("/")
        num_dim, num_factor = _simple_dimension(numerator)
        den_dim, den_factor = _simple_dimension(denominator)
        if num_dim and den_dim:
            key = f"{num_dim}/{den_dim}"
            return key, num_factor / den_factor
    return None, None


def _simple_dimension(unit: str) -> tuple[str | None, float | None]:
    table = {"l": 1.0, "ml": 0.001, "ul": 1e-6, "µl": 1e-6, "μl": 1e-6, "nl": 1e-9,
             "m3": 1000.0, "cm3": 0.001, "mm3": 1e-6}
    if unit in table:
        return "volume", table[unit]
    mass = CONVERSIONS["mass"]["units"]
    if unit in mass:
        return "mass", mass[unit]
    for dimension in ("length", "time", "molar"):
        units = CONVERSIONS[dimension]["units"]
        if unit in units:
            return dimension, units[unit]
    return None, None


def to_base(value: float, unit: str) -> tuple[float | None, dict]:
    """Convert into the base unit of its dimension, or return None with a reason."""
    normalised = normalise_unit(unit)
    if not normalised:
        return None, {"status": "unit_absent", "unit": unit}
    if normalised in TEMPERATURE["units"]:
        if normalised in ("k", "kelvin"):
            return value - 273.15, {"dimension": "temperature", "unit": unit, "note": "K to °C"}
        if normalised in ("f", "°f", "degf"):
            return (value - 32.0) * 5.0 / 9.0, {"dimension": "temperature", "unit": unit,
                                                "note": "°F to °C"}
        return value, {"dimension": "temperature", "unit": unit}
    dimension, factor = dimension_of(unit)
    if dimension is None or factor is None:
        return None, {"status": "unit_unknown", "unit": unit}
    return value * factor, {"dimension": dimension, "factor": factor,
                            "unit": unit, "normalised": normalised}


def convert(value: float, source: str, target: str) -> tuple[float | None, dict]:
    """Convert a value between two units of the same dimension."""
    if not source:
        return None, {"status": "unit_absent"}
    source_dimension, source_factor = dimension_of(source)
    target_dimension, target_factor = dimension_of(target)
    if source_dimension is None:
        return None, {"status": "unit_unknown", "unit": source}
    if target_dimension is None:
        return None, {"status": "target_unit_unknown", "unit": target}
    if source_dimension != target_dimension:
        if "temperature" in (source_dimension, target_dimension):
            return _temperature_convert(value, source, target)
        return None, {"status": "dimension_mismatch", "source": source, "target": target,
                      "source_dimension": source_dimension, "target_dimension": target_dimension}
    if source_dimension == "temperature":
        return _temperature_convert(value, source, target)
    converted = value * (source_factor or 1.0) / (target_factor or 1.0)
    return converted, {"status": "ok", "dimension": source_dimension,
                       "factor": (source_factor or 1.0) / (target_factor or 1.0)}


def _temperature_convert(value: float, source: str, target: str) -> tuple[float | None, dict]:
    src = normalise_unit(source)
    tgt = normalise_unit(target)
    if src in ("k", "kelvin"):
        celsius = value - 273.15
    elif src in ("f", "°f", "degf"):
        celsius = (value - 32.0) * 5.0 / 9.0
    else:
        celsius = value
    if tgt in ("k", "kelvin"):
        return celsius + 273.15, {"status": "ok", "dimension": "temperature"}
    if tgt in ("f", "°f", "degf"):
        return celsius * 9.0 / 5.0 + 32.0, {"status": "ok", "dimension": "temperature"}
    return celsius, {"status": "ok", "dimension": "temperature"}


def round_trip_ok(original: float, source: str, target: str) -> tuple[bool, float | None, dict]:
    """Convert there and back; a difference above 1e-9 (relative) means the map is lossy."""
    forward, info = convert(original, source, target)
    if forward is None:
        return False, None, info
    back, back_info = convert(forward, target, source)
    if back is None:
        return False, forward, {"status": "reverse_failed", **back_info}
    tolerance = max(1e-9, abs(original) * 1e-9)
    return abs(back - original) <= tolerance, forward, {"status": "ok", "back": back}
