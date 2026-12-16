"""Unit tests for git ref comparison via subprocess."""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from apidiff.cli import main
from apidiff.git_loader import extract_package_from_git_ref


class TestGitLoader(unittest.TestCase):
    def _git(self, repo: Path, *args: str) -> str:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(repo),
            capture_output=True,
            text=True,
            check=True,
        )
        return proc.stdout.strip()

    def _init_temp_repo(self, repo: Path) -> None:
        self._git(repo, "init")
        self._git(repo, "config", "user.email", "test@example.com")
        self._git(repo, "config", "user.name", "Test User")

        pkg = repo / "mypkg"
        pkg.mkdir()
        (pkg / "__init__.py").write_text("def greet(name: str) -> str:\n    return name\n", encoding="utf-8")
        self._git(repo, "add", ".")
        self._git(repo, "commit", "-m", "v1")
        self._git(repo, "tag", "v1.0.0")

        # v2 introduces a breaking change (removes default/changes signature)
        (pkg / "__init__.py").write_text(
            "def greet(name: str, excited: bool) -> str:\n    return name\n",
            encoding="utf-8",
        )
        self._git(repo, "add", ".")
        self._git(repo, "commit", "-m", "v2")
        self._git(repo, "tag", "v2.0.0")

    def test_compare_git_refs_with_path_and_strict(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            self._init_temp_repo(repo)

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = main(
                    [
                        "v1.0.0",
                        "v2.0.0",
                        "--git",
                        "--repo",
                        str(repo),
                        "--path",
                        "mypkg",
                        "--format",
                        "json",
                        "--strict",
                    ]
                )

            self.assertEqual(code, 1)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["semver_bump"], "major")
            self.assertEqual(payload["breaking_changes"][0]["change_type"], "added_required_parameter")

    def test_extract_package_from_git_ref_subpath_syntax(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            self._init_temp_repo(repo)

            pkg_v1 = extract_package_from_git_ref("v1.0.0:mypkg", repo=repo)
            self.assertIn("__init__", pkg_v1.modules)
            self.assertIn("greet", pkg_v1.modules["__init__"].symbols)


if __name__ == "__main__":
    unittest.main()
