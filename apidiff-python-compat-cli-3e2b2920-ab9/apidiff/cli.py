"""Command-line interface for apidiff."""

from __future__ import annotations

import argparse
import os
import sys
from typing import List, Optional

from apidiff import __version__
from apidiff.diff import compare_packages
from apidiff.extractor import extract_package_from_dir
from apidiff.formatter import format_report
from apidiff.git_loader import GitError, extract_package_from_git_ref, is_git_ref
from apidiff.model import PackageAPI


def _load_target(
    target: str,
    *,
    force_git: bool,
    repo: str,
    subpath: Optional[str],
    include_private: bool,
) -> PackageAPI:
    if not force_git and os.path.exists(target):
        return extract_package_from_dir(target, include_private=include_private)

    if force_git or is_git_ref(target, repo=repo):
        return extract_package_from_git_ref(
            target,
            repo=repo,
            subpath=subpath,
            include_private=include_private,
        )

    raise FileNotFoundError(f"Target is neither an existing path nor a valid git ref: {target}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="apidiff",
        description="Compare two Python package trees or git refs for breaking public API changes.",
    )
    parser.add_argument(
        "old",
        help="Old package directory, .py file, or git ref (supports ref:subpath).",
    )
    parser.add_argument(
        "new",
        help="New package directory, .py file, or git ref (supports ref:subpath).",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json", "markdown"),
        default="text",
        help="Output format (default: text).",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 1 if breaking API changes are detected, 0 otherwise.",
    )
    parser.add_argument(
        "--git",
        action="store_true",
        help="Force interpreting old/new arguments as git refs.",
    )
    parser.add_argument(
        "--repo",
        default=".",
        help="Git repository path when comparing git refs (default: current directory).",
    )
    parser.add_argument(
        "--path",
        dest="subpath",
        default=None,
        help="Optional package subdirectory within git refs.",
    )
    parser.add_argument(
        "--include-private",
        action="store_true",
        help="Include private (_prefixed) symbols and modules.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        old_pkg = _load_target(
            args.old,
            force_git=args.git,
            repo=args.repo,
            subpath=args.subpath,
            include_private=args.include_private,
        )
        new_pkg = _load_target(
            args.new,
            force_git=args.git,
            repo=args.repo,
            subpath=args.subpath,
            include_private=args.include_private,
        )
    except (FileNotFoundError, ValueError, GitError, SyntaxError) as exc:
        print(f"apidiff error: {exc}", file=sys.stderr)
        return 2

    report = compare_packages(old_pkg, new_pkg)
    print(format_report(report, args.format))

    if args.strict and report.has_breaking_changes:
        return 1
    return 0
