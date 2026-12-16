"""Keep a Changelog parser and validator."""

from __future__ import annotations

import re
import subprocess
import tomllib
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Literal

from releasecheck.semver import SemVer

STANDARD_SECTIONS = (
    "Added",
    "Changed",
    "Deprecated",
    "Removed",
    "Fixed",
    "Security",
)

VERSION_HEADING_RE = re.compile(
    r"^##\s+\[(?P<label>[^\]]+)\]"
    r"(?:\s+-\s+(?P<date>\d{4}-\d{2}-\d{2}))?"
    r"(?:\s+\[(?P<yanked>YANKED)\])?"
    r"\s*$"
)
SUBSECTION_HEADING_RE = re.compile(r"^###\s+(?P<name>.+?)\s*$")
LINK_REF_RE = re.compile(r"^\[[^\]]+\]:\s+\S+")


@dataclass
class Issue:
    """A validation finding."""

    severity: Literal["error", "warning"]
    code: str
    message: str
    line: int | None = None

    def to_dict(self) -> dict[str, object]:
        data: dict[str, object] = {
            "severity": self.severity,
            "code": self.code,
            "message": self.message,
        }
        if self.line is not None:
            data["line"] = self.line
        return data


@dataclass
class SubSection:
    """A ### category section inside a release."""

    name: str
    line: int
    entries: list[str] = field(default_factory=list)


@dataclass
class ReleaseSection:
    """A ## [version] or ## [Unreleased] section."""

    label: str
    line: int
    is_unreleased: bool
    semver: SemVer | None = None
    release_date: str | None = None
    yanked: bool = False
    subsections: list[SubSection] = field(default_factory=list)
    loose_entries: list[str] = field(default_factory=list)


@dataclass
class ValidationResult:
    """Aggregated validation output."""

    changelog_path: str
    valid: bool
    strict: bool
    issues: list[Issue]
    latest_changelog_version: str | None
    pyproject_version: str | None
    latest_git_tag: str | None
    releases_count: int

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "error"]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "warning"]

    def exit_code(self) -> int:
        if self.errors:
            return 1
        if self.strict and self.warnings:
            return 1
        return 0

    def to_dict(self) -> dict[str, object]:
        return {
            "valid": self.exit_code() == 0,
            "strict": self.strict,
            "changelog_path": self.changelog_path,
            "releases_count": self.releases_count,
            "latest_changelog_version": self.latest_changelog_version,
            "pyproject_version": self.pyproject_version,
            "latest_git_tag": self.latest_git_tag,
            "error_count": len(self.errors),
            "warning_count": len(self.warnings),
            "issues": [i.to_dict() for i in self.issues],
        }


def read_pyproject_version(pyproject_path: Path) -> tuple[str | None, Issue | None]:
    """Extract version from pyproject.toml if present."""
    if not pyproject_path.exists():
        return None, None
    try:
        data = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        return None, Issue(
            severity="error",
            code="pyproject_parse_error",
            message=f"Failed to parse {pyproject_path}: {exc}",
        )

    project = data.get("project")
    if isinstance(project, dict) and isinstance(project.get("version"), str):
        return project["version"].strip(), None

    poetry = data.get("tool", {}).get("poetry") if isinstance(data.get("tool"), dict) else None
    if isinstance(poetry, dict) and isinstance(poetry.get("version"), str):
        return poetry["version"].strip(), None

    return None, Issue(
        severity="warning",
        code="pyproject_missing_version",
        message=f"No static version found in {pyproject_path}.",
    )


def read_git_tags(repo_path: Path) -> tuple[list[str], Issue | None]:
    """Read git tags from repo_path."""
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo_path), "tag", "--list"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as exc:
        return [], Issue(
            severity="warning",
            code="git_unavailable",
            message=f"Unable to run git for tag parity check: {exc}",
        )

    if proc.returncode != 0:
        return [], Issue(
            severity="warning",
            code="git_not_repo",
            message=f"Git tag lookup skipped ({proc.stderr.strip() or 'not a git repository'}).",
        )

    tags = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    return tags, None


