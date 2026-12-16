"""Parsers for JSON, TOML, INI, and CSV configuration/data files."""

from __future__ import annotations

import configparser
import csv
import io
import json
import tomllib
from pathlib import Path
from typing import Any

SUPPORTED_FORMATS = ("json", "toml", "ini", "csv")

EXTENSION_MAP: dict[str, str] = {
    ".json": "json",
    ".toml": "toml",
    ".ini": "ini",
    ".cfg": "ini",
    ".conf": "ini",
    ".csv": "csv",
}


class ParseError(Exception):
    """Raised when an input file cannot be parsed or its format is unsupported."""


def detect_format(path: str | Path, input_format: str = "auto") -> str:
    """Resolve the input format from an explicit override or file extension."""
    fmt = input_format.lower()
    if fmt != "auto":
        if fmt not in SUPPORTED_FORMATS:
            raise ParseError(
                f"Unsupported format {input_format!r}; expected one of: {', '.join(SUPPORTED_FORMATS)}"
            )
        return fmt

    suffix = Path(path).suffix.lower()
    if suffix in EXTENSION_MAP:
        return EXTENSION_MAP[suffix]
    raise ParseError(
        f"Cannot auto-detect format for {str(path)!r} (extension {suffix!r}); "
        f"specify --input-format ({', '.join(SUPPORTED_FORMATS)})"
    )


def _parse_json(text: str, source: str) -> Any:
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ParseError(f"Invalid JSON in {source}: {exc}") from exc


def _parse_toml(text: str, source: str) -> dict[str, Any]:
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise ParseError(f"Invalid TOML in {source}: {exc}") from exc


def _parse_ini(text: str, source: str) -> dict[str, dict[str, str]]:
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str  # preserve key case
    try:
        parser.read_string(text, source=source)
    except configparser.Error as exc:
        raise ParseError(f"Invalid INI in {source}: {exc}") from exc

    data: dict[str, dict[str, str]] = {}
    defaults = dict(parser.defaults())
    if defaults:
        data["DEFAULT"] = defaults
    for section in parser.sections():
        # items(raw=True) includes DEFAULT keys; extract section-specific keys cleanly
        section_dict: dict[str, str] = {}
        for key, value in parser.items(section):
            if key not in defaults or parser.has_option(section, key) and key in parser._sections[section]:
                section_dict[key] = value
        data[section] = section_dict
    return data


def _parse_csv(text: str, source: str) -> list[dict[str, Any]]:
    try:
        reader = csv.reader(io.StringIO(text, newline=""))
        rows = list(reader)
    except csv.Error as exc:
        raise ParseError(f"Invalid CSV in {source}: {exc}") from exc

    if not rows:
        return []

    headers = rows[0]
    if len(rows) == 1:
        # Header-only CSV: represent empty table with header schema if needed,
        # or empty list if no data rows. Representing empty rows as [] keeps
        # row comparison consistent, while header-only diffs still work if we
        # compare headers? Wait: if there are no data rows, return [] unless
        # headers differ? Actually returning [] for 0 data rows is standard;
        # let's keep each data row as a dict keyed by header.
        return []

    parsed_rows: list[dict[str, Any]] = []
    for row in rows[1:]:
        row_dict: dict[str, Any] = {}
        for idx, header in enumerate(headers):
            key = header if header else f"col_{idx}"
            row_dict[key] = row[idx] if idx < len(row) else None
        if len(row) > len(headers):
            for idx in range(len(headers), len(row)):
                row_dict[f"col_{idx}"] = row[idx]
        parsed_rows.append(row_dict)
    return parsed_rows


def parse_text(text: str, fmt: str, source: str = "<string>") -> Any:
    """Parse raw text according to the specified format."""
    fmt_lower = fmt.lower()
    if fmt_lower == "json":
        return _parse_json(text, source)
    if fmt_lower == "toml":
        return _parse_toml(text, source)
    if fmt_lower == "ini":
        return _parse_ini(text, source)
    if fmt_lower == "csv":
        return _parse_csv(text, source)
    raise ParseError(f"Unsupported format: {fmt!r}")


def parse_file(path: str | Path, input_format: str = "auto") -> Any:
    """Read and parse a file into a Python data structure."""
    file_path = Path(path)
    fmt = detect_format(file_path, input_format=input_format)
    try:
        text = file_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise OSError(f"Failed to read {file_path}: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise ParseError(f"Failed to decode {file_path} as UTF-8: {exc}") from exc
    return parse_text(text, fmt, source=str(file_path))
