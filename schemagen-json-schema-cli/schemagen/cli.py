"""Command-line interface for schemagen."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from schemagen.infer import (
    InferenceOptions,
    SchemaParseError,
    infer_schema,
    load_samples,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="schemagen",
        description="Infer a JSON Schema (Draft 2020-12) from sample JSON, JSONL, or CSV files.",
    )
    parser.add_argument(
        "input",
        help="Path to input file, or '-' to read from stdin.",
    )
    parser.add_argument(
        "--input-format",
        choices=("auto", "json", "jsonl", "csv"),
        default="auto",
        help="Input file format (default: auto).",
    )
    parser.add_argument(
        "--title",
        default=None,
        help="Optional title for the generated JSON Schema.",
    )
    parser.add_argument(
        "--infer-bounds",
        action="store_true",
        help="Infer numeric minimum/maximum, string minLength/maxLength, and array minItems/maxItems.",
    )
    parser.add_argument(
        "--infer-enums",
        action="store_true",
        help="Infer bounded discrete enum sets for scalar values.",
    )
    parser.add_argument(
        "--max-enum-values",
        type=int,
        default=10,
        help="Maximum distinct values before skipping enum inference (default: 10).",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 1 if inference produces warnings (empty data, empty arrays, or heterogeneous types).",
    )
    parser.add_argument(
        "--out",
        default="-",
        help="Output file path, or '-' for stdout (default: '-').",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.max_enum_values < 1:
        print("Error: --max-enum-values must be >= 1.", file=sys.stderr)
        return 2

    filename: str | None = None if args.input == "-" else args.input
    try:
        if args.input == "-":
            raw_text = sys.stdin.read()
        else:
            raw_text = Path(args.input).read_text(encoding="utf-8")
    except OSError as exc:
        print(f"Error reading input '{args.input}': {exc}", file=sys.stderr)
        return 2

    try:
        samples, detected_format = load_samples(
            raw_text,
            input_format=args.input_format,
            filename=filename,
        )
        options = InferenceOptions(
            infer_bounds=args.infer_bounds,
            infer_enums=args.infer_enums,
            max_enum_values=args.max_enum_values,
            title=args.title,
            strict=args.strict,
        )
        result = infer_schema(samples, options=options, detected_format=detected_format)
    except SchemaParseError as exc:
        print(f"Parse error: {exc}", file=sys.stderr)
        return 2

    output_text = json.dumps(result.schema, indent=2) + "\n"

    if args.out == "-":
        sys.stdout.write(output_text)
    else:
        try:
            out_path = Path(args.out)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(output_text, encoding="utf-8")
        except OSError as exc:
            print(f"Error writing output '{args.out}': {exc}", file=sys.stderr)
            return 2

    if args.strict and result.warnings:
        for warning in result.warnings:
            print(f"Strict warning: {warning}", file=sys.stderr)
        return 1

    return 0
