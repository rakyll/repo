"""Draft Keep a Changelog release notes from git commit logs."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from releasecheck.changelog import STANDARD_SECTIONS
from releasecheck.semver import SemVer

CONVENTIONAL_RE = re.compile(
    r"^(?P<type>[a-zA-Z]+)(?:\((?P<scope>[^)]+)\))?(?P<breaking>!)?:\s*(?P<desc>.+)$"
)

TYPE_TO_SECTION: dict[str, str] = {
    "feat": "Added",
    "feature": "Added",
    "add": "Added",
    "fix": "Fixed",
    "bugfix": "Fixed",
    "hotfix": "Fixed",
    "deprecate": "Deprecated",
    "deprecated": "Deprecated",
    "remove": "Removed",
    "removed": "Removed",
    "drop": "Removed",
    "security": "Security",
    "sec": "Security",
    "changed": "Changed",
    "change": "Changed",
    "refactor": "Changed",
    "perf": "Changed",
    "docs": "Changed",
    "style": "Changed",
    "test": "Changed",
    "build": "Changed",
    "ci": "Changed",
    "chore": "Changed",
}


@dataclass
class DraftResult:
    """Structured release notes draft."""

    version: str
    release_date: str | None
    commit_range: str
    commit_count: int
    sections: dict[str, list[str]]

    def to_markdown(self) -> str:
        if self.version.lower() == "unreleased":
            header = "## [Unreleased]"
        else:
            date_part = self.release_date or date.today().isoformat()
            header = f"## [{self.version}] - {date_part}"

        lines = [header]
        for section in STANDARD_SECTIONS:
            entries = self.sections.get(section, [])
            if not entries:
                continue
            lines.append("")
            lines.append(f"### {section}")
            for entry in entries:
                lines.append(f"- {entry}")
        return "\n".join(lines) + "\n"

    def to_dict(self) -> dict[str, object]:
        return {
            "version": self.version,
            "release_date": self.release_date,
            "commit_range": self.commit_range,
            "commit_count": self.commit_count,
            "sections": {k: v for k, v in self.sections.items() if v},
            "markdown": self.to_markdown(),
        }


def classify_commit(subject: str) -> tuple[str, str]:
    """Map a commit subject line to (Keep a Changelog section, formatted entry)."""
    cleaned = subject.strip()
    match = CONVENTIONAL_RE.match(cleaned)
    if not match:
        return "Changed", cleaned

    ctype = match.group("type").lower()
    scope = match.group("scope")
    breaking = bool(match.group("breaking"))
    desc = match.group("desc").strip()

    section = TYPE_TO_SECTION.get(ctype, "Changed")
    if breaking and section not in ("Removed", "Deprecated"):
        section = "Changed"

    prefix = f"**{scope}:** " if scope else ""
    if breaking:
        prefix = f"**BREAKING** {prefix}"
    return section, f"{prefix}{desc}"


def _latest_semver_tag(repo_path: Path) -> str | None:
    proc = subprocess.run(
        ["git", "-C", str(repo_path), "tag", "--list"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return None
    parsed: list[tuple[SemVer, str]] = []
    for raw in proc.stdout.splitlines():
        tag = raw.strip()
        if not tag:
            continue
        try:
            parsed.append((SemVer.parse(tag), tag))
        except ValueError:
            continue
    if not parsed:
        return None
    parsed.sort(key=lambda item: item[0], reverse=True)
    return parsed[0][1]


def read_commits_from_git(
    repo_path: Path,
    *,
    since: str | None = None,
    until: str = "HEAD",
) -> tuple[list[str], str]:
    """Read commit subjects from git log."""
    effective_since = since if since is not None else _latest_semver_tag(repo_path)
    rev_range = f"{effective_since}..{until}" if effective_since else until

    proc = subprocess.run(
        ["git", "-C", str(repo_path), "log", "--no-merges", "--format=%s", rev_range],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"git log failed for range {rev_range}")

    commits = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    return commits, rev_range


def draft_release_notes(
    commits: list[str],
    *,
    version: str = "Unreleased",
    release_date: str | None = None,
    commit_range: str = "HEAD",
) -> DraftResult:
    """Build categorized Keep a Changelog release notes from commit subjects."""
    sections: dict[str, list[str]] = {name: [] for name in STANDARD_SECTIONS}
    for subject in commits:
        if not subject.strip():
            continue
        section, entry = classify_commit(subject)
        sections[section].append(entry)

    effective_date = None
    if version.lower() != "unreleased":
        effective_date = release_date or date.today().isoformat()

    return DraftResult(
        version=version,
        release_date=effective_date,
        commit_range=commit_range,
        commit_count=len([c for c in commits if c.strip()]),
        sections=sections,
    )
