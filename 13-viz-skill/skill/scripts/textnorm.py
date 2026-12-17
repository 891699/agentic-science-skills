#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Encoding detection, mojibake repair and text normalisation for dirty tables.

Storage faults are common in transcribed scientific tables: a UTF-8 file re-saved as GBK,
a values column that went through Excel and picked up non-breaking spaces, full-width
digits from a Chinese keyboard, or a CSV whose rows were pasted with smart quotes. Every
repair this module performs is returned in a record so the pipeline can log it instead of
changing the data silently.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from pathlib import Path

ENCODINGS = ("utf-8-sig", "utf-8", "gb18030", "big5", "cp1252", "latin-1")

MOJIBAKE_HINTS = ("Ã", "Â", "â€", "ðŸ", "ï»¿", "锟斤拷", "ï¿½", "Ã©", "Ã¨", "Ã¼", "Ã¶", "Ã±")

ZERO_WIDTH = "\u200b\u200c\u200d\ufeff\u2060"
SPACE_LIKE = "\u00a0\u2007\u202f\u2009\u200a\t"
DASHES = "\u2010\u2011\u2012\u2013\u2014\u2212"
SMART_QUOTES = {
    "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u00b4": "'",
    "\u2032": "'", "\u2033": '"',
}
FULLWIDTH_SIGNS = {
    "\uff0b": "+", "\uff0d": "-", "\uff0e": ".", "\uff0c": ",", "\uff1a": ":",
    "\uff08": "(", "\uff09": ")", "\uff1c": "<", "\uff1e": ">", "\uff05": "%",
    "\uff5e": "~", "\uff1d": "=",
}


def _count_hints(text: str) -> int:
    return sum(text.count(hint) for hint in MOJIBAKE_HINTS)


def _try_redecode(text: str) -> str | None:
    """Undo UTF-8-decoded-as-latin-1/cp1252 mojibake, when that reduces the damage."""
    for source in ("latin-1", "cp1252"):
        try:
            candidate = text.encode(source).decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            continue
        if candidate != text and _count_hints(candidate) < _count_hints(text):
            return candidate
    return None


def _undo_escapes(text: str) -> tuple[str, int]:
    """Turn a literal ``\\uXXXX`` sequence into its character."""
    pattern = re.compile(r"\\u([0-9a-fA-F]{4})")
    count = len(pattern.findall(text))
    return pattern.sub(lambda m: chr(int(m.group(1), 16)), text), count


def read_text(path: Path) -> tuple[str, dict]:
    """Read a text file, trying the encodings that show up in real lab exports."""
    raw = Path(path).read_bytes()
    text = None
    encoding = None
    repairs: list[dict] = []
    for candidate in ENCODINGS:
        try:
            text = raw.decode(candidate)
            encoding = candidate
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        text = raw.decode("latin-1", errors="replace")
        encoding = "latin-1"
        repairs.append({"repair": "encoding_fallback", "detail": "no strict decode succeeded"})
    if encoding in ("utf-8", "utf-8-sig") and text.startswith("\ufeff"):
        text = text.lstrip("\ufeff")
        repairs.append({"repair": "bom_removed"})
    if "\ufffd" in text:
        repairs.append({"repair": "replacement_char_present",
                        "detail": "some bytes could not be decoded; values marked invalid"})
    fixed = _try_redecode(text)
    if fixed:
        text = fixed
        repairs.append({"repair": "mojibake_repaired",
                        "detail": "re-decoded latin-1/cp1252 bytes as utf-8"})
    text, escaped = _undo_escapes(text)
    if escaped:
        repairs.append({"repair": "unicode_escapes_decoded", "count": escaped})
    if "\r" in text:
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        repairs.append({"repair": "line_endings_normalised"})
    if _count_hints(text):
        repairs.append({"repair": "mojibake_suspected",
                        "detail": "mojibake markers remain after the repair attempt"})
    meta = {
        "file": Path(path).name,
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "encoding": encoding,
        "repairs": repairs,
        "lines": text.count("\n") + 1,
    }
    return text, meta


def clean_text(value) -> str:
    """Normalise a text cell without changing its meaning."""
    if value is None:
        return ""
    text = str(value)
    for char in ZERO_WIDTH:
        text = text.replace(char, "")
    for char in SPACE_LIKE:
        text = text.replace(char, " ")
    for source, target in SMART_QUOTES.items():
        text = text.replace(source, target)
    for index, dash in enumerate(DASHES):
        text = text.replace(dash, "-")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def ascii_normalise(value) -> str:
    """NFKC plus bare ASCII signs, used before parsing numbers and units."""
    text = unicodedata.normalize("NFKC", str(value))
    for source, target in FULLWIDTH_SIGNS.items():
        text = text.replace(source, target)
    for char in SPACE_LIKE + ZERO_WIDTH:
        text = text.replace(char, " ")
    return re.sub(r"\s+", " ", text).strip()


def strike_quotes(text: str) -> str:
    return text.strip().strip('"').strip("'").strip()


def strip_unit_suffix(text: str) -> tuple[str, str]:
    """Split ``12.5 mg/L`` into the number part and the unit part."""
    match = re.match(r"^\s*([<>≤≥]?\s*[-+]?[\d\s.,eE×*^()±]+)\s*([A-Za-zµμ%°/][\wµμ%°/ .·\-^]*)\s*$",
                     text)
    if match:
        return match.group(1).strip(), match.group(2).strip()
    return text.strip(), ""


def has_cjk(text: str) -> bool:
    return any("\u4e00" <= char <= "\u9fff" for char in text or "")
