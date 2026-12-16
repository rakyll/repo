"""Command-line interface for PlanCost Budget Estimator."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from . import (
    EXIT_BUDGET_OVERRUN,
    EXIT_ERROR,
    EXIT_MISSING_SKU,
    EXIT_MISSING_SKU_AND_OVERRUN,
    EXIT_OK,
    __version__,
)
from .catalog import CatalogError, load_catalog
from .estimator import compare_estimates, estimate_costs
from .models import EstimateResult
from .parser import ParseError, load_takeoffs
from .reporters import format_comparison, format_estimate


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="plancost",
        description="Estimate 2D house layout takeoff & room area costs against a JSON unit-cost catalog.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    subparsers = parser.add_subparsers(dest="command", required=True)

    # estimate subcommand
    est = subparsers.add_parser(
        "estimate",
        help="Price takeoff/BOM and/or floorplan room JSON inputs against a unit-cost catalog.",
    )
    est.add_argument(
        "inputs",
        nargs="*",
        help="Input JSON file(s) (planbom takeoff, floorplan room areas, or direct takeoff).",
    )
    est.add_argument(
        "-i",
        "--input",
        dest="extra_inputs",
        action="append",
        default=[],
        help="Additional input JSON file (can be repeated).",
    )
    est.add_argument(
        "-c",
        "--catalog",
        required=True,
        help="Path to JSON unit-cost catalog.",
    )
    est.add_argument(
        "-f",
        "--format",
        choices=("json", "csv", "markdown", "md"),
        default="json",
        help="Output format (default: json).",
    )
    est.add_argument(
        "--csv-view",
        choices=("all", "items", "rooms"),
        default="all",
        help="CSV breakdown view when --format csv is used (default: all).",
    )
    est.add_argument(
        "-o",
        "--output",
        help="Write output to file instead of stdout.",
    )
    est.add_argument(
        "-b",
        "--budget",
        type=float,
        default=None,
        help="Maximum budget threshold; exits with code 2 on overrun.",
    )
    est.add_argument(
        "--tax-rate",
        type=float,
        default=None,
        help="Override catalog tax rate (e.g., 0.08 for 8%%).",
    )
    est.add_argument(
        "--contingency",
        type=float,
        default=None,
        help="Override catalog contingency rate (e.g., 0.10 for 10%%).",
    )
    est.add_argument(
        "--waste-factor",
        type=float,
        default=None,
        help="Override waste factor for all items (e.g., 0.10 for 10%%).",
    )
    est.add_argument(
        "--default-room-sku",
        default=None,
        help="Fallback catalog SKU for rooms with area but no explicit SKU.",
    )
    est.add_argument(
        "--allow-missing-skus",
        action="store_true",
        help="Do not fail with exit code 3 when catalog SKUs are missing.",
    )

    # compare / diff subcommand
    cmp_parser = subparsers.add_parser(
        "compare",
        aliases=["diff"],
        help="Compare two layout quotes (or two takeoff files with --catalog) for cost deltas.",
    )
    cmp_parser.add_argument("quote_a", help="Path to first quote JSON or takeoff JSON.")
    cmp_parser.add_argument("quote_b", help="Path to second quote JSON or takeoff JSON.")
    cmp_parser.add_argument(
        "-c",
        "--catalog",
        default=None,
        help="Unit-cost catalog JSON (required if inputs are raw takeoffs rather than quote JSONs).",
    )
    cmp_parser.add_argument("--label-a", default=None, help="Display label for Quote A.")
    cmp_parser.add_argument("--label-b", default=None, help="Display label for Quote B.")
    cmp_parser.add_argument(
        "-f",
        "--format",
        choices=("json", "csv", "markdown", "md"),
        default="json",
        help="Output format (default: json).",
    )
    cmp_parser.add_argument(
        "-o",
        "--output",
        help="Write output to file instead of stdout.",
    )
    cmp_parser.add_argument("--tax-rate", type=float, default=None)
    cmp_parser.add_argument("--contingency", type=float, default=None)
    cmp_parser.add_argument("--waste-factor", type=float, default=None)
    cmp_parser.add_argument("--default-room-sku", default=None)

    return parser


def _write_output(content: str, output_path: str | None) -> None:
    if output_path:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(content, encoding="utf-8")
    else:
        sys.stdout.write(content)


def _run_estimate(args: argparse.Namespace) -> int:
    input_paths = [*args.inputs, *args.extra_inputs]
    if not input_paths:
        sys.stderr.write("error: at least one input JSON file is required\n")
        return EXIT_ERROR

    try:
        catalog = load_catalog(args.catalog)
        default_room_sku = (
            args.default_room_sku
            if args.default_room_sku is not None
            else catalog.default_room_sku
        )
        doc = load_takeoffs(input_paths, default_room_sku=default_room_sku)
        result = estimate_costs(
            doc,
            catalog,
            budget=args.budget,
            tax_rate_override=args.tax_rate,
            contingency_override=args.contingency,
            waste_factor_override=args.waste_factor,
        )
        rendered = format_estimate(result, args.format, csv_view=args.csv_view)
        _write_output(rendered, args.output)
    except (CatalogError, ParseError, ValueError, OSError) as exc:
        sys.stderr.write(f"error: {exc}\n")
        return EXIT_ERROR

    has_missing = bool(result.missing_skus) and not args.allow_missing_skus
    has_overrun = result.budget_overrun

    if has_missing and has_overrun:
        return EXIT_MISSING_SKU_AND_OVERRUN
    if has_missing:
        return EXIT_MISSING_SKU
    if has_overrun:
        return EXIT_BUDGET_OVERRUN
    return EXIT_OK


def _load_quote_or_takeoff(
    path_str: str,
    args: argparse.Namespace,
) -> EstimateResult:
    path = Path(path_str)
    if not path.exists():
        raise ParseError(f"File not found: {path}")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ParseError(f"Failed to read JSON from {path}: {exc}") from exc

    if isinstance(raw, dict) and "summary" in raw and "line_items" in raw:
        return EstimateResult.from_dict(raw)

    if not args.catalog:
        raise ParseError(
            f"'{path}' is a takeoff input rather than a quote JSON; --catalog is required"
        )

    catalog = load_catalog(args.catalog)
    default_room_sku = (
        args.default_room_sku
        if args.default_room_sku is not None
        else catalog.default_room_sku
    )
    doc = load_takeoffs([path], default_room_sku=default_room_sku)
    return estimate_costs(
        doc,
        catalog,
        tax_rate_override=args.tax_rate,
        contingency_override=args.contingency,
        waste_factor_override=args.waste_factor,
    )


def _run_compare(args: argparse.Namespace) -> int:
    try:
        quote_a = _load_quote_or_takeoff(args.quote_a, args)
        quote_b = _load_quote_or_takeoff(args.quote_b, args)
        label_a = args.label_a or Path(args.quote_a).stem
        label_b = args.label_b or Path(args.quote_b).stem
        comp = compare_estimates(quote_a, quote_b, label_a=label_a, label_b=label_b)
        rendered = format_comparison(comp, args.format)
        _write_output(rendered, args.output)
    except (CatalogError, ParseError, ValueError, OSError) as exc:
        sys.stderr.write(f"error: {exc}\n")
        return EXIT_ERROR

    return EXIT_OK


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command == "estimate":
        return _run_estimate(args)
    if args.command in ("compare", "diff"):
        return _run_compare(args)
    parser.print_help()
    return EXIT_ERROR
