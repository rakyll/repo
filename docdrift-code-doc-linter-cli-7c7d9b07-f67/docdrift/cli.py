"""Command-line interface for DocDrift."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .linter import LintResult, lint_repository


def build_parser() -> argparse.ArgumentParser:
    """Create and return the argparse parser for docdrift."""
    parser = argparse.ArgumentParser(
        prog="docdrift",
        description="Detect documentation drift between Python AST/argparse and Markdown docs.",
    )
    parser.add_argument(
        "--root",
        default=".",
        help="Repository root directory to scan (default: .)",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format (default: text)",
    )
    parser.add_argument(
        "--ignore",
        action="append",
        default=[],
        metavar="GLOB",
        help="Glob pattern of paths to ignore (can be specified multiple times)",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def format_text(result: LintResult) -> str:
    """Render *result* as human-readable text."""
    lines: list[str] = []
    for f in result.findings:
        lines.append(f"{f.file}:{f.line}: [{f.kind}] {f.message}")
    lines.append(
        f"Scanned {result.python_files_scanned} Python file(s) and "
        f"{result.markdown_files_scanned} Markdown file(s): "
        f"{len(result.findings)} issue(s) found."
    )
    return "\n".join(lines)


def format_json(result: LintResult) -> str:
    """Render *result* as formatted JSON."""
    return json.dumps(result.to_dict(), indent=2)


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point returning exit code 0 (clean) or 1 (drift/error)."""
    parser = build_parser()
    args = parser.parse_args(argv)

    root = Path(args.root)
    if not root.exists() or not root.is_dir():
        err_msg = f"Root path does not exist or is not a directory: {args.root}"
        if args.format == "json":
            print(json.dumps({"error": err_msg, "findings": [], "summary": {"total": 0}}))
        else:
            print(f"error: {err_msg}", file=sys.stderr)
        return 1

    result = lint_repository(root, ignore_globs=args.ignore)
    if args.format == "json":
        print(format_json(result))
    else:
        print(format_text(result))
    return result.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
