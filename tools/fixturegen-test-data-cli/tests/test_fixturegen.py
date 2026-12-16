"""Offline unit tests for fixturegen."""

from __future__ import annotations

import csv
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from fixturegen import SchemaError, format_fixtures, generate_fixtures
from fixturegen.cli import main


class TestFixtureGenGenerator(unittest.TestCase):
    def test_primitive_types(self) -> None:
        schema = {
            "type": "object",
            "required": ["s", "i", "n", "b", "z"],
            "properties": {
                "s": {"type": "string"},
                "i": {"type": "integer"},
                "n": {"type": "number"},
                "b": {"type": "boolean"},
                "z": {"type": "null"},
            },
        }
        record = generate_fixtures(schema, count=1, seed=7)[0]
        self.assertIsInstance(record["s"], str)
        self.assertIsInstance(record["i"], int)
        self.assertNotIsInstance(record["i"], bool)
        self.assertIsInstance(record["n"], float)
        self.assertIsInstance(record["b"], bool)
        self.assertIsNone(record["z"])

    def test_type_array(self) -> None:
        schema = {"type": ["string", "null"]}
        records = generate_fixtures(schema, count=20, seed=11)
        self.assertTrue(all(r is None or isinstance(r, str) for r in records))
        self.assertTrue(any(r is None for r in records))
        self.assertTrue(any(isinstance(r, str) for r in records))

    def test_enum_and_const(self) -> None:
        schema = {
            "type": "object",
            "required": ["role", "version"],
            "properties": {
                "role": {"enum": ["admin", "editor", "viewer"]},
                "version": {"const": 2},
            },
        }
        records = generate_fixtures(schema, count=15, seed=3)
        for rec in records:
            self.assertIn(rec["role"], ["admin", "editor", "viewer"])
            self.assertEqual(rec["version"], 2)

    def test_string_length_bounds(self) -> None:
        schema = {
            "type": "object",
            "required": ["bounded", "exact"],
            "properties": {
                "bounded": {"type": "string", "minLength": 4, "maxLength": 8},
                "exact": {"type": "string", "minLength": 5, "maxLength": 5},
            },
        }
        records = generate_fixtures(schema, count=20, seed=9)
        for rec in records:
            self.assertGreaterEqual(len(rec["bounded"]), 4)
            self.assertLessEqual(len(rec["bounded"]), 8)
            self.assertEqual(len(rec["exact"]), 5)

    def test_integer_bounds(self) -> None:
        schema = {
            "type": "object",
            "required": ["inclusive", "exclusive"],
            "properties": {
                "inclusive": {"type": "integer", "minimum": 10, "maximum": 12},
                "exclusive": {
                    "type": "integer",
                    "exclusiveMinimum": 5,
                    "exclusiveMaximum": 8,
                },
            },
        }
        records = generate_fixtures(schema, count=25, seed=19)
        for rec in records:
            self.assertGreaterEqual(rec["inclusive"], 10)
            self.assertLessEqual(rec["inclusive"], 12)
            self.assertGreater(rec["exclusive"], 5)
            self.assertLess(rec["exclusive"], 8)

    def test_number_bounds(self) -> None:
        schema = {
            "type": "object",
            "required": ["inclusive", "exclusive"],
            "properties": {
                "inclusive": {"type": "number", "minimum": 1.5, "maximum": 2.5},
                "exclusive": {
                    "type": "number",
                    "exclusiveMinimum": 0.0,
                    "exclusiveMaximum": 1.0,
                },
            },
        }
        records = generate_fixtures(schema, count=25, seed=23)
        for rec in records:
            self.assertGreaterEqual(rec["inclusive"], 1.5)
            self.assertLessEqual(rec["inclusive"], 2.5)
            self.assertGreater(rec["exclusive"], 0.0)
            self.assertLess(rec["exclusive"], 1.0)

    def test_array_bounds_and_nested_items(self) -> None:
        schema = {
            "type": "array",
            "minItems": 2,
            "maxItems": 4,
            "items": {
                "type": "object",
                "required": ["id"],
                "properties": {"id": {"type": "integer", "minimum": 1, "maximum": 99}},
            },
        }
        records = generate_fixtures(schema, count=15, seed=5)
        for arr in records:
            self.assertIsInstance(arr, list)
            self.assertGreaterEqual(len(arr), 2)
            self.assertLessEqual(len(arr), 4)
            for item in arr:
                self.assertIn("id", item)
                self.assertGreaterEqual(item["id"], 1)
                self.assertLessEqual(item["id"], 99)

    def test_object_required_and_nested_objects(self) -> None:
        schema = {
            "type": "object",
            "required": ["user"],
            "properties": {
                "user": {
                    "type": "object",
                    "required": ["name", "profile"],
                    "properties": {
                        "name": {"type": "string", "minLength": 3, "maxLength": 6},
                        "profile": {
                            "type": "object",
                            "required": ["active"],
                            "properties": {"active": {"type": "boolean"}},
                        },
                    },
                },
                "nickname": {"type": "string"},
            },
        }
        records = generate_fixtures(schema, count=10, seed=13)
        for rec in records:
            self.assertIn("user", rec)
            self.assertIn("name", rec["user"])
            self.assertIn("profile", rec["user"])
            self.assertIsInstance(rec["user"]["profile"]["active"], bool)

    def test_local_ref_resolution(self) -> None:
        schema = {
            "$defs": {
                "Tag": {
                    "type": "string",
                    "minLength": 2,
                    "maxLength": 4,
                }
            },
            "type": "object",
            "required": ["tag"],
            "properties": {"tag": {"$ref": "#/$defs/Tag"}},
        }
        rec = generate_fixtures(schema, count=1, seed=2)[0]
        self.assertGreaterEqual(len(rec["tag"]), 2)
        self.assertLessEqual(len(rec["tag"]), 4)

    def test_deterministic_seeding(self) -> None:
        schema = {
            "type": "object",
            "required": ["id", "name", "score"],
            "properties": {
                "id": {"type": "integer", "minimum": 1, "maximum": 10000},
                "name": {"type": "string", "minLength": 5, "maxLength": 10},
                "score": {"type": "number", "minimum": 0, "maximum": 100},
            },
        }
        a = generate_fixtures(schema, count=5, seed=42)
        b = generate_fixtures(schema, count=5, seed=42)
        c = generate_fixtures(schema, count=5, seed=99)
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)

    def test_invalid_bounds_raise_schema_error(self) -> None:
        with self.assertRaises(SchemaError):
            generate_fixtures({"type": "string", "minLength": 10, "maxLength": 5})
        with self.assertRaises(SchemaError):
            generate_fixtures({"type": "integer", "minimum": 10, "maximum": 5})
        with self.assertRaises(SchemaError):
            generate_fixtures({"type": "array", "minItems": 5, "maxItems": 2})


