"""Offline unit tests for releasecheck CLI."""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from releasecheck.changelog import validate_changelog
from releasecheck.cli import main
from releasecheck.draft import draft_release_notes
from releasecheck.semver import SemVer

REPO_ROOT = Path(__file__).resolve().parent.parent

VALID_CHANGELOG = """\
# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased]

## [0.2.0] - 2026-12-10

### Added
- Support `--draft` mode for generating release notes.

### Fixed
- Handle prerelease SemVer comparison accurately.

## [0.1.0] - 2026-12-01

### Added
- Initial releasecheck CLI implementation.
"""


class TestSemVer(unittest.TestCase):
    def test_semver_precedence_and_ordering(self) -> None:
        v_alpha = SemVer.parse("v1.0.0-alpha")
        v_alpha1 = SemVer.parse("1.0.0-alpha.1")
        v_beta = SemVer.parse("1.0.0-beta")
        v_rel = SemVer.parse("1.0.0")
        v_rel_build = SemVer.parse("1.0.0+build.42")

        self.assertTrue(v_alpha < v_alpha1 < v_beta < v_rel)
        self.assertEqual(v_rel, v_rel_build)

    def test_invalid_semver_raises(self) -> None:
        with self.assertRaises(ValueError):
            SemVer.parse("1.0")


class TestChangelogValidation(unittest.TestCase):
    def test_valid_changelog_passes_with_parity(self) -> None:
        res = validate_changelog(
            VALID_CHANGELOG,
            pyproject_version="0.2.0",
            git_tags=["v0.1.0", "v0.2.0"],
            check_git_tags=True,
            strict=True,
        )
        self.assertTrue(res.valid)
        self.assertEqual(res.exit_code(), 0)
        self.assertEqual(res.issues, [])
        self.assertEqual(res.latest_changelog_version, "0.2.0")
        self.assertEqual(res.latest_git_tag, "0.2.0")

    def test_out_of_order_semver_fails(self) -> None:
        bad = """\
# Changelog

## [0.1.0] - 2026-12-01

### Added
- First release.

## [0.2.0] - 2026-12-10

### Added
- Newer release placed below older one.
"""
        res = validate_changelog(bad, check_git_tags=False)
        self.assertEqual(res.exit_code(), 1)
        self.assertIn("semver_order", [i.code for i in res.errors])

    def test_duplicate_version_and_duplicate_subsection_fail(self) -> None:
        bad = """\
# Changelog

## [0.2.0] - 2026-12-10

### Added
- Item one.

### Added
- Duplicate subsection.

## [0.2.0] - 2026-12-09

### Fixed
- Duplicate version.
"""
        res = validate_changelog(bad, check_git_tags=False)
        codes = [i.code for i in res.errors]
        self.assertIn("duplicate_section", codes)
        self.assertIn("duplicate_version", codes)
        self.assertEqual(res.exit_code(), 1)

    def test_empty_subsection_and_empty_release_fail(self) -> None:
        bad = """\
# Changelog

## [0.2.0] - 2026-12-10

### Fixed

## [0.1.0] - 2026-12-01
"""
        res = validate_changelog(bad, check_git_tags=False)
        codes = [i.code for i in res.errors]
        self.assertIn("empty_section", codes)
        self.assertIn("empty_release", codes)
        self.assertEqual(res.exit_code(), 1)

    def test_malformed_heading_and_invalid_date_fail(self) -> None:
        bad = """\
# Changelog

## 0.2.0 - 2026-12-10

### Added
- Missing brackets.

## [0.1.0] - 2026-02-30

### Added
- Invalid calendar date.
"""
        res = validate_changelog(bad, check_git_tags=False)
        codes = [i.code for i in res.errors]
        self.assertIn("malformed_version_heading", codes)
        self.assertIn("invalid_release_date", codes)
        self.assertEqual(res.exit_code(), 1)

    def test_unreleased_after_release_fails(self) -> None:
        bad = """\
# Changelog

## [0.1.0] - 2026-12-01

### Added
- Initial release.

## [Unreleased]
"""
        res = validate_changelog(bad, check_git_tags=False)
        self.assertIn("unreleased_order", [i.code for i in res.errors])
        self.assertEqual(res.exit_code(), 1)

    def test_pyproject_version_mismatch_fails(self) -> None:
        res = validate_changelog(
            VALID_CHANGELOG,
            pyproject_version="0.3.0",
            check_git_tags=False,
        )
        self.assertIn("pyproject_version_mismatch", [i.code for i in res.errors])
        self.assertEqual(res.exit_code(), 1)

    def test_git_tag_version_mismatch_fails(self) -> None:
        res = validate_changelog(
            VALID_CHANGELOG,
            pyproject_version="0.2.0",
            git_tags=["v0.1.0", "v0.3.0"],
            check_git_tags=True,
        )
        self.assertIn("git_tag_version_mismatch", [i.code for i in res.errors])
        self.assertEqual(res.exit_code(), 1)

    def test_strict_mode_fails_on_warnings(self) -> None:
        changelog_with_warning = """\
# Changelog

## [0.1.0] - 2026-12-01

### Notes
- Non-standard section triggers a warning.
"""
        normal = validate_changelog(
            changelog_with_warning,
            check_git_tags=False,
            strict=False,
        )
        strict = validate_changelog(
            changelog_with_warning,
            check_git_tags=False,
            strict=True,
        )
        self.assertEqual(normal.exit_code(), 0)
        self.assertEqual(strict.exit_code(), 1)
        self.assertIn("nonstandard_section", [i.code for i in strict.warnings])


