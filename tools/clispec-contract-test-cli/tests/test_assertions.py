"""Unit tests for clispec.assertions."""

from __future__ import annotations

import unittest

from clispec.assertions import evaluate_assertions, validate_expect_spec


class TestValidateExpectSpec(unittest.TestCase):
    def test_valid_spec_passes(self) -> None:
        validate_expect_spec(
            {
                "exit_code": 0,
                "stdout": {
                    "equals": "ok",
                    "contains": ["o", "k"],
                    "not_contains": "err",
                    "regex": r"^ok$",
                    "not_regex": [r"fail", r"warn"],
                    "json": {
                        "equals": {"a": 1},
                        "subset": {"a": 1},
                        "fields": {"a": 1},
                        "exists": ["a"],
                        "not_exists": ["b"],
                    },
                },
                "stderr": "",
            },
            case_name="valid",
        )

    def test_rejects_bool_exit_code(self) -> None:
        with self.assertRaises(ValueError):
            validate_expect_spec({"exit_code": True})

    def test_rejects_invalid_regex(self) -> None:
        with self.assertRaises(ValueError):
            validate_expect_spec({"stdout": {"regex": "[unclosed"}})

    def test_rejects_unknown_keys(self) -> None:
        with self.assertRaises(ValueError):
            validate_expect_spec({"exit_code": 0, "bogus": 1})
        with self.assertRaises(ValueError):
            validate_expect_spec({"stdout": {"bogus": "x"}})
        with self.assertRaises(ValueError):
            validate_expect_spec({"stdout": {"json": {"bogus": 1}}})


class TestEvaluateAssertions(unittest.TestCase):
    def test_exit_code_and_string_shorthand(self) -> None:
        failures = evaluate_assertions(
            {"exit_code": 0, "stdout": "hello\n", "stderr": ""},
            actual_exit_code=0,
            stdout="hello\n",
            stderr="",
        )
        self.assertEqual(failures, [])

        failures = evaluate_assertions(
            {"exit_code": 0, "stdout": "hello\n"},
            actual_exit_code=2,
            stdout="bye\n",
            stderr="",
        )
        self.assertEqual(len(failures), 2)
        self.assertEqual(failures[0].field, "exit_code")
        self.assertEqual(failures[1].field, "stdout")

    def test_contains_not_contains_regex_not_regex(self) -> None:
        expect = {
            "stdout": {
                "contains": ["alpha", "beta"],
                "not_contains": "gamma",
                "regex": r"count=\d+",
                "not_regex": r"ERROR",
            }
        }
        self.assertEqual(
            evaluate_assertions(expect, 0, "alpha beta count=42", ""),
            [],
        )
        failures = evaluate_assertions(expect, 0, "alpha gamma ERROR", "")
        fields = {f.field for f in failures}
        self.assertEqual(
            fields,
            {
                "stdout.contains",
                "stdout.not_contains",
                "stdout.regex",
                "stdout.not_regex",
            },
        )

    def test_json_equals_strict_bool_vs_int(self) -> None:
        expect = {"stdout": {"json": {"equals": {"flag": True, "count": 1}}}}
        self.assertEqual(
            evaluate_assertions(expect, 0, '{"flag": true, "count": 1}', ""),
            [],
        )
        failures = evaluate_assertions(expect, 0, '{"flag": 1, "count": true}', "")
        self.assertEqual(len(failures), 1)
        self.assertEqual(failures[0].field, "stdout.json.equals")

    def test_json_subset_fields_exists_not_exists(self) -> None:
        payload = '{"summary": {"passed": 2, "failed": 0}, "items": [{"id": "x"}]}'
        expect = {
            "stdout": {
                "json": {
                    "subset": {"summary": {"passed": 2}},
                    "fields": {"summary.failed": 0, "items.0.id": "x"},
                    "exists": ["summary.passed", "items.0.id"],
                    "not_exists": ["error", "items.1"],
                }
            }
        }
        self.assertEqual(evaluate_assertions(expect, 0, payload, ""), [])

        bad_payload = '{"summary": {"passed": 1}, "items": [{"id": "y"}], "error": "x"}'
        failures = evaluate_assertions(expect, 0, bad_payload, "")
        fields = {f.field for f in failures}
        self.assertIn("stdout.json.subset", fields)
        self.assertIn("stdout.json.fields.summary.failed", fields)
        self.assertIn("stdout.json.fields.items.0.id", fields)
        self.assertIn("stdout.json.not_exists", fields)

    def test_invalid_json_output_reports_failure(self) -> None:
        failures = evaluate_assertions(
            {"stderr": {"json": {"exists": ["a"]}}},
            0,
            "",
            "not-json",
        )
        self.assertEqual(len(failures), 1)
        self.assertEqual(failures[0].field, "stderr.json")


if __name__ == "__main__":
    unittest.main()
