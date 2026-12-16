"""Unit tests for clispec.runner."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

from clispec.runner import SuiteError, load_suite, run_suite, validate_suite


class TestValidateAndLoadSuite(unittest.TestCase):
    def test_load_missing_file_raises_suite_error(self) -> None:
        with self.assertRaises(SuiteError):
            load_suite("/nonexistent/path/suite.json")

    def test_load_invalid_json_raises_suite_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            p = Path(tmpdir) / "bad.json"
            p.write_text("{bad", encoding="utf-8")
            with self.assertRaises(SuiteError):
                load_suite(p)

    def test_rejects_path_traversal_in_seed_files(self) -> None:
        suite = {
            "command": [sys.executable, "-c", "print('ok')"],
            "cases": [
                {
                    "name": "escape",
                    "files": {"../evil.txt": "nope"},
                    "expect": {"exit_code": 0},
                }
            ],
        }
        with self.assertRaises(SuiteError):
            validate_suite(suite)

    def test_rejects_empty_cases(self) -> None:
        with self.assertRaises(SuiteError):
            validate_suite({"cases": []})


class TestRunSuite(unittest.TestCase):
    def test_temp_dir_isolation_and_cleanup(self) -> None:
        suite = validate_suite(
            {
                "name": "isolation",
                "command": [sys.executable, "-c"],
                "cases": [
                    {
                        "name": "case-one-writes-file",
                        "args": [
                            "import os, pathlib; "
                            "pathlib.Path('marker.txt').write_text('1'); "
                            "print(os.getcwd())"
                        ],
                        "files": {"sub/seed.txt": "hello"},
                        "expect": {
                            "exit_code": 0,
                            "stdout": {"contains": "clispec_"},
                        },
                    },
                    {
                        "name": "case-two-does-not-see-marker",
                        "args": [
                            "import pathlib, sys; "
                            "sys.exit(0 if not pathlib.Path('marker.txt').exists() else 9)"
                        ],
                        "expect": {"exit_code": 0},
                    },
                ],
            }
        )
        result = run_suite(suite)
        self.assertEqual(result.exit_code, 0)
        self.assertEqual(result.passed_count, 2)

    def test_env_inheritance_and_override(self) -> None:
        os.environ["CLISPEC_TEST_INHERITED"] = "yes"
        try:
            suite = validate_suite(
                {
                    "name": "env-test",
                    "command": [sys.executable, "-c"],
                    "env": {"SUITE_VAR": "s1"},
                    "cases": [
                        {
                            "name": "inherit-and-override",
                            "args": [
                                "import json, os; print(json.dumps({"
                                "'inh': os.environ.get('CLISPEC_TEST_INHERITED'), "
                                "'suite': os.environ.get('SUITE_VAR'), "
                                "'case': os.environ.get('CASE_VAR')"
                                "}))"
                            ],
                            "env": {"CASE_VAR": "c1"},
                            "expect": {
                                "exit_code": 0,
                                "stdout": {
                                    "json": {
                                        "equals": {
                                            "inh": "yes",
                                            "suite": "s1",
                                            "case": "c1",
                                        }
                                    }
                                },
                            },
                        },
                        {
                            "name": "no-inherit",
                            "inherit_env": False,
                            "args": [
                                "import json, os; print(json.dumps({"
                                "'inh': os.environ.get('CLISPEC_TEST_INHERITED'), "
                                "'suite': os.environ.get('SUITE_VAR')"
                                "}))"
                            ],
                            "expect": {
                                "exit_code": 0,
                                "stdout": {
                                    "json": {
                                        "equals": {"inh": None, "suite": "s1"}
                                    }
                                },
                            },
                        },
                    ],
                }
            )
            result = run_suite(suite)
            self.assertEqual(result.exit_code, 0)
        finally:
            os.environ.pop("CLISPEC_TEST_INHERITED", None)

    def test_timeout_records_failure(self) -> None:
        suite = validate_suite(
            {
                "name": "timeout-suite",
                "cases": [
                    {
                        "name": "sleeper",
                        "command": [sys.executable, "-c", "import time; time.sleep(2)"],
                        "timeout": 0.1,
                        "expect": {"exit_code": 0},
                    }
                ],
            }
        )
        result = run_suite(suite)
        self.assertEqual(result.exit_code, 1)
        self.assertTrue(result.cases[0].timed_out)
        self.assertEqual(result.cases[0].failures[0].field, "timeout")

    def test_missing_executable_records_failure(self) -> None:
        suite = validate_suite(
            {
                "name": "missing-bin",
                "cases": [
                    {
                        "name": "no-such-cmd",
                        "command": ["clispec_definitely_missing_binary_xyz"],
                        "expect": {"exit_code": 0},
                    }
                ],
            }
        )
        result = run_suite(suite)
        self.assertEqual(result.exit_code, 1)
        self.assertEqual(result.cases[0].failures[0].field, "execution")

    def test_fail_fast_stops_after_first_failure(self) -> None:
        suite = validate_suite(
            {
                "name": "ff",
                "command": [sys.executable, "-c"],
                "cases": [
                    {
                        "name": "fails",
                        "args": ["import sys; sys.exit(1)"],
                        "expect": {"exit_code": 0},
                    },
                    {
                        "name": "skipped",
                        "args": ["print('should not run')"],
                        "expect": {"exit_code": 0},
                    },
                ],
            }
        )
        result = run_suite(suite, fail_fast=True)
        self.assertEqual(result.total_count, 1)
        self.assertEqual(result.failed_count, 1)

    def test_filter_no_matches_raises_suite_error(self) -> None:
        suite = validate_suite(
            {
                "command": [sys.executable, "-c", "print('ok')"],
                "cases": [{"name": "only-one", "expect": {"exit_code": 0}}],
            }
        )
        with self.assertRaises(SuiteError):
            run_suite(suite, name_filter="does-not-match")


if __name__ == "__main__":
    unittest.main()
