"""Offline unit tests for structdiff."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from structdiff.cli import main
from structdiff.differ import diff_structures
from structdiff.parsers import ParseError, parse_text


class StructDiffTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmpdir.name)

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def _write(self, name: str, content: str) -> Path:
        path = self.tmp / name
        path.write_text(content, encoding="utf-8")
        return path

    def _run_cli(self, *args: str) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            try:
                code = main(list(args))
            except SystemExit as exc:
                code = int(exc.code) if isinstance(exc.code, int) else 2
        return code, stdout.getvalue(), stderr.getvalue()

    def test_01_json_key_order_independent_no_diff(self) -> None:
        left = self._write("a.json", '{"b": 2, "a": {"y": 20, "x": 10}}')
        right = self._write("b.json", '{\n  "a": {"x": 10, "y": 20},\n  "b": 2\n}')
        code, out, err = self._run_cli(str(left), str(right), "--strict")
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertIn("No differences found.", out)

    def test_02_json_added_removed_changed(self) -> None:
        left = self._write("a.json", '{"keep": 1, "drop": "old", "mod": "v1"}')
        right = self._write("b.json", '{"keep": 1, "add": true, "mod": "v2"}')
        code, out, err = self._run_cli(str(left), str(right), "--format", "json")
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        payload = json.loads(out)
        self.assertTrue(payload["has_differences"])
        self.assertEqual(payload["summary"], {"added": 1, "removed": 1, "changed": 1})
        by_path = {item["path"]: item for item in payload["differences"]}
        self.assertEqual(by_path["add"]["type"], "added")
        self.assertEqual(by_path["add"]["new_value"], True)
        self.assertEqual(by_path["drop"]["type"], "removed")
        self.assertEqual(by_path["drop"]["old_value"], "old")
        self.assertEqual(by_path["mod"]["type"], "changed")
        self.assertEqual(by_path["mod"]["old_value"], "v1")
        self.assertEqual(by_path["mod"]["new_value"], "v2")

    def test_03_toml_semantic_diff(self) -> None:
        left = self._write(
            "a.toml",
            '[server]\nhost = "localhost"\nport = 8080\n\n[features]\nflags = ["a", "b"]\n',
        )
        right = self._write(
            "b.toml",
            '[server]\nhost = "0.0.0.0"\nport = 8080\ntls = true\n\n[features]\nflags = ["a", "b"]\n',
        )
        code, out, _ = self._run_cli(str(left), str(right), "--strict")
        self.assertEqual(code, 1)
        self.assertIn('~ server.host: "localhost" -> "0.0.0.0"', out)
        self.assertIn("+ server.tls = true", out)

    def test_04_ini_semantic_diff_preserves_case(self) -> None:
        left = self._write(
            "a.ini",
            "[DEFAULT]\nEnv = dev\n\n[database]\nHost = db1\nPort = 5432\n",
        )
        right = self._write(
            "b.ini",
            "[DEFAULT]\nEnv = prod\n\n[database]\nHost = db1\nTimeout = 30\n",
        )
        code, out, _ = self._run_cli(str(left), str(right), "--format", "json", "--strict")
        self.assertEqual(code, 1)
        payload = json.loads(out)
        by_path = {d["path"]: d for d in payload["differences"]}
        self.assertEqual(by_path["DEFAULT.Env"]["type"], "changed")
        self.assertEqual(by_path["database.Port"]["type"], "removed")
        self.assertEqual(by_path["database.Timeout"]["type"], "added")

    def test_05_csv_row_and_column_diff(self) -> None:
        left = self._write("a.csv", "id,name,role\n1,Alice,admin\n2,Bob,user\n")
        right = self._write("b.csv", "id,name,role\n1,Alice,owner\n2,Bob,user\n3,Carol,viewer\n")
        code, out, _ = self._run_cli(str(left), str(right), "--format", "json")
        self.assertEqual(code, 0)
        payload = json.loads(out)
        by_path = {d["path"]: d for d in payload["differences"]}
        self.assertEqual(by_path["[0].role"]["type"], "changed")
        self.assertEqual(by_path["[0].role"]["old_value"], "admin")
        self.assertEqual(by_path["[0].role"]["new_value"], "owner")
        self.assertEqual(by_path["[2]"]["type"], "added")
        self.assertEqual(by_path["[2]"]["new_value"]["name"], "Carol")

    def test_06_ignore_path_exact_and_subtree(self) -> None:
        left = self._write(
            "a.json",
            '{"metadata": {"ts": 1, "author": "a"}, "value": 10}',
        )
        right = self._write(
            "b.json",
            '{"metadata": {"ts": 2, "author": "b"}, "value": 10}',
        )
        code, out, _ = self._run_cli(
            str(left), str(right), "--ignore-path", "metadata", "--strict"
        )
        self.assertEqual(code, 0)
        self.assertIn("No differences found.", out)

    def test_07_ignore_path_repeatable_globs(self) -> None:
        left = self._write(
            "a.json",
            '{"updated_at": "t1", "items": [{"id": 1, "v": "x"}], "ok": true}',
        )
        right = self._write(
            "b.json",
            '{"updated_at": "t2", "items": [{"id": 9, "v": "x"}], "ok": true}',
        )
        code, _, _ = self._run_cli(
            str(left),
            str(right),
            "--ignore-path",
            "updated_at",
            "--ignore-path",
            "items[*].id",
            "--strict",
        )
        self.assertEqual(code, 0)

    def test_08_ignore_order_json_lists(self) -> None:
        left = self._write(
            "a.json",
            '{"tags": ["alpha", "beta", "gamma"], "objs": [{"k": 1}, {"k": 2}]}',
        )
        right = self._write(
            "b.json",
            '{"tags": ["gamma", "alpha", "beta"], "objs": [{"k": 2}, {"k": 1}]}',
        )
        code_ordered, _, _ = self._run_cli(str(left), str(right), "--strict")
        self.assertEqual(code_ordered, 1)

        code_unordered, out_unordered, _ = self._run_cli(
            str(left), str(right), "--ignore-order", "--strict"
        )
        self.assertEqual(code_unordered, 0)
        self.assertIn("No differences found.", out_unordered)

    def test_09_ignore_order_csv_rows(self) -> None:
        left = self._write("a.csv", "id,name\n1,Alice\n2,Bob\n")
        right = self._write("b.csv", "id,name\n2,Bob\n1,Alice\n")
        code_ordered, _, _ = self._run_cli(str(left), str(right), "--strict")
        self.assertEqual(code_ordered, 1)

        code_unordered, _, _ = self._run_cli(
            str(left), str(right), "--ignore-order", "--strict"
        )
        self.assertEqual(code_unordered, 0)

    def test_10_strict_vs_non_strict_exit_codes(self) -> None:
        left = self._write("a.json", '{"x": 1}')
        right = self._write("b.json", '{"x": 2}')
        code_non_strict, _, _ = self._run_cli(str(left), str(right))
        code_strict, _, _ = self._run_cli(str(left), str(right), "--strict")
        self.assertEqual(code_non_strict, 0)
        self.assertEqual(code_strict, 1)

    def test_11_missing_file_returns_exit_2(self) -> None:
        left = self._write("a.json", '{"x": 1}')
        missing = self.tmp / "does_not_exist.json"
        code, _, err = self._run_cli(str(left), str(missing))
        self.assertEqual(code, 2)
        self.assertIn("structdiff error:", err)

    def test_12_parse_error_and_unknown_extension_return_exit_2(self) -> None:
        bad_json = self._write("bad.json", "{not valid json")
        good_json = self._write("good.json", '{"a": 1}')
        code_bad, _, err_bad = self._run_cli(str(bad_json), str(good_json))
        self.assertEqual(code_bad, 2)
        self.assertIn("Invalid JSON", err_bad)

        unknown = self._write("file.unknown", '{"a": 1}')
        code_ext, _, err_ext = self._run_cli(str(unknown), str(good_json))
        self.assertEqual(code_ext, 2)
        self.assertIn("Cannot auto-detect format", err_ext)

    def test_13_input_format_override(self) -> None:
        left = self._write("left.txt", "[app]\nmode = debug\n")
        right = self._write("right.txt", "[app]\nmode = release\n")
        code, out, err = self._run_cli(
            str(left), str(right), "--input-format", "ini", "--strict"
        )
        self.assertEqual(code, 1)
        self.assertEqual(err, "")
        self.assertIn('~ app.mode: "debug" -> "release"', out)

    def test_14_bool_vs_int_distinction(self) -> None:
        res = diff_structures({"flag": True}, {"flag": 1})
        self.assertTrue(res.has_differences)
        self.assertEqual(len(res.entries), 1)
        self.assertEqual(res.entries[0].kind, "changed")
        self.assertEqual(res.entries[0].path, "flag")

    def test_15_parse_text_invalid_toml_raises_parse_error(self) -> None:
        with self.assertRaises(ParseError):
            parse_text("invalid = [1, 2", "toml")


if __name__ == "__main__":
    unittest.main()
