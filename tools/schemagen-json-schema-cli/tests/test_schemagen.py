"""Offline unit tests for schemagen."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from schemagen.infer import DRAFT_2020_12, InferenceOptions, infer_schema, load_samples


def _run_cli(args: list[str], stdin_text: str | None = None) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        [sys.executable, "-m", "schemagen", *args],
        input=stdin_text,
        text=True,
        capture_output=True,
        env=env,
        check=False,
    )


class TestSchemaGen(unittest.TestCase):
    def test_01_json_object_and_draft_2020_12(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.json"
            path.write_text(
                json.dumps({"id": 1, "active": True, "score": 9.5, "name": "ada", "note": None}),
                encoding="utf-8",
            )
            proc = _run_cli([str(path)])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            schema = json.loads(proc.stdout)
            self.assertEqual(schema["$schema"], DRAFT_2020_12)
            self.assertEqual(schema["type"], "object")
            self.assertEqual(schema["properties"]["id"]["type"], "integer")
            self.assertEqual(schema["properties"]["active"]["type"], "boolean")
            self.assertEqual(schema["properties"]["score"]["type"], "number")
            self.assertEqual(schema["properties"]["name"]["type"], "string")
            self.assertEqual(schema["properties"]["note"]["type"], "null")
            self.assertEqual(schema["required"], ["active", "id", "name", "note", "score"])

    def test_02_bool_not_confused_with_integer(self) -> None:
        samples = [{"flag": True, "count": 1}, {"flag": False, "count": 0}]
        result = infer_schema(samples)
        props = result.schema["properties"]
        self.assertEqual(props["flag"]["type"], "boolean")
        self.assertEqual(props["count"]["type"], "integer")

    def test_03_required_keys_across_jsonl_samples(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "events.jsonl"
            path.write_text(
                '{"id": 1, "status": "open"}\n'
                '{"id": 2, "status": "closed", "optional": "x"}\n',
                encoding="utf-8",
            )
            proc = _run_cli([str(path)])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            schema = json.loads(proc.stdout)
            self.assertEqual(schema["required"], ["id", "status"])
            self.assertIn("optional", schema["properties"])

    def test_04_nested_objects_and_arrays(self) -> None:
        samples = [
            {
                "user": {"id": 1, "roles": ["admin", "dev"]},
                "items": [{"sku": "A1", "qty": 2}],
            },
            {
                "user": {"id": 2, "roles": ["viewer"], "nick": "bob"},
                "items": [{"sku": "B2", "qty": 5, "discount": 0.1}],
            },
        ]
        schema = infer_schema(samples).schema
        user_schema = schema["properties"]["user"]
        self.assertEqual(user_schema["type"], "object")
        self.assertEqual(user_schema["required"], ["id", "roles"])
        self.assertEqual(user_schema["properties"]["roles"]["type"], "array")
        self.assertEqual(user_schema["properties"]["roles"]["items"]["type"], "string")

        items_schema = schema["properties"]["items"]
        self.assertEqual(items_schema["type"], "array")
        self.assertEqual(items_schema["items"]["required"], ["qty", "sku"])
        self.assertEqual(items_schema["items"]["properties"]["discount"]["type"], "number")

    def test_05_type_unions_and_numeric_widening(self) -> None:
        samples = [
            {"val": 1, "num": 2, "mix": "a"},
            {"val": None, "num": 3.5, "mix": 42},
        ]
        schema = infer_schema(samples).schema
        self.assertEqual(schema["properties"]["val"]["type"], ["integer", "null"])
        self.assertEqual(schema["properties"]["num"]["type"], "number")
        self.assertEqual(schema["properties"]["mix"]["type"], ["integer", "string"])

    def test_06_infer_bounds(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bounds.jsonl"
            path.write_text(
                '{"age": 10, "name": "al", "tags": ["x"]}\n'
                '{"age": 25, "name": "alice", "tags": ["x", "y", "z"]}\n',
                encoding="utf-8",
            )
            proc = _run_cli([str(path), "--infer-bounds"])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            props = json.loads(proc.stdout)["properties"]
            self.assertEqual(props["age"]["minimum"], 10)
            self.assertEqual(props["age"]["maximum"], 25)
            self.assertEqual(props["name"]["minLength"], 2)
            self.assertEqual(props["name"]["maxLength"], 5)
            self.assertEqual(props["tags"]["minItems"], 1)
            self.assertEqual(props["tags"]["maxItems"], 3)

    def test_07_infer_enums_and_bound_limit(self) -> None:
        samples = [
            {"status": "open", "code": 200, "uid": f"u{i}"}
            for i in range(12)
        ]
        samples[0]["status"] = "closed"
        samples[0]["code"] = 201
        opts = InferenceOptions(infer_enums=True, max_enum_values=5)
        props = infer_schema(samples, options=opts).schema["properties"]
        self.assertEqual(props["status"]["enum"], ["closed", "open"])
        self.assertEqual(props["code"]["enum"], [200, 201])
        self.assertNotIn("enum", props["uid"])

    def test_08_csv_inference_and_coercion(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "users.csv"
            path.write_text(
                "id,score,active,note\n"
                "1,9.5,true,hello\n"
                "2,8,false,\n",
                encoding="utf-8",
            )
            proc = _run_cli([str(path), "--input-format", "csv"])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            schema = json.loads(proc.stdout)
            self.assertEqual(schema["type"], "object")
            props = schema["properties"]
            self.assertEqual(props["id"]["type"], "integer")
            self.assertEqual(props["score"]["type"], "number")
            self.assertEqual(props["active"]["type"], "boolean")
            self.assertEqual(props["note"]["type"], ["string", "null"])
            self.assertEqual(schema["required"], ["active", "id", "note", "score"])

    def test_09_input_format_stdin_and_explicit_override(self) -> None:
        jsonl_text = '{"k": "v1"}\n{"k": "v2"}\n'
        proc = _run_cli(["-", "--input-format", "jsonl"], stdin_text=jsonl_text)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        schema = json.loads(proc.stdout)
        self.assertEqual(schema["properties"]["k"]["type"], "string")

    def test_10_title_and_out_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            in_path = Path(tmp) / "data.json"
            out_path = Path(tmp) / "nested" / "schema.json"
            in_path.write_text('{"x": 1}', encoding="utf-8")
            proc = _run_cli([str(in_path), "--title", "MyConfig", "--out", str(out_path)])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout, "")
            self.assertTrue(out_path.exists())
            schema = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertEqual(schema["title"], "MyConfig")
            self.assertEqual(schema["$schema"], DRAFT_2020_12)

    def test_11_strict_exit_0_on_clean_data(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "clean.jsonl"
            path.write_text('{"id": 1, "opt": null}\n{"id": 2, "opt": "ok"}\n', encoding="utf-8")
            proc = _run_cli([str(path), "--strict"])
            self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_12_strict_exit_1_on_heterogeneous_and_empty_data(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            het_path = Path(tmp) / "het.jsonl"
            het_path.write_text('{"v": 1}\n{"v": "one"}\n', encoding="utf-8")
            proc_het = _run_cli([str(het_path), "--strict"])
            self.assertEqual(proc_het.returncode, 1)
            self.assertIn("Heterogeneous types", proc_het.stderr)

            empty_csv = Path(tmp) / "empty.csv"
            empty_csv.write_text("a,b\n", encoding="utf-8")
            proc_empty = _run_cli([str(empty_csv), "--strict"])
            self.assertEqual(proc_empty.returncode, 1)
            self.assertIn("no data samples", proc_empty.stderr)

    def test_13_exit_2_on_missing_file_and_parse_error(self) -> None:
        proc_missing = _run_cli(["/nonexistent/path/to/file.json"])
        self.assertEqual(proc_missing.returncode, 2)

        with tempfile.TemporaryDirectory() as tmp:
            bad_json = Path(tmp) / "bad.json"
            bad_json.write_text("{not valid json", encoding="utf-8")
            proc_bad = _run_cli([str(bad_json), "--input-format", "json"])
            self.assertEqual(proc_bad.returncode, 2)

    def test_14_json_top_level_array_infers_items(self) -> None:
        samples, fmt = load_samples('[{"id": 1}, {"id": 2, "tag": "x"}]', input_format="json")
        self.assertEqual(fmt, "json")
        schema = infer_schema(samples).schema
        self.assertEqual(schema["type"], "array")
        self.assertEqual(schema["items"]["type"], "object")
        self.assertEqual(schema["items"]["required"], ["id"])


if __name__ == "__main__":
    unittest.main()
