"""Command-line interface for StdlibGuard."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .auditor import audit, format_text_report
from .manifests import discover_and_parse_manifests
from .scanner import scan_paths


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="stdlibguard",
        description=(
            "Audit Python imports against sys.stdlib_module_names and "
            "requirements.txt / pyproject.toml manifests."
        ),
    )
    parser.add_argument(
        "targets",
        nargs="*",
        default=["."],
        help="Python files or directories to scan (default: current directory).",
    )
    parser.add_argument(
        "--strict-stdlib",
        action="store_true",
        help="Fail if any third-party imports are detected, even if declared.",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format (default: text).",
    )
    parser.add_argument(
        "--requirements",
        action="append",
        default=None,
        help="Explicit path to a requirements.txt file (repeatable).",
    )
    parser.add_argument(
        "--pyproject",
        action="append",
        default=None,
        help="Explicit path to a pyproject.toml file (repeatable).",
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

    target_paths = [Path(t) for t in args.targets]
    req_paths = [Path(p) for p in args.requirements] if args.requirements else None
    pyp_paths = [Path(p) for p in args.pyproject] if args.pyproject else None

    scan_result = scan_paths(target_paths)
    manifest_result = discover_and_parse_manifests(
        target_paths=target_paths,
        requirements_paths=req_paths,
        pyproject_paths=pyp_paths,
    )
    report = audit(
        scan_result=scan_result,
        manifest_result=manifest_result,
        strict_stdlib=args.strict_stdlib,
    )

    if args.format == "json":
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(format_text_report(report))

    return report.exit_code


if __name__ == "__main__":
    sys.exit(main())
