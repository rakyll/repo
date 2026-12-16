"""Command-line interface for datamask."""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from . import __version__
from .detector import PII_TYPES, normalize_pii_type
from .formats import SUPPORTED_FORMATS, detect_format, process_text
from .masker import MODES, MaskStats, Masker, Rule, parse_rule


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="datamask",
        description="Deterministically mask, hash, or redact PII in JSON, JSONL, and CSV files.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    parser.add_argument(
        "inputs",
        nargs="+",
        help="Input file path(s) to process, or '-' for stdin.",
    )
    parser.add_argument(
        "-m",
        "--mode",
        choices=MODES,
        default="mask",
        help="Default transformation mode for matched PII/fields (default: mask).",
    )
    parser.add_argument(
        "--seed",
        default="datamask-default-seed",
        help="Seed for deterministic hashing and masking.",
    )
    parser.add_argument(
        "-r",
        "--rule",
        action="append",
        default=[],
        metavar="SPEC",
        help=(
            "Masking rule (repeatable), e.g. 'col:ssn:redact', 'key:user.email:hash', "
            "'path:items.*.phone:mask', or 'phone:redact'."
        ),
    )
    parser.add_argument(
        "--detect",
        default=",".join(PII_TYPES),
        help="Comma-separated regex PII types to detect (default: email,phone,ipv4).",
    )
    parser.add_argument(
        "--no-detect",
        action="store_true",
        help="Disable regex PII auto-detection and apply only explicit --rule rules.",
    )
    parser.add_argument(
        "-f",
        "--format",
        choices=("auto",) + SUPPORTED_FORMATS,
        default="auto",
        help="Input/output format (default: auto-detect from extension).",
    )
    parser.add_argument(
        "-i",
        "--in-place",
        action="store_true",
        help="Overwrite input files in place.",
    )
    parser.add_argument(
        "-o",
        "--out",
        default=None,
        help="Output file path (single input) or output directory (multiple inputs).",
    )
    parser.add_argument(
        "--summary-out",
        default=None,
        help="Write the JSON summary report to this file path.",
    )
    parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="Suppress printing the JSON summary to stdout/stderr.",
    )
    return parser


def _atomic_write_text(target: Path, content: str) -> None:
    """Write text to target atomically via a temporary file in the same directory."""
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".datamask_", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        os.replace(tmp_name, target)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def _resolve_output_path(input_path: Path, out_arg: str, multi_input: bool) -> Path:
    out_path = Path(out_arg)
    if multi_input or out_arg.endswith(os.sep) or out_arg.endswith("/") or out_path.is_dir():
        out_path.mkdir(parents=True, exist_ok=True)
        return out_path / input_path.name
    out_path.parent.mkdir(parents=True, exist_ok=True)
    return out_path


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.in_place and args.out is not None:
        parser.error("--in-place and --out cannot be used together.")

    has_stdin = any(item == "-" for item in args.inputs)
    if has_stdin and args.in_place:
        parser.error("--in-place cannot be used with stdin ('-').")
    if has_stdin and len(args.inputs) > 1:
        parser.error("stdin ('-') can only be used as a single input.")

    multi_input = len(args.inputs) > 1
    if multi_input and not args.in_place and args.out is None:
        parser.error("Multiple input files require either --in-place or --out <directory>.")

    if multi_input and args.out is not None:
        out_check = Path(args.out)
        if out_check.exists() and not out_check.is_dir():
            parser.error("--out must be a directory when processing multiple input files.")

    try:
        rules: List[Rule] = [parse_rule(spec, default_mode=args.mode) for spec in args.rule]
        if args.no_detect:
            detect_types: Optional[Sequence[str]] = None
        else:
            raw_types = [t.strip() for t in args.detect.split(",") if t.strip()]
            detect_types = [normalize_pii_type(t) for t in raw_types] if raw_types else None
    except ValueError as exc:
        parser.error(str(exc))

    masker = Masker(
        mode=args.mode,
        seed=args.seed,
        rules=rules,
        detect_types=detect_types,
    )

    total_stats = MaskStats()
    file_reports: List[Dict[str, Any]] = []
    wrote_data_to_stdout = False

    for raw_input in args.inputs:
        if raw_input == "-":
            try:
                fmt = detect_format(None, explicit_format=args.format)
            except ValueError as exc:
                parser.error(str(exc))
            raw_text = sys.stdin.read()
            masked_text, file_stats = process_text(raw_text, fmt=fmt, masker=masker)
            total_stats.merge(file_stats)

            if args.out is not None:
                out_path = Path(args.out)
                _atomic_write_text(out_path, masked_text)
                out_label = str(out_path)
            else:
                sys.stdout.write(masked_text)
                wrote_data_to_stdout = True
                out_label = "stdout"

            file_reports.append(
                {
                    "input": "stdin",
                    "output": out_label,
                    "format": fmt,
                    "records_processed": file_stats.records_processed,
                    "redactions": file_stats.total_redactions,
                }
            )
            continue

        in_path = Path(raw_input)
        if not in_path.is_file():
            print(f"Error: input file not found: {raw_input}", file=sys.stderr)
            return 1

        try:
            fmt = detect_format(in_path, explicit_format=args.format)
            raw_text = in_path.read_text(encoding="utf-8")
            masked_text, file_stats = process_text(raw_text, fmt=fmt, masker=masker)
        except ValueError as exc:
            print(f"Error processing {raw_input}: {exc}", file=sys.stderr)
            return 1

        total_stats.merge(file_stats)

        if args.in_place:
            _atomic_write_text(in_path, masked_text)
            out_label = str(in_path)
        elif args.out is not None:
            out_path = _resolve_output_path(in_path, args.out, multi_input=multi_input)
            _atomic_write_text(out_path, masked_text)
            out_label = str(out_path)
        else:
            sys.stdout.write(masked_text)
            wrote_data_to_stdout = True
            out_label = "stdout"

        file_reports.append(
            {
                "input": str(in_path),
                "output": out_label,
                "format": fmt,
                "records_processed": file_stats.records_processed,
                "redactions": file_stats.total_redactions,
            }
        )

    summary = {
        "mode": args.mode,
        "seed": args.seed,
        "files_processed": len(file_reports),
        "records_processed": total_stats.records_processed,
        "total_redactions": total_stats.total_redactions,
        "redactions_by_type": total_stats.redactions_by_type,
        "redactions_by_rule": total_stats.redactions_by_rule,
        "files": file_reports,
    }
    summary_json = json.dumps(summary, indent=2, ensure_ascii=False) + "\n"

    if args.summary_out is not None:
        _atomic_write_text(Path(args.summary_out), summary_json)

    if not args.quiet:
        target_stream = sys.stderr if wrote_data_to_stdout else sys.stdout
        target_stream.write(summary_json)

    return 0
