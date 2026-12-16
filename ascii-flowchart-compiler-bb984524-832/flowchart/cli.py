"""Command-line interface for the ASCII Flowchart Compiler."""

import argparse
import sys
from pathlib import Path
from typing import List, Optional

from .errors import FlowchartError
from .renderer import compile_flowchart
from .styles import VALID_DIRECTIONS, VALID_STYLES


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="flowchart",
        description="Compile declarative JSON or text node-and-edge specs into UTF-8 box-drawing flowcharts.",
    )
    parser.add_argument(
        "input",
        nargs="?",
        default="-",
        help="Path to input spec file (JSON or text), or '-' to read from stdin (default: stdin).",
    )
    parser.add_argument(
        "-f",
        "--format",
        choices=("auto", "json", "text"),
        default="auto",
        help="Input specification format (default: auto).",
    )
    parser.add_argument(
        "-s",
        "--style",
        choices=VALID_STYLES,
        default=None,
        help="Override default box style (single, double, rounded).",
    )
    parser.add_argument(
        "-d",
        "--direction",
        choices=VALID_DIRECTIONS,
        default=None,
        help="Override layout direction (TB or LR).",
    )
    parser.add_argument(
        "-w",
        "--max-width",
        type=int,
        default=None,
        help="Override max text width inside boxes before wrapping.",
    )
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Write rendered flowchart to a UTF-8 file instead of stdout.",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.input == "-":
            spec_text = sys.stdin.read()
        else:
            path = Path(args.input)
            spec_text = path.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"Error reading input '{args.input}': {exc}", file=sys.stderr)
        return 1

    try:
        rendered = compile_flowchart(
            spec_text,
            fmt=args.format,
            direction=args.direction,
            style=args.style,
            max_width=args.max_width,
        )
    except FlowchartError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.output:
        try:
            Path(args.output).write_text(rendered + ("\n" if rendered else ""), encoding="utf-8")
        except OSError as exc:
            print(f"Error writing output '{args.output}': {exc}", file=sys.stderr)
            return 1
    else:
        if rendered:
            print(rendered)

    return 0
