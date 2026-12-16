"""Command-line interface for releasecheck."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from releasecheck import __version__
from releasecheck.changelog import (
    Issue,
    ValidationResult,
    read_git_tags,
    read_pyproject_version,
    validate_changelog,
)
from releasecheck.draft import draft_release_notes, read_commits_from_git


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="releasecheck",
        description=(
            "Validate CHANGELOG.md (Keep a Changelog, SemVer ordering, duplicate/empty "
            "sections, pyproject.toml/git tag parity) and draft release notes from commit logs."
        ),
    )
    parser.add_argument(
        "--changelog",
        default="CHANGELOG.md",
        help="Path to CHANGELOG.md (default: CHANGELOG.md).",
    )
    parser.add_argument(
        "--pyproject",
        default="pyproject.toml",
        help="Path to pyproject.toml for version parity (default: pyproject.toml).",
    )
    parser.add_argument(
        "--repo",
        default=".",
        help="Path to git repository root (default: .).",
    )
    parser.add_argument(
        "--tags",
        default=None,
        help="Comma-separated git tags override (skips running git tag).",
    )
    parser.add_argument(
        "--no-git",
        action="store_true",
        help="Skip git tag parity check.",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format: text or json (default: text).",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Treat warnings as errors (exit 1 on any warning or error).",
    )
    parser.add_argument(
        "--draft",
        action="store_true",
        help="Draft Keep a Changelog release notes from commit logs.",
    )
    parser.add_argument(
        "--since",
        default=None,
        help="Start git ref for --draft (default: latest SemVer tag).",
    )
    parser.add_argument(
        "--until",
        default="HEAD",
        help="End git ref for --draft (default: HEAD).",
    )
    parser.add_argument(
        "--commits-file",
        default=None,
        help="Read commit subjects from a file instead of git log (for --draft).",
    )
    parser.add_argument(
        "--draft-version",
        default=None,
        help="Version header for --draft (defaults to pyproject.toml version or Unreleased).",
    )
    parser.add_argument(
        "--draft-date",
        default=None,
        help="Release date (YYYY-MM-DD) for --draft.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def format_validation_text(result: ValidationResult) -> str:
    lines: list[str] = []
    status = "PASS" if result.exit_code() == 0 else "FAIL"
    lines.append(f"releasecheck: {status} ({result.changelog_path})")
    lines.append(
        f"  releases={result.releases_count} "
        f"latest_changelog={result.latest_changelog_version or '-'} "
        f"pyproject={result.pyproject_version or '-'} "
        f"latest_tag={result.latest_git_tag or '-'}"
    )
    if result.issues:
        for issue in result.issues:
            loc = f"line {issue.line}: " if issue.line is not None else ""
            lines.append(
                f"  [{issue.severity.upper()}] {issue.code}: {loc}{issue.message}"
            )
    else:
        lines.append("  No issues found.")
    return "\n".join(lines) + "\n"


def _run_draft(args: argparse.Namespace) -> int:
    repo_path = Path(args.repo)
    pyproject_path = Path(args.pyproject)

    version = args.draft_version
    if not version:
        py_ver, _ = read_pyproject_version(pyproject_path)
        version = py_ver or "Unreleased"

    try:
        if args.commits_file:
            commits_path = Path(args.commits_file)
            if not commits_path.exists():
                raise FileNotFoundError(f"Commits file not found: {commits_path}")
            commits = [
                line.strip()
                for line in commits_path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            commit_range = str(commits_path)
        else:
            commits, commit_range = read_commits_from_git(
                repo_path,
                since=args.since,
                until=args.until,
            )
    except (OSError, RuntimeError) as exc:
        if args.format == "json":
            sys.stdout.write(json.dumps({"error": str(exc)}, indent=2) + "\n")
        else:
            sys.stderr.write(f"releasecheck: error: {exc}\n")
        return 1

    draft = draft_release_notes(
        commits,
        version=version,
        release_date=args.draft_date,
        commit_range=commit_range,
    )
    if args.format == "json":
        sys.stdout.write(json.dumps(draft.to_dict(), indent=2) + "\n")
    else:
        sys.stdout.write(draft.to_markdown())
    return 0


def _run_validate(args: argparse.Namespace) -> int:
    changelog_path = Path(args.changelog)
    pyproject_path = Path(args.pyproject)
    repo_path = Path(args.repo)

    extra_issues: list[Issue] = []
    if not changelog_path.exists():
        result = ValidationResult(
            changelog_path=str(changelog_path),
            valid=False,
            strict=args.strict,
            issues=[
                Issue(
                    severity="error",
                    code="missing_changelog",
                    message=f"Changelog file not found: {changelog_path}",
                )
            ],
            latest_changelog_version=None,
            pyproject_version=None,
            latest_git_tag=None,
            releases_count=0,
        )
        if args.format == "json":
            sys.stdout.write(json.dumps(result.to_dict(), indent=2) + "\n")
        else:
            sys.stdout.write(format_validation_text(result))
        return 1

    changelog_text = changelog_path.read_text(encoding="utf-8")
    pyproject_version, py_issue = read_pyproject_version(pyproject_path)
    if py_issue is not None:
        extra_issues.append(py_issue)

    check_git_tags = not args.no_git
    git_tags: list[str] = []
    if check_git_tags:
        if args.tags is not None:
            git_tags = [t.strip() for t in args.tags.split(",") if t.strip()]
        else:
            git_tags, git_issue = read_git_tags(repo_path)
            if git_issue is not None:
                extra_issues.append(git_issue)

    result = validate_changelog(
        changelog_text,
        changelog_path=str(changelog_path),
        pyproject_version=pyproject_version,
        git_tags=git_tags,
        check_git_tags=check_git_tags,
        strict=args.strict,
        extra_issues=extra_issues,
    )

    if args.format == "json":
        sys.stdout.write(json.dumps(result.to_dict(), indent=2) + "\n")
    else:
        sys.stdout.write(format_validation_text(result))
    return result.exit_code()


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.draft:
        return _run_draft(args)
    return _run_validate(args)
