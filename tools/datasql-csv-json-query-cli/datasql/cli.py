"""Command-line interface for DataSQL."""

from __future__ import annotations

import argparse
from pathlib import Path
import sqlite3
import sys
from typing import Sequence

from datasql import __version__
from datasql.formatter import SUPPORTED_FORMATS, format_result
from datasql.loader import TableSchema, load_tables, resolve_inputs
from datasql.query import QueryError, execute_readonly_query


def build_parser() -> argparse.ArgumentParser:
    """Construct the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="datasql",
        description=(
            "Load CSV, JSON, and JSONL files into in-memory SQLite tables "
            "for read-only SQL queries."
        ),
    )
    parser.add_argument(
        "files",
        nargs="*",
        help="Input CSV, JSON, or JSONL/NDJSON files (table alias derived from filename).",
    )
    parser.add_argument(
        "-t",
        "--table",
        action="append",
        default=[],
        metavar="ALIAS=PATH",
        help="Load a file under an explicit table alias (repeatable).",
    )
    parser.add_argument(
        "-q",
        "--query",
        help="Read-only SQL query to execute against loaded tables.",
    )
    parser.add_argument(
        "-f",
        "--format",
        choices=SUPPORTED_FORMATS,
        default="table",
        help="Output format (default: table).",
    )
    parser.add_argument(
        "-o",
        "--output",
        help="Write output to a file path instead of stdout.",
    )
    parser.add_argument(
        "--schema",
        action="store_true",
        help="Print inferred table schemas and exit (if --query is omitted).",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def _format_schemas(schemas: Sequence[TableSchema]) -> str:
    lines: list[str] = []
    for schema in schemas:
        lines.append(f"Table: {schema.alias} ({schema.row_count} rows) <- {schema.source_path}")
        for col in schema.columns:
            lines.append(f"  - {col.name}: {col.sql_type}")
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    """Run the datasql CLI and return an exit status code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.query and not args.schema:
        parser.error("Either --query/-q or --schema must be provided.")

    conn: sqlite3.Connection | None = None
    try:
        sources = resolve_inputs(args.files, args.table)
        conn = sqlite3.connect(":memory:")
        schemas = load_tables(conn, sources)

        if args.schema and not args.query:
            rendered = _format_schemas(schemas)
        else:
            result = execute_readonly_query(conn, args.query)
            rendered = format_result(result, args.format)

        if args.output:
            Path(args.output).write_text(rendered, encoding="utf-8")
        else:
            sys.stdout.write(rendered)
        return 0
    except (FileNotFoundError, ValueError, QueryError, sqlite3.Error, OSError) as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1
    finally:
        if conn is not None:
            conn.close()


if __name__ == "__main__":
    sys.exit(main())
