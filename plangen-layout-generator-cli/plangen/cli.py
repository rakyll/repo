"""Command-line interface for plangen."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Sequence

from . import __version__
from .errors import PlangenError, StrictComplianceError
from .models import parse_spec
from .solver import solve_layout


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="plangen",
        description=(
            "Generate deterministic 2D JSON house layouts from a room-program spec, "
            "compatible with floorplan-svg-area-cli."
        ),
    )
    parser.add_argument(
        "spec",
        help="Path to the input room-program JSON specification file (or '-' for stdin).",
    )
    parser.add_argument(
        "-o",
        "--output",
        help="Path to write the generated layout JSON (defaults to stdout).",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 2 if any layout constraint in compliance_report is violated.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def _read_spec_json(spec_arg: str) -> object:
    if spec_arg == "-":
        raw = sys.stdin.read()
    else:
        path = Path(spec_arg)
        if not path.is_file():
            raise PlangenError(f"Input specification file not found: {spec_arg}")
        raw = path.read_text(encoding="utf-8")
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise PlangenError(f"Invalid JSON in specification: {exc}") from exc


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        raw_data = _read_spec_json(args.spec)
        spec = parse_spec(raw_data)
        result = solve_layout(spec)
        payload = json.dumps(result.to_dict(), indent=2) + "\n"

        if args.output:
            out_path = Path(args.output)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(payload, encoding="utf-8")
        else:
            sys.stdout.write(payload)

        if args.strict and not result.compliance_report.get("compliant", False):
            violations = result.compliance_report.get("violations", [])
            raise StrictComplianceError(
                f"Strict compliance check failed with {len(violations)} violation(s)."
            )
    except PlangenError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return exc.exit_code
    except OSError as exc:
        print(f"error: I/O failure: {exc}", file=sys.stderr)
        return 1

    return 0
