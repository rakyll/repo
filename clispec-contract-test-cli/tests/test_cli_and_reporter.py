"""Unit tests for clispec.cli, clispec.reporter, and self-hosted contract suite."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from clispec.assertions import AssertionFailure
from clispec.cli import main
from clispec.reporter import format_json, format_text
from clispec.runner import CaseResult, SuiteResult


class TestReporter(unittest.TestCase):
    def test_format_text_and_json(self) -> None:
        result = SuiteResult(
            suite_name="demo",
            cases=[
                CaseResult(name="ok", passed=True, duration_ms=12.3, exit_code=0),
                CaseResult(
                    name="bad",
                    passed=False,
                    duration_ms=5.0,
                    exit_code=1,
                    failures=[AssertionFailure(field="exit_code", message="expected 0, got 1")],
                ),
            ],
            duration_ms=17.3,
        )
        text = format_text(result)
        self.assertIn("Suite: demo", text)
        self.assertIn("[PASS] ok", text)
        self.assertIn("[FAIL] bad", text)
        self.assertIn("exit_code: expected 0, got 1", text)
        self.assertIn("Summary: 1 passed, 1 failed, 2 total", text)

        parsed = json.loads(format_json(result))
        self.assertEqual(parsed["suite"], "demo")
        self.assertEqual(parsed["summary"]["passed"], 1)
        self.assertEqual(parsed["summary"]["failed"], 1)
        self.assertEqual(parsed["summary"]["exit_code"], 1)


class TestCLI(unittest.TestCase):
    def test_cli_exit_codes_0_1_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            pass_suite = Path(tmpdir) / "pass.json"
            pass_suite.write_text(
                json.dumps(
                    {
                        "name": "cli-pass",
                        "command": [sys.executable, "-c", "print('hi')"],
                        "cases": [{"name": "ok", "expect": {"exit_code": 0}}],
                    }
                ),
                encoding="utf-8",
            )
            fail_suite = Path(tmpdir) / "fail.json"
            fail_suite.write_text(
                json.dumps(
                    {
                        "name": "cli-fail",
                        "command": [sys.executable, "-c", "print('hi')"],
                        "cases": [{"name": "bad", "expect": {"exit_code": 9}}],
                    }
                ),
                encoding="utf-8",
            )

            out = io.StringIO()
            err = io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code0 = main([str(pass_suite), "--format", "json"])
            self.assertEqual(code0, 0)
            self.assertEqual(err.getvalue(), "")
            self.assertEqual(json.loads(out.getvalue())["summary"]["exit_code"], 0)

            out = io.StringIO()
            err = io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code1 = main([str(fail_suite)])
            self.assertEqual(code1, 1)
            self.assertIn("[FAIL] bad", out.getvalue())

            out = io.StringIO()
            err = io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code2 = main([str(Path(tmpdir) / "missing.json")])
            self.assertEqual(code2, 2)
            self.assertIn("suite file not found", err.getvalue())

    def test_self_hosted_contract_suite(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        suite_path = repo_root / "tests" / "self_contract_suite.json"
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTHONPATH"] = str(repo_root)

        proc = subprocess.run(
            [sys.executable, "-m", "clispec", str(suite_path), "--format", "json"],
            cwd=repo_root,
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(
            proc.returncode,
            0,
            msg=f"self-hosted suite failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}",
        )
        report = json.loads(proc.stdout)
        self.assertEqual(report["suite"], "clispec-self-contract")
        self.assertEqual(report["summary"]["failed"], 0)
        self.assertGreaterEqual(report["summary"]["passed"], 6)


if __name__ == "__main__":
    unittest.main()
