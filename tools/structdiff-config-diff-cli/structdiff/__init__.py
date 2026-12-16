"""StructDiff: semantic diffing for JSON, TOML, INI, and CSV files."""

from structdiff.differ import DiffEntry, DiffResult, diff_structures
from structdiff.formatters import format_diff, format_json, format_text
from structdiff.parsers import ParseError, detect_format, parse_file, parse_text

__version__ = "0.1.0"

__all__ = [
    "DiffEntry",
    "DiffResult",
    "ParseError",
    "__version__",
    "detect_format",
    "diff_structures",
    "format_diff",
    "format_json",
    "format_text",
    "parse_file",
    "parse_text",
]
