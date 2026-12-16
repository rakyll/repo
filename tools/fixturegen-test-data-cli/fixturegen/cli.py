"""Command-line interface for fixturegen."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from .formatters import format_fixtures
from .generator import SchemaError, generate_fixtures


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fixturegen",
        description="Generate deterministic JSON, JSONL, or CSV test fixtures from a JSON Schema (Draft 2020-12).",
    )
    parser.add_argument(
        "schema",
        help="Path to the JSON Schema file (or '-' to read from stdin).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=0,
        help="Random seed for deterministic generation (default: 0).",
    )
    parser.add_argument(
        "--count",
        type=int,
        default=1,
        help="Number of fixture records to generate (default: 1).",
    )
    parser.add_argument(
        "--format",
        choices=("json", "jsonl", "csv"),
        default="json",
        help="Output format (default: json).",
    )
    parser.add_argument(
        "--out",
        type=str,
        default=None,
        help="Output file path. Writes to stdout when omitted.",
    )
    return parser


def _load_schema(schema_arg: str) -> object:
    if schema_arg == "-":
        raw = sys.stdin.read()
    else:
        path = Path(schema_arg)
        if not path.is_file():
            raise FileNotFoundError(f"Schema file not found: {schema_arg}")
        raw = path.read_text(encoding="utf-8")
    return json.loads(raw)


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.count < 1:
        parser.error("--count must be >= 1")

    try:
        schema = _load_schema(args.schema)
        records = generate_fixtures(schema, count=args.count, seed=args.seed)
        output = format_fixtures(records, args.format)
    except (FileNotFoundError, json.JSONDecodeError, SchemaError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.out is not None:
        out_path = Path(args.out)
        try:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(output, encoding="utf-8")
        except OSError as exc:
            print(f"error: failed to write output file '{args.out}': {exc}", file=sys.stderr)
            return 1
    else:
        sys.stdout.write(output)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
