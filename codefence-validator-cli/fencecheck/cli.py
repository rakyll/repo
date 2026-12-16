"""Command-line interface for fencecheck."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import fnmatch
import json
import os
from pathlib import Path, PurePosixPath
import sys
from typing import Sequence

from fencecheck import __version__
from fencecheck.parser import parse_fenced_blocks
from fencecheck.validators import Diagnostic, canonical_lang, validate_block

MARKDOWN_EXTENSIONS = {".md", ".markdown"}


@dataclass
class CheckResult:
    """Aggregated validation results across checked Markdown files."""

    files_checked: int
    blocks_checked: int
    diagnostics: list[Diagnostic]
    errors: list[str]

    @property
    def exit_code(self) -> int:
        return 1 if (self.diagnostics or self.errors) else 0


def _normalize_langs(raw_langs: Sequence[str] | None) -> set[str] | None:
    if not raw_langs:
        return None
    selected: set[str] = set()
    for item in raw_langs:
        for part in item.split(","):
            token = part.strip().lower()
            if not token:
                continue
            canon = canonical_lang(token)
            selected.add(canon if canon is not None else token)
    return selected or None


def _is_ignored(path: Path, ignore_patterns: Sequence[str], cwd: Path) -> bool:
    if not ignore_patterns:
        return False
    posix_path = PurePosixPath(path.as_posix())
    try:
        rel_posix = PurePosixPath(path.resolve().relative_to(cwd.resolve()).as_posix())
    except ValueError:
        rel_posix = posix_path

    candidates = {
        path.as_posix(),
        rel_posix.as_posix(),
        path.name,
    }
    for pattern in ignore_patterns:
        for candidate in candidates:
            if fnmatch.fnmatch(candidate, pattern):
                return True
        if rel_posix.match(pattern) or posix_path.match(pattern):
            return True
    return False


def discover_markdown_files(
    paths: Sequence[str],
    ignore_patterns: Sequence[str] = (),
    cwd: Path | None = None,
) -> tuple[list[Path], list[str]]:
    """Resolve input paths to a sorted list of Markdown files plus any path errors."""
    base_cwd = cwd or Path.cwd()
    discovered: list[Path] = []
    seen: set[Path] = set()
    errors: list[str] = []

    for raw_path in paths:
        target = Path(raw_path)
        if not target.exists():
            errors.append(f"{raw_path}: path does not exist")
            continue

        if target.is_file():
            resolved = target.resolve()
            if not _is_ignored(target, ignore_patterns, base_cwd) and resolved not in seen:
                seen.add(resolved)
                discovered.append(target)
            continue

        if target.is_dir():
            for root, dirs, files in os.walk(target):
                dirs[:] = sorted(d for d in dirs if d != ".git")
                root_path = Path(root)
                for fname in sorted(files):
                    fpath = root_path / fname
                    if fpath.suffix.lower() not in MARKDOWN_EXTENSIONS:
                        continue
                    if _is_ignored(fpath, ignore_patterns, base_cwd):
                        continue
                    resolved = fpath.resolve()
                    if resolved not in seen:
                        seen.add(resolved)
                        discovered.append(fpath)

    discovered.sort(key=lambda p: p.as_posix())
    return discovered, errors


def check_paths(
    paths: Sequence[str],
    langs: Sequence[str] | None = None,
    ignore_patterns: Sequence[str] = (),
    cwd: Path | None = None,
) -> CheckResult:
    """Discover Markdown files and validate matching fenced code blocks."""
    selected_langs = _normalize_langs(langs)
    files, errors = discover_markdown_files(paths, ignore_patterns=ignore_patterns, cwd=cwd)

    diagnostics: list[Diagnostic] = []
    blocks_checked = 0
    files_checked = 0

    for fpath in files:
        try:
            text = fpath.read_text(encoding="utf-8")
        except OSError as exc:
            errors.append(f"{fpath.as_posix()}: {exc}")
            continue

        files_checked += 1
        blocks = parse_fenced_blocks(text, file_path=fpath.as_posix())
        for block in blocks:
            canon = canonical_lang(block.lang)
            if canon is None:
                continue
            if selected_langs is not None and canon not in selected_langs:
                continue
            blocks_checked += 1
            diagnostics.extend(validate_block(block))

    return CheckResult(
        files_checked=files_checked,
        blocks_checked=blocks_checked,
        diagnostics=diagnostics,
        errors=errors,
    )


def format_result(result: CheckResult, output_format: str) -> str:
    """Format CheckResult as text or JSON."""
    if output_format == "json":
        payload = {
            "files_checked": result.files_checked,
            "blocks_checked": result.blocks_checked,
            "error_count": len(result.diagnostics) + len(result.errors),
            "diagnostics": [d.to_dict() for d in result.diagnostics],
            "errors": result.errors,
        }
        return json.dumps(payload, indent=2)

    lines: list[str] = []
    for err in result.errors:
        lines.append(f"error: {err}")
    for diag in result.diagnostics:
        lines.append(diag.format_text())
    lines.append(
        f"Checked {result.files_checked} file(s), {result.blocks_checked} block(s), "
        f"{len(result.diagnostics)} diagnostic(s), {len(result.errors)} error(s)."
    )
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    """Construct the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="fencecheck",
        description="Validate fenced code blocks in Markdown files using Python stdlib.",
    )
    parser.add_argument(
        "paths",
        nargs="*",
        default=["."],
        help="Markdown files or directories to scan (default: current directory).",
    )
    parser.add_argument(
        "--lang",
        action="append",
        dest="langs",
        metavar="LANG",
        help="Filter by language (e.g., python, py, json, ini, cfg). Repeatable or comma-separated.",
    )
    parser.add_argument(
        "--ignore",
        action="append",
        default=[],
        dest="ignore_patterns",
        metavar="GLOB",
        help="Glob pattern for files/paths to ignore. Repeatable.",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format (default: text).",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point returning exit code 0 on pass or 1 on failure/error."""
    parser = build_parser()
    args = parser.parse_args(argv)

    result = check_paths(
        paths=args.paths,
        langs=args.langs,
        ignore_patterns=args.ignore_patterns,
    )
    print(format_result(result, args.format))
    return result.exit_code
