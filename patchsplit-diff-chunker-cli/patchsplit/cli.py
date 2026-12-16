"""CLI entrypoint and manifest formatting for patchsplit."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Sequence, TextIO

from patchsplit import __version__
from patchsplit.chunker import DiffChunk, chunk_diffs
from patchsplit.filter import filter_diffs
from patchsplit.parser import parse_diff


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="patchsplit",
        description=(
            "Parse unified .patch / git diff streams, strip cache and glob-excluded "
            "paths, and split oversized diffs into ordered, apply-safe chunk files."
        ),
    )
    parser.add_argument(
        "input",
        nargs="?",
        default="-",
        help="Input diff/patch file path, or '-' to read from stdin (default: -).",
    )
    parser.add_argument(
        "--out-dir",
        default="patchsplit-out",
        help="Directory to write ordered chunk files (default: patchsplit-out).",
    )
    parser.add_argument(
        "--max-kb",
        type=float,
        default=512.0,
        help="Maximum size per chunk file in KiB (default: 512).",
    )
    parser.add_argument(
        "--exclude",
        action="append",
        default=[],
        metavar="GLOB",
        help="Glob pattern of paths to exclude (repeatable).",
    )
    parser.add_argument(
        "--no-default-excludes",
        action="store_true",
        help="Disable built-in cache/artifact exclusion globs.",
    )
    parser.add_argument(
        "--prefix",
        default="chunk-",
        help="Filename prefix for generated chunk files (default: chunk-).",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Manifest output format (default: text).",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def write_chunks(
    chunks: Sequence[DiffChunk],
    out_dir: Path,
    prefix: str = "chunk-",
) -> List[Dict[str, Any]]:
    """Write ordered chunk files to `out_dir` and return manifest records."""
    out_dir.mkdir(parents=True, exist_ok=True)
    width = max(4, len(str(len(chunks)))) if chunks else 4
    records: List[Dict[str, Any]] = []
    for chunk in chunks:
        filename = f"{prefix}{chunk.index:0{width}d}.patch"
        dest = out_dir / filename
        dest.write_text(chunk.content, encoding="utf-8")
        records.append(
            {
                "index": chunk.index,
                "filename": filename,
                "path": str(dest),
                "size_bytes": chunk.size_bytes,
                "size_kb": round(chunk.size_bytes / 1024.0, 2),
                "hunk_count": chunk.hunk_count,
                "oversized": chunk.oversized,
                "files": chunk.files,
            }
        )
    return records


def format_text_manifest(manifest: Dict[str, Any]) -> str:
    """Format manifest dictionary as human-readable text."""
    lines = [
        f"out_dir: {manifest['out_dir']}",
        f"max_kb: {manifest['max_kb']}",
        (
            f"files: {manifest['kept_files']} kept, "
            f"{len(manifest['excluded_files'])} excluded "
            f"({manifest['total_files_parsed']} parsed)"
        ),
        f"chunks: {manifest['chunk_count']} ({manifest['total_bytes']} bytes total)",
    ]
    for rec in manifest["chunks"]:
        flag = " [OVERSIZED]" if rec["oversized"] else ""
        lines.append(
            f"  {rec['filename']}: {rec['size_bytes']} B ({rec['size_kb']} KiB), "
            f"{len(rec['files'])} file(s), {rec['hunk_count']} hunk(s){flag}"
        )
    return "\n".join(lines) + "\n"


def run(
    argv: Optional[Sequence[str]] = None,
    stdin: Optional[TextIO] = None,
    stdout: Optional[TextIO] = None,
    stderr: Optional[TextIO] = None,
) -> int:
    """Run patchsplit CLI and return exit code."""
    in_stream = stdin if stdin is not None else sys.stdin
    out_stream = stdout if stdout is not None else sys.stdout
    err_stream = stderr if stderr is not None else sys.stderr

    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.max_kb <= 0:
        err_stream.write("patchsplit: error: --max-kb must be greater than 0\n")
        return 2

    if args.input == "-":
        diff_text = in_stream.read()
    else:
        input_path = Path(args.input)
        if not input_path.is_file():
            err_stream.write(f"patchsplit: error: input file not found: {args.input}\n")
            return 2
        diff_text = input_path.read_text(encoding="utf-8", errors="replace")

    parsed = parse_diff(diff_text)
    kept, excluded_paths = filter_diffs(
        parsed,
        exclude_globs=args.exclude,
        include_default_excludes=not args.no_default_excludes,
    )
    chunks = chunk_diffs(kept, max_kb=args.max_kb)

    out_dir = Path(args.out_dir)
    chunk_records = write_chunks(chunks, out_dir=out_dir, prefix=args.prefix)

    manifest: Dict[str, Any] = {
        "out_dir": str(out_dir),
        "max_kb": args.max_kb,
        "total_files_parsed": len(parsed),
        "excluded_files": excluded_paths,
        "kept_files": len(kept),
        "chunk_count": len(chunk_records),
        "total_bytes": sum(r["size_bytes"] for r in chunk_records),
        "chunks": chunk_records,
    }

    if args.format == "json":
        out_stream.write(json.dumps(manifest, indent=2) + "\n")
    else:
        out_stream.write(format_text_manifest(manifest))

    return 0


def main() -> int:
    return run()
