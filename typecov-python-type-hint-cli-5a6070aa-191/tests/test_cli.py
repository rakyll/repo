"""Unit tests for typecov.cli and typecov.formatter."""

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

from typecov.cli import main


class TestCLI(unittest.TestCase):
    def test_cli_text_format_and_min_coverage(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            fpath = Path(tmpdir) / "mod.py"
            fpath.write_text("def f(x: int, y) -> int:\n    return x\n", encoding="utf-8")

            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc_pass = main([str(fpath), "--format", "text", "--min-coverage", "60.0"])
            self.assertEqual(rc_pass, 0)
            text_output = out.getvalue()
            self.assertIn("66.67%", text_output)
            self.assertIn("missing parameter annotation 'y'", text_output)

            out2 = io.StringIO()
            with contextlib.redirect_stdout(out2):
                rc_fail = main([str(fpath), "--min-coverage", "80.0"])
            self.assertEqual(rc_fail, 1)

    def test_cli_json_format_structure(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            fpath = Path(tmpdir) / "mod.py"
            fpath.write_text(
                "from typing import Any\n"
                "def f(x: Any) -> int:  # type: ignore\n"
                "    return 1\n",
                encoding="utf-8",
            )

            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = main([str(fpath), "--format", "json"])
            self.assertEqual(rc, 0)

            payload = json.loads(out.getvalue())
            self.assertIn("summary", payload)
            self.assertIn("files", payload)
            self.assertEqual(payload["summary"]["files_analyzed"], 1)
            self.assertEqual(payload["summary"]["coverage_percent"], 100.0)
            self.assertEqual(payload["summary"]["any_count"], 1)
            self.assertEqual(payload["summary"]["type_ignore_count"], 1)

    def test_cli_missing_path_returns_2(self) -> None:
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            rc = main(["/nonexistent/path/does_not_exist.py"])
        self.assertEqual(rc, 2)
        self.assertIn("does not exist", err.getvalue())

    def test_cli_syntax_error_returns_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            bad = Path(tmpdir) / "broken.py"
            bad.write_text("def broken(:\n", encoding="utf-8")

            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rc = main([str(bad)])
            self.assertEqual(rc, 2)
            self.assertIn("syntax error", err.getvalue().lower())

    def test_cli_subprocess_module_execution(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        proc = subprocess.run(
            [sys.executable, "-m", "typecov", "typecov", "--format", "json", "--min-coverage", "95"],
            cwd=str(repo_root),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        data = json.loads(proc.stdout)
        self.assertGreaterEqual(data["summary"]["coverage_percent"], 95.0)


if __name__ == "__main__":
    unittest.main()
