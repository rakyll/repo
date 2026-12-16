"""Command-line interface for secaudit."""

from __future__ import annotations

import argparse
import sys
from typing import Sequence

from secaudit import __version__
from secaudit.reporter import format_json, format_text
from secaudit.scanner import DEFAULT_EXCLUDED_DIRS, Severity, iter_python_files, scan_file


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="secaudit",
        description=(
            "Static security analyzer (SAST) for Python packages using the stdlib ast module."
        ),
    )
    parser.add_argument(
        "paths",
        nargs="+",
        help="Python file(s) or directory/package path(s) to scan.",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output report format (default: text).",
    )
    parser.add_argument(
        "--fail-on",
        choices=("none", "low", "medium", "high", "critical"),
        default="none",
        help=(
            "Exit with status 1 if any finding meets or exceeds this severity "
            "(default: none)."
        ),
    )
    parser.add_argument(
        "--exclude",
        action="append",
        default=[],
        metavar="DIR",
        help="Directory name to exclude (can be passed multiple times).",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    excluded = DEFAULT_EXCLUDED_DIRS | frozenset(args.exclude)
    try:
        files = iter_python_files(args.paths, excluded_dirs=excluded)
    except FileNotFoundError as exc:
        print(f"secaudit: error: {exc}", file=sys.stderr)
        return 2

    findings = []
    errors: list[tuple[str, str]] = []
    for py_file in files:
        try:
            findings.extend(scan_file(py_file))
        except SyntaxError as exc:
            errors.append((str(py_file), f"SyntaxError: {exc.msg} (line {exc.lineno})"))
        except OSError as exc:
            errors.append((str(py_file), f"OSError: {exc}"))

    findings.sort(key=lambda f: (f.file_path, f.line, f.column, f.rule_id))

    if args.format == "json":
        output = format_json(
            findings,
            errors=errors,
            scanned_files=len(files),
            version=__version__,
        )
    else:
        output = format_text(
            findings,
            errors=errors,
            scanned_files=len(files),
        )

    print(output)

    if args.fail_on != "none":
        threshold = Severity.from_str(args.fail_on)
        if any(f.severity >= threshold for f in findings):
            return 1

    return 0
