"""Unit tests for CLI flags, output formats, and --strict exit codes."""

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

from apidiff.cli import main


class TestCliAndFormats(unittest.TestCase):
    def _write_pkg(self, base: Path, name: str, files: dict[str, str]) -> Path:
        pkg_dir = base / name
        pkg_dir.mkdir(parents=True, exist_ok=True)
        for rel, content in files.items():
            target = pkg_dir / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        return pkg_dir

    def test_format_json_and_strict_exit_1_on_breaking(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old_dir = self._write_pkg(root, "v1", {"mod.py": "def api(a): pass\n"})
            new_dir = self._write_pkg(root, "v2", {"mod.py": "def api(a, b): pass\n"})

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = main([str(old_dir), str(new_dir), "--format", "json", "--strict"])

            self.assertEqual(code, 1)
            data = json.loads(buf.getvalue())
            self.assertEqual(data["semver_bump"], "major")
            self.assertTrue(data["has_breaking_changes"])
            self.assertEqual(data["summary"]["breaking_count"], 1)

    def test_format_markdown_and_strict_exit_0_on_non_breaking(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old_dir = self._write_pkg(root, "v1", {"mod.py": "def api(a): pass\n"})
            new_dir = self._write_pkg(root, "v2", {"mod.py": "def api(a, b=2): pass\n"})

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = main([str(old_dir), str(new_dir), "--format", "markdown", "--strict"])

            self.assertEqual(code, 0)
            output = buf.getvalue()
            self.assertIn("# API Compatibility Report", output)
            self.assertIn("`minor`", output)
            self.assertIn("## Non-Breaking Changes", output)

    def test_format_text_and_no_strict_returns_0_even_with_breaking(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old_dir = self._write_pkg(root, "v1", {"mod.py": "def gone(): pass\n"})
            new_dir = self._write_pkg(root, "v2", {"mod.py": "def stay(): pass\n"})

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = main([str(old_dir), str(new_dir), "--format", "text"])

            self.assertEqual(code, 0)
            output = buf.getvalue()
            self.assertIn("Recommended semver bump: major", output)
            self.assertIn("[BREAKING]", output)

    def test_missing_target_returns_exit_code_2(self) -> None:
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = main(["/nonexistent/old_path", "/nonexistent/new_path"])
        self.assertEqual(code, 2)
        self.assertIn("apidiff error:", err.getvalue())

    def test_python_dash_m_apidiff_subprocess(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old_dir = self._write_pkg(root, "v1", {"mod.py": "def ping(): pass\n"})
            new_dir = self._write_pkg(root, "v2", {"mod.py": "def ping(): pass\n"})

            env = os.environ.copy()
            env["PYTHONDONTWRITEBYTECODE"] = "1"
            repo_root = str(Path(__file__).resolve().parent.parent)
            env["PYTHONPATH"] = repo_root

            proc = subprocess.run(
                [sys.executable, "-m", "apidiff", str(old_dir), str(new_dir), "--strict"],
                capture_output=True,
                text=True,
                env=env,
                check=False,
            )
            self.assertEqual(proc.returncode, 0)
            self.assertIn("Recommended semver bump: none", proc.stdout)


if __name__ == "__main__":
    unittest.main()
