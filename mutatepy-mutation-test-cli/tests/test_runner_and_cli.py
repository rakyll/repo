"""Unit tests for mutatepy.runner and mutatepy.cli."""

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

from mutatepy.cli import main as cli_main
from mutatepy.mutator import MutationCategory
from mutatepy.runner import MutantStatus, discover_target_files, run_mutation_testing


def _create_sample_project(root: Path, include_untested_fn: bool = True) -> Path:
    pkg = root / "sample_pkg"
    tests = root / "tests"
    pkg.mkdir(parents=True, exist_ok=True)
    tests.mkdir(parents=True, exist_ok=True)
    (pkg / "__init__.py").write_text("", encoding="utf-8")

    untested = (
        "\ndef untested_helper(x):\n    return x + 1\n"
        if include_untested_fn
        else ""
    )
    src_file = pkg / "calc.py"
    src_file.write_text(
        "def add(a, b):\n"
        "    return a + b\n"
        "\n"
        "def is_positive(n):\n"
        "    return n > 0\n"
        f"{untested}",
        encoding="utf-8",
    )

    (tests / "test_calc.py").write_text(
        "import unittest\n"
        "from sample_pkg.calc import add, is_positive\n\n"
        "class TestCalc(unittest.TestCase):\n"
        "    def test_add(self):\n"
        "        self.assertEqual(add(2, 3), 5)\n\n"
        "    def test_is_positive(self):\n"
        "        self.assertTrue(is_positive(1))\n"
        "        self.assertFalse(is_positive(0))\n",
        encoding="utf-8",
    )
    return src_file


class TestRunnerAndCLI(unittest.TestCase):
    def test_isolated_temp_copy_never_modifies_original(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src_file = _create_sample_project(root, include_untested_fn=True)
            original_content = src_file.read_text(encoding="utf-8")

            report = run_mutation_testing(
                root_dir=root,
                target_path=root / "sample_pkg",
                tests_path=root / "tests",
                timeout=5.0,
            )

            self.assertTrue(report.baseline_passed)
            self.assertEqual(src_file.read_text(encoding="utf-8"), original_content)
            self.assertGreater(report.killed, 0)
            self.assertGreater(report.survived, 0)
            self.assertEqual(report.timeout, 0)
            self.assertEqual(report.total, report.killed + report.survived + report.timeout)

    def test_timeout_classification(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pkg = root / "loop_pkg"
            tests = root / "tests"
            pkg.mkdir()
            tests.mkdir()
            (pkg / "__init__.py").write_text("", encoding="utf-8")
            (pkg / "looper.py").write_text(
                "def count_down(n):\n"
                "    i = 0\n"
                "    while i < n:\n"
                "        i += 1\n"
                "    return i\n",
                encoding="utf-8",
            )
            (tests / "test_looper.py").write_text(
                "import unittest\n"
                "from loop_pkg.looper import count_down\n\n"
                "class TestLooper(unittest.TestCase):\n"
                "    def test_count_down(self):\n"
                "        self.assertEqual(count_down(3), 3)\n",
                encoding="utf-8",
            )

            report = run_mutation_testing(
                root_dir=root,
                target_path=pkg,
                tests_path=tests,
                categories=[MutationCategory.ARITHMETIC],
                timeout=0.3,
            )

            self.assertGreaterEqual(report.timeout, 1)
            self.assertTrue(any(r.status == MutantStatus.TIMEOUT for r in report.results))

    def test_baseline_failure_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _create_sample_project(root, include_untested_fn=False)
            (root / "tests" / "test_calc.py").write_text(
                "import unittest\n\n"
                "class TestBroken(unittest.TestCase):\n"
                "    def test_fail(self):\n"
                "        self.fail('intentional baseline failure')\n",
                encoding="utf-8",
            )

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = cli_main([
                    str(root / "sample_pkg"),
                    "--root", str(root),
                    "--tests", str(root / "tests"),
                ])

            self.assertEqual(rc, 1)
            self.assertIn("Baseline test suite failed", buf.getvalue())

    def test_cli_json_output_and_min_score_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _create_sample_project(root, include_untested_fn=False)

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = cli_main([
                    str(root / "sample_pkg"),
                    "--root", str(root),
                    "--tests", str(root / "tests"),
                    "--format", "json",
                    "--min-score", "80",
                ])

            self.assertEqual(rc, 0)
            payload = json.loads(buf.getvalue())
            self.assertTrue(payload["baseline_passed"])
            summary = payload["summary"]
            self.assertIn("killed", summary)
            self.assertIn("survived", summary)
            self.assertIn("timeout", summary)
            self.assertGreaterEqual(summary["score"], 80.0)
            self.assertEqual(len(payload["mutants"]), summary["total"])

    def test_cli_text_output_and_min_score_fail(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _create_sample_project(root, include_untested_fn=True)

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = cli_main([
                    str(root / "sample_pkg"),
                    "--root", str(root),
                    "--tests", str(root / "tests"),
                    "--format", "text",
                    "--min-score", "100",
                ])

            self.assertEqual(rc, 1)
            out = buf.getvalue()
            self.assertIn("Killed", out)
            self.assertIn("Survived", out)
            self.assertIn("Timeout", out)
            self.assertIn("Score", out)

    def test_cli_module_invocation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _create_sample_project(root, include_untested_fn=False)
            repo_root = Path(__file__).resolve().parent.parent
            env = dict(os.environ)
            env["PYTHONDONTWRITEBYTECODE"] = "1"
            env["PYTHONPATH"] = str(repo_root)

            proc = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "mutatepy",
                    str(root / "sample_pkg"),
                    "--root",
                    str(root),
                    "--tests",
                    str(root / "tests"),
                    "--format",
                    "json",
                    "--min-score",
                    "80",
                ],
                cwd=str(repo_root),
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertGreater(payload["summary"]["killed"], 0)

    def test_cli_invalid_target_returns_2(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf):
            rc = cli_main(["/nonexistent/path/to/target"])
        self.assertEqual(rc, 2)

    def test_discover_target_files_excludes_tests(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _create_sample_project(root, include_untested_fn=False)
            (root / "sample_pkg" / "test_inline.py").write_text("", encoding="utf-8")

            files = discover_target_files(
                root_dir=root,
                target_path=root,
                tests_path=root / "tests",
            )
            rel_files = [f.relative_to(root).as_posix() for f in files]
            self.assertIn("sample_pkg/calc.py", rel_files)
            self.assertNotIn("tests/test_calc.py", rel_files)
            self.assertNotIn("sample_pkg/test_inline.py", rel_files)


if __name__ == "__main__":
    unittest.main()