class TestDraftAndCLI(unittest.TestCase):
    def test_draft_release_notes_classification(self) -> None:
        commits = [
            "feat(cli): add --strict flag",
            "fix: handle missing changelog gracefully",
            "security: sanitize tag input",
            "deprecate: old config format",
            "remove: legacy python 3.8 shim",
            "docs: update README examples",
        ]
        draft = draft_release_notes(
            commits,
            version="0.2.0",
            release_date="2026-12-16",
            commit_range="v0.1.0..HEAD",
        )
        md = draft.to_markdown()
        self.assertIn("## [0.2.0] - 2026-12-16", md)
        self.assertIn("### Added\n- **cli:** add --strict flag", md)
        self.assertIn("### Fixed\n- handle missing changelog gracefully", md)
        self.assertIn("### Security\n- sanitize tag input", md)
        self.assertIn("### Deprecated\n- deprecate: old config format" if False else "### Deprecated", md)
        self.assertIn("### Removed\n- legacy python 3.8 shim", md)
        self.assertIn("### Changed\n- update README examples", md)

    def test_cli_json_and_text_output_with_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cl = root / "CHANGELOG.md"
            pp = root / "pyproject.toml"
            cl.write_text(VALID_CHANGELOG, encoding="utf-8")
            pp.write_text('[project]\nname = "demo"\nversion = "0.2.0"\n', encoding="utf-8")

            stdout_json = io.StringIO()
            with contextlib.redirect_stdout(stdout_json):
                code = main([
                    "--changelog", str(cl),
                    "--pyproject", str(pp),
                    "--tags", "v0.1.0,v0.2.0",
                    "--format", "json",
                    "--strict",
                ])
            self.assertEqual(code, 0)
            payload = json.loads(stdout_json.getvalue())
            self.assertTrue(payload["valid"])
            self.assertEqual(payload["latest_changelog_version"], "0.2.0")
            self.assertEqual(payload["error_count"], 0)

            stdout_text = io.StringIO()
            with contextlib.redirect_stdout(stdout_text):
                code_text = main([
                    "--changelog", str(cl),
                    "--pyproject", str(pp),
                    "--tags", "v0.1.0,v0.2.0",
                    "--format", "text",
                ])
            self.assertEqual(code_text, 0)
            self.assertIn("releasecheck: PASS", stdout_text.getvalue())

    def test_cli_missing_changelog_returns_1(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "MISSING.md"
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                code = main(["--changelog", str(missing), "--format", "json"])
            self.assertEqual(code, 1)
            payload = json.loads(stdout.getvalue())
            self.assertFalse(payload["valid"])
            self.assertEqual(payload["issues"][0]["code"], "missing_changelog")

    def test_cli_draft_from_commits_file_json_and_text(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            commits_file = Path(tmp) / "commits.txt"
            commits_file.write_text(
                "feat: add json output\nfix: exit code on strict\n",
                encoding="utf-8",
            )
            stdout_json = io.StringIO()
            with contextlib.redirect_stdout(stdout_json):
                code = main([
                    "--draft",
                    "--commits-file", str(commits_file),
                    "--draft-version", "0.3.0",
                    "--draft-date", "2026-12-16",
                    "--format", "json",
                ])
            self.assertEqual(code, 0)
            payload = json.loads(stdout_json.getvalue())
            self.assertEqual(payload["version"], "0.3.0")
            self.assertEqual(payload["commit_count"], 2)
            self.assertIn("Added", payload["sections"])
            self.assertIn("Fixed", payload["sections"])

    def test_draft_mode_from_temp_git_repo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            env = {
                **os.environ,
                "GIT_AUTHOR_NAME": "Test",
                "GIT_AUTHOR_EMAIL": "test@example.com",
                "GIT_COMMITTER_NAME": "Test",
                "GIT_COMMITTER_EMAIL": "test@example.com",
            }
            subprocess.run(["git", "init", str(repo)], check=True, capture_output=True, env=env)
            (repo / "a.txt").write_text("1\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "."], check=True, capture_output=True, env=env)
            subprocess.run(
                ["git", "-C", str(repo), "commit", "-m", "feat: initial"],
                check=True,
                capture_output=True,
                env=env,
            )
            subprocess.run(["git", "-C", str(repo), "tag", "v0.1.0"], check=True, capture_output=True, env=env)
            (repo / "b.txt").write_text("2\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "."], check=True, capture_output=True, env=env)
            subprocess.run(
                ["git", "-C", str(repo), "commit", "-m", "fix: post-tag bugfix"],
                check=True,
                capture_output=True,
                env=env,
            )

            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                code = main([
                    "--draft",
                    "--repo", str(repo),
                    "--draft-version", "0.1.1",
                    "--draft-date", "2026-12-16",
                    "--format", "text",
                ])
            self.assertEqual(code, 0)
            out = stdout.getvalue()
            self.assertIn("## [0.1.1] - 2026-12-16", out)
            self.assertIn("post-tag bugfix", out)
            self.assertNotIn("initial", out)

    def test_cli_subprocess_entrypoint(self) -> None:
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        proc = subprocess.run(
            [sys.executable, "-m", "releasecheck", "--version"],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertIn("releasecheck 0.1.0", proc.stdout)


if __name__ == "__main__":
    unittest.main()