class TestFixtureGenFormattersAndCLI(unittest.TestCase):
    def test_format_json(self) -> None:
        records = [{"id": 1, "name": "abc"}, {"id": 2, "name": "xyz"}]
        rendered = format_fixtures(records, "json")
        parsed = json.loads(rendered)
        self.assertEqual(parsed, records)

    def test_format_jsonl(self) -> None:
        records = [{"id": 1}, {"id": 2}, {"id": 3}]
        rendered = format_fixtures(records, "jsonl")
        lines = rendered.strip().splitlines()
        self.assertEqual(len(lines), 3)
        self.assertEqual([json.loads(line) for line in lines], records)

    def test_format_csv_with_nested_and_optional_keys(self) -> None:
        records = [
            {"id": 1, "meta": {"a": 1}},
            {"id": 2, "extra": "ok", "meta": {"a": 2}},
        ]
        rendered = format_fixtures(records, "csv")
        rows = list(csv.DictReader(io.StringIO(rendered)))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["id"], "1")
        self.assertEqual(rows[0]["extra"], "")
        self.assertEqual(json.loads(rows[1]["meta"]), {"a": 2})

    def test_cli_out_file_and_flags(self) -> None:
        schema = {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "type": "object",
            "required": ["id", "status"],
            "properties": {
                "id": {"type": "integer", "minimum": 1, "maximum": 50},
                "status": {"enum": ["open", "closed"]},
            },
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            schema_path = tmp / "schema.json"
            out_path = tmp / "nested" / "out.jsonl"
            schema_path.write_text(json.dumps(schema), encoding="utf-8")

            exit_code = main(
                [
                    str(schema_path),
                    "--seed",
                    "123",
                    "--count",
                    "4",
                    "--format",
                    "jsonl",
                    "--out",
                    str(out_path),
                ]
            )
            self.assertEqual(exit_code, 0)
            self.assertTrue(out_path.is_file())
            lines = out_path.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(lines), 4)
            for line in lines:
                obj = json.loads(line)
                self.assertIn("id", obj)
                self.assertIn(obj["status"], ["open", "closed"])

    def test_cli_stdin_input(self) -> None:
        schema = json.dumps({"type": "integer", "minimum": 7, "maximum": 7})
        stdout = io.StringIO()
        with patch("sys.stdin", io.StringIO(schema)), redirect_stdout(stdout):
            exit_code = main(["-", "--count", "2", "--format", "json"])
        self.assertEqual(exit_code, 0)
        self.assertEqual(json.loads(stdout.getvalue()), [7, 7])

    def test_cli_error_cases(self) -> None:
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            code_missing = main(["/nonexistent/schema.json"])
        self.assertEqual(code_missing, 1)
        self.assertIn("error:", stderr.getvalue())

        with tempfile.TemporaryDirectory() as tmpdir:
            bad_json = Path(tmpdir) / "bad.json"
            bad_json.write_text("{not valid json", encoding="utf-8")
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                code_bad_json = main([str(bad_json)])
            self.assertEqual(code_bad_json, 1)

            valid_schema = Path(tmpdir) / "ok.json"
            valid_schema.write_text('{"type": "string"}', encoding="utf-8")
            with redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as ctx:
                    main([str(valid_schema), "--count", "0"])
            self.assertNotEqual(ctx.exception.code, 0)


if __name__ == "__main__":
    unittest.main()