def validate_changelog(
    changelog_text: str,
    *,
    changelog_path: str = "CHANGELOG.md",
    pyproject_version: str | None = None,
    git_tags: list[str] | None = None,
    check_git_tags: bool = True,
    strict: bool = False,
    extra_issues: list[Issue] | None = None,
) -> ValidationResult:
    """Validate CHANGELOG.md content against Keep a Changelog, SemVer, and parity rules."""
    issues: list[Issue] = list(extra_issues or [])
    lines = changelog_text.splitlines()

    if not lines or not changelog_text.strip():
        issues.append(
            Issue(
                severity="error",
                code="empty_changelog",
                message="CHANGELOG.md is empty.",
                line=1,
            )
        )
        return ValidationResult(
            changelog_path=changelog_path,
            valid=False,
            strict=strict,
            issues=issues,
            latest_changelog_version=None,
            pyproject_version=pyproject_version,
            latest_git_tag=None,
            releases_count=0,
        )

    # Check top-level H1 heading.
    has_h1 = False
    for idx, raw_line in enumerate(lines, start=1):
        stripped = raw_line.strip()
        if not stripped:
            continue
        if stripped.startswith("# "):
            has_h1 = True
            if stripped.lower() != "# changelog":
                issues.append(
                    Issue(
                        severity="warning",
                        code="nonstandard_title",
                        message=f"Expected top-level '# Changelog' heading, found {stripped!r}.",
                        line=idx,
                    )
                )
            break
        if stripped.startswith("## "):
            break

    if not has_h1:
        issues.append(
            Issue(
                severity="error",
                code="missing_title",
                message="Missing top-level '# Changelog' heading.",
                line=1,
            )
        )

    releases: list[ReleaseSection] = []
    current_release: ReleaseSection | None = None
    current_sub: SubSection | None = None

    for idx, raw_line in enumerate(lines, start=1):
        stripped = raw_line.strip()
        if not stripped or LINK_REF_RE.match(stripped):
            continue

        if stripped.startswith("## "):
            current_sub = None
            match = VERSION_HEADING_RE.match(stripped)
            if not match:
                issues.append(
                    Issue(
                        severity="error",
                        code="malformed_version_heading",
                        message=(
                            f"Malformed version heading {stripped!r}; expected "
                            "'## [Unreleased]' or '## [X.Y.Z] - YYYY-MM-DD'."
                        ),
                        line=idx,
                    )
                )
                current_release = None
                continue

            label = match.group("label").strip()
            date_str = match.group("date")
            yanked = bool(match.group("yanked"))
            is_unreleased = label.lower() == "unreleased"

            parsed_sv: SemVer | None = None
            if is_unreleased:
                if date_str is not None:
                    issues.append(
                        Issue(
                            severity="warning",
                            code="unreleased_has_date",
                            message="[Unreleased] section should not have a release date.",
                            line=idx,
                        )
                    )
            else:
                try:
                    parsed_sv = SemVer.parse(label)
                except ValueError:
                    issues.append(
                        Issue(
                            severity="error",
                            code="invalid_semver",
                            message=f"Version {label!r} is not valid SemVer 2.0.0.",
                            line=idx,
                        )
                    )
                if date_str is None:
                    issues.append(
                        Issue(
                            severity="error",
                            code="missing_release_date",
                            message=f"Release [{label}] is missing ' - YYYY-MM-DD' date.",
                            line=idx,
                        )
                    )
                else:
                    try:
                        date.fromisoformat(date_str)
                    except ValueError:
                        issues.append(
                            Issue(
                                severity="error",
                                code="invalid_release_date",
                                message=f"Release [{label}] has invalid ISO date {date_str!r}.",
                                line=idx,
                            )
                        )

            current_release = ReleaseSection(
                label=label,
                line=idx,
                is_unreleased=is_unreleased,
                semver=parsed_sv,
                release_date=date_str,
                yanked=yanked,
            )
            releases.append(current_release)
            continue

        if stripped.startswith("### "):
            sub_match = SUBSECTION_HEADING_RE.match(stripped)
            sub_name = sub_match.group("name") if sub_match else stripped[4:].strip()
            if current_release is None:
                issues.append(
                    Issue(
                        severity="error",
                        code="orphan_subsection",
                        message=f"Subsection '### {sub_name}' appears outside any version section.",
                        line=idx,
                    )
                )
                continue

            if sub_name not in STANDARD_SECTIONS:
                issues.append(
                    Issue(
                        severity="warning",
                        code="nonstandard_section",
                        message=(
                            f"Non-standard Keep a Changelog section '### {sub_name}' "
                            f"in [{current_release.label}]."
                        ),
                        line=idx,
                    )
                )

            current_sub = SubSection(name=sub_name, line=idx)
            current_release.subsections.append(current_sub)
            continue

        # Regular content line inside a release/subsection
        if current_release is not None:
            if current_sub is not None:
                current_sub.entries.append(stripped)
            else:
                current_release.loose_entries.append(stripped)

    # Check duplicate versions, SemVer ordering, duplicate subsections, and empty sections.
    seen_unreleased = False
    seen_versions: dict[SemVer, int] = {}
    prev_release: ReleaseSection | None = None

    for rel in releases:
        if rel.is_unreleased:
            if seen_unreleased:
                issues.append(
                    Issue(
                        severity="error",
                        code="duplicate_version",
                        message="Duplicate [Unreleased] section.",
                        line=rel.line,
                    )
                )
            seen_unreleased = True
            if prev_release is not None and not prev_release.is_unreleased:
                issues.append(
                    Issue(
                        severity="error",
                        code="unreleased_order",
                        message="[Unreleased] must appear before released versions.",
                        line=rel.line,
                    )
                )
        elif rel.semver is not None:
            if rel.semver in seen_versions:
                issues.append(
                    Issue(
                        severity="error",
                        code="duplicate_version",
                        message=(
                            f"Duplicate version [{rel.label}] "
                            f"(previously defined at line {seen_versions[rel.semver]})."
                        ),
                        line=rel.line,
                    )
                )
            else:
                seen_versions[rel.semver] = rel.line

            if prev_release is not None and prev_release.semver is not None:
                if rel.semver > prev_release.semver:
                    issues.append(
                        Issue(
                            severity="error",
                            code="semver_order",
                            message=(
                                f"Version [{rel.label}] is out of descending SemVer order "
                                f"(appears after [{prev_release.label}])."
                            ),
                            line=rel.line,
                        )
                    )

        # Duplicate and empty subsections
        seen_subs: dict[str, int] = {}
        for sub in rel.subsections:
            key = sub.name.lower()
            if key in seen_subs:
                issues.append(
                    Issue(
                        severity="error",
                        code="duplicate_section",
                        message=(
                            f"Duplicate section '### {sub.name}' in [{rel.label}] "
                            f"(previously at line {seen_subs[key]})."
                        ),
                        line=sub.line,
                    )
                )
            else:
                seen_subs[key] = sub.line

            if not sub.entries:
                issues.append(
                    Issue(
                        severity="error",
                        code="empty_section",
                        message=f"Empty section '### {sub.name}' in [{rel.label}].",
                        line=sub.line,
                    )
                )

        if not rel.is_unreleased and not rel.subsections and not rel.loose_entries:
            issues.append(
                Issue(
                    severity="error",
                    code="empty_release",
                    message=f"Release [{rel.label}] has no sections or entries.",
                    line=rel.line,
                )
            )

        prev_release = rel

    released = [r for r in releases if not r.is_unreleased and r.semver is not None]
    latest_rel = released[0] if released else None
    latest_changelog_version = str(latest_rel.semver) if latest_rel and latest_rel.semver else None

    if not released:
        issues.append(
            Issue(
                severity="warning",
                code="no_releases",
                message="No released versions found in CHANGELOG.md.",
            )
        )

    # Version parity with pyproject.toml
    if pyproject_version is not None:
        try:
            py_sv = SemVer.parse(pyproject_version)
        except ValueError:
            issues.append(
                Issue(
                    severity="error",
                    code="invalid_pyproject_version",
                    message=f"pyproject.toml version {pyproject_version!r} is not valid SemVer.",
                )
            )
            py_sv = None

        if py_sv is not None and latest_rel is not None and latest_rel.semver is not None:
            if py_sv != latest_rel.semver:
                issues.append(
                    Issue(
                        severity="error",
                        code="pyproject_version_mismatch",
                        message=(
                            f"Version parity mismatch: CHANGELOG.md latest is [{latest_rel.semver}], "
                            f"but pyproject.toml has {py_sv}."
                        ),
                        line=latest_rel.line,
                    )
                )

    # Version parity with git tags
    latest_tag_str: str | None = None
    if check_git_tags:
        raw_tags = git_tags or []
        semver_tags: list[SemVer] = []
        for tag in raw_tags:
            try:
                semver_tags.append(SemVer.parse(tag))
            except ValueError:
                continue

        if not semver_tags:
            issues.append(
                Issue(
                    severity="warning",
                    code="no_git_tags",
                    message="No SemVer git tags found for parity check.",
                )
            )
        else:
            semver_tags.sort(reverse=True)
            latest_tag_sv = semver_tags[0]
            latest_tag_str = str(latest_tag_sv)
            if latest_rel is not None and latest_rel.semver is not None:
                if latest_tag_sv != latest_rel.semver:
                    issues.append(
                        Issue(
                            severity="error",
                            code="git_tag_version_mismatch",
                            message=(
                                f"Version parity mismatch: CHANGELOG.md latest is "
                                f"[{latest_rel.semver}], but latest git tag is {latest_tag_sv}."
                            ),
                            line=latest_rel.line,
                        )
                    )
            if pyproject_version is not None:
                try:
                    py_sv_for_tag = SemVer.parse(pyproject_version)
                    if latest_tag_sv != py_sv_for_tag:
                        issues.append(
                            Issue(
                                severity="error",
                                code="git_tag_pyproject_mismatch",
                                message=(
                                    f"Version parity mismatch: pyproject.toml is {py_sv_for_tag}, "
                                    f"but latest git tag is {latest_tag_sv}."
                                ),
                            )
                        )
                except ValueError:
                    pass

    has_errors = any(i.severity == "error" for i in issues)
    has_warnings = any(i.severity == "warning" for i in issues)
    valid = not has_errors and not (strict and has_warnings)

    return ValidationResult(
        changelog_path=changelog_path,
        valid=valid,
        strict=strict,
        issues=issues,
        latest_changelog_version=latest_changelog_version,
        pyproject_version=pyproject_version,
        latest_git_tag=latest_tag_str,
        releases_count=len(releases),
    )
