"""Unit tests for testgap CLI, AST scanner, and reporters."""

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

from testgap.cli import main
from testgap.reporter import format_json, format_text
from testgap.scanner import is_ignored, run_audit


class TestIgnoreGlobs(unittest.TestCase):
    def test_simple_and_nested_globs(self) -> None:
        self.assertTrue(is_ignored("pkg/__pycache__/a.pyc", ["__pycache__"]))
        self.assertTrue(is_ignored("pkg/migrations/0001.py", ["*/migrations/*"]))
        self.assertTrue(is_ignored("generated/foo.py", ["**/generated/**"]))
        self.assertTrue(is_ignored("a/generated/foo.py", ["**/generated/**"]))
        self.assertTrue(is_ignored("vendor/lib.py", ["vendor/**"]))
        self.assertFalse(is_ignored("pkg/core.py", ["*/migrations/*", "vendor/**"]))


class TestAuditScanner(unittest.TestCase):
    def _create_sample_project(self, root: Path) -> tuple[Path, Path]:
        src = root / "src"
        tests = root / "tests"
        (src / "pkg").mkdir(parents=True)
        (src / "pkg" / "migrations").mkdir(parents=True)
        tests.mkdir(parents=True)

        (src / "pkg" / "__init__.py").write_text("", encoding="utf-8")
        (src / "pkg" / "math_ops.py").write_text(
            (
                "def add(a, b):\n"
                "    return a + b\n\n"
                "def subtract(a, b):\n"
                "    return a - b\n\n"
                "def _helper():\n"
                "    return 1\n\n"
                "class Calculator:\n"
                "    pass\n"
            ),
            encoding="utf-8",
        )
        (src / "pkg" / "async_mod.py").write_text(
            (
                "__all__ = ['fetch_data']\n\n"
                "async def fetch_data():\n"
                "    return {}\n\n"
                "def internal_not_in_all():\n"
                "    return None\n"
            ),
            encoding="utf-8",
        )
        (src / "pkg" / "orphan.py").write_text(
            "def unused_fn():\n    return 42\n",
            encoding="utf-8",
        )
        (src / "pkg" / "migrations" / "0001_init.py").write_text(
            "def migrate():\n    pass\n",
            encoding="utf-8",
        )

        (tests / "test_math.py").write_text(
            (
                "import unittest\n"
                "from pkg.math_ops import add, Calculator as Calc\n"
                "import pkg.async_mod as amod\n\n"
                "class TestMath(unittest.TestCase):\n"
                "    def test_add(self):\n"
                "        self.assertEqual(add(1, 2), 3)\n"
                "        c = Calc()\n"
                "        _ = amod.fetch_data\n"
            ),
            encoding="utf-8",
        )
        return src, tests

    def test_audit_maps_symbols_and_flags_gaps(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src, tests = self._create_sample_project(root)

            report = run_audit(
                src_paths=[src],
                test_paths=[tests],
                ignore_globs=["*/migrations/*"],
                display_root=root,
            )

            self.assertEqual(report.total_modules, 3)
            self.assertEqual(report.tested_modules_count, 2)
            self.assertEqual(len(report.zero_test_modules), 1)
            self.assertEqual(report.zero_test_modules[0].module, "pkg.orphan")

            # Public symbols: add, subtract, Calculator (3) + fetch_data (1) + unused_fn (1) = 5
            self.assertEqual(report.total_symbols, 5)
            # Tested: add, Calculator, fetch_data = 3
            self.assertEqual(report.tested_symbols_count, 3)
            self.assertEqual(report.untested_symbols_count, 2)
            self.assertEqual(report.coverage_percent, 60.0)

    def test_unused_import_does_not_count_as_tested(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "mod.py").write_text("def foo():\n    return 1\n", encoding="utf-8")
            (root / "test_mod.py").write_text(
                "from mod import foo\n", encoding="utf-8"
            )

            report = run_audit(src_paths=[root], display_root=root)
            self.assertEqual(report.total_symbols, 1)
            self.assertEqual(report.tested_symbols_count, 0)
            self.assertEqual(report.untested_symbols_count, 1)


class TestReportersAndCLI(unittest.TestCase):
    def test_text_and_json_formats(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "alpha.py").write_text(
                "def ok():\n    pass\n\ndef missing():\n    pass\n", encoding="utf-8"
            )
            (root / "beta.py").write_text("def orphan():\n    pass\n", encoding="utf-8")
            (root / "test_alpha.py").write_text(
                "from alpha import ok\n\ndef test_ok():\n    ok()\n",
                encoding="utf-8",
            )

            report = run_audit(src_paths=[root], display_root=root)
            text_out = format_text(report, min_coverage=50.0, verbose=True)
            self.assertIn("TestGap Audit Report", text_out)
            self.assertIn("0-Test Modules:", text_out)
            self.assertIn("beta", text_out)
            self.assertIn("missing", text_out)
            self.assertIn("FAIL", text_out)

            json_out = format_json(report, min_coverage=50.0)
            data = json.loads(json_out)
            self.assertEqual(data["summary"]["total_modules"], 2)
            self.assertEqual(data["summary"]["zero_test_modules_count"], 1)
            self.assertEqual(data["summary"]["total_symbols"], 3)
            self.assertEqual(data["summary"]["tested_symbols"], 1)
            self.assertFalse(data["summary"]["passed"])

    def test_cli_min_coverage_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "mod.py").write_text(
                "def a():\n    pass\n\ndef b():\n    pass\n", encoding="utf-8"
            )
            (root / "test_mod.py").write_text(
                "from mod import a\n\ndef test_a():\n    a()\n", encoding="utf-8"
            )

            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                rc_pass = main(
                    ["--src", str(root), "--format", "json", "--min-coverage", "50"]
                )
            self.assertEqual(rc_pass, 0)
            parsed = json.loads(stdout.getvalue())
            self.assertTrue(parsed["summary"]["passed"])

            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                rc_fail = main(
                    ["--src", str(root), "--format", "json", "--min-coverage", "51"]
                )
            self.assertEqual(rc_fail, 1)
            parsed = json.loads(stdout.getvalue())
            self.assertFalse(parsed["summary"]["passed"])

            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                rc_missing = main(["--src", str(root / "does_not_exist")])
            self.assertEqual(rc_missing, 2)

    def test_cli_subprocess_with_dont_write_bytecode(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "testgap",
                "--src",
                "testgap",
                "--tests",
                "tests",
                "--format",
                "json",
            ],
            cwd=str(repo_root),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        data = json.loads(proc.stdout)
        self.assertIn("summary", data)
        self.assertGreater(data["summary"]["total_modules"], 0)


if __name__ == "__main__":
    unittest.main()
