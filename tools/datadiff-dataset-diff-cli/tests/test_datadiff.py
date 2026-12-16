"""Offline unit tests for datadiff."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from datadiff.cli import main
from datadiff.diff import diff_datasets
from datadiff.parser import Dataset, DataFormatError, load_dataset


class TestDataDiff(unittest.TestCase):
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
        out = io.StringIO()
        err = io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_identical_csv_returns_exit_0(self) -> None:
        left = self._write("left.csv", "id,name,score\n1,Alice,10.5\n2,Bob,20.0\n")
        right = self._write("right.csv", "id,name,score\n2,Bob,20.0\n1,Alice,10.5\n")
        code, stdout, stderr = self._run_cli(str(left), str(right), "--key", "id")
        self.assertEqual(code, 0)
        self.assertEqual(stderr, "")
        self.assertIn("No differences found.", stdout)

    def test_identical_jsonl_returns_exit_0(self) -> None:
        left = self._write(
            "left.jsonl",
            '{"id": 1, "name": "Alice"}\n\n{"id": 2, "name": "Bob"}\n',
        )
        right = self._write(
            "right.jsonl",
            '{"id": 2, "name": "Bob"}\n{"id": 1, "name": "Alice"}\n',
        )
        code, stdout, _ = self._run_cli(str(left), str(right), "--key", "id")
        self.assertEqual(code, 0)
        self.assertIn("No differences found.", stdout)

    def test_schema_drift_added_and_removed_columns(self) -> None:
        left = self._write("left.csv", "id,name,legacy\n1,Alice,old\n")
        right = self._write("right.csv", "id,name,status\n1,Alice,active\n")
        code, stdout, _ = self._run_cli(
            str(left), str(right), "--key", "id", "--format", "json"
        )
        self.assertEqual(code, 1)
        payload = json.loads(stdout)
        self.assertTrue(payload["has_diff"])
        self.assertEqual(payload["schema_drift"]["added_columns"], ["status"])
        self.assertEqual(payload["schema_drift"]["removed_columns"], ["legacy"])

    def test_row_additions_removals_and_field_changes(self) -> None:
        left = self._write(
            "left.csv",
            "id,name,role\n1,Alice,eng\n2,Bob,pm\n",
        )
        right = self._write(
            "right.csv",
            "id,name,role\n1,Alice,staff\n3,Carol,design\n",
        )
        code, stdout, _ = self._run_cli(str(left), str(right), "--key", "id")
        self.assertEqual(code, 1)
        self.assertIn("Added Rows (1):", stdout)
        self.assertIn("Removed Rows (1):", stdout)
        self.assertIn("Changed Rows (1):", stdout)
        self.assertIn("role: 'eng' -> 'staff'", stdout)

    def test_composite_key_comma_and_repeated(self) -> None:
        left = self._write(
            "left.csv",
            "org,id,val\nacme,1,10\nacme,2,20\n",
        )
        right = self._write(
            "right.csv",
            "org,id,val\nacme,1,10\nacme,2,25\n",
        )
        code1, out1, _ = self._run_cli(
            str(left), str(right), "--key", "org,id", "--format", "json"
        )
        code2, out2, _ = self._run_cli(
            str(left), str(right), "--key", "org", "--key", "id", "--format", "json"
        )
        self.assertEqual(code1, 1)
        self.assertEqual(code2, 1)
        self.assertEqual(json.loads(out1), json.loads(out2))
        self.assertEqual(
            json.loads(out1)["changed_rows"][0]["key"], {"org": "acme", "id": "2"}
        )

    def test_ignore_cols_excludes_schema_and_field_changes(self) -> None:
        left = self._write(
            "left.csv",
            "id,name,updated_at,old_meta\n1,Alice,2026-01-01,x\n",
        )
        right = self._write(
            "right.csv",
            "id,name,updated_at,new_meta\n1,Alice,2026-02-01,y\n",
        )
        code, _, _ = self._run_cli(
            str(left),
            str(right),
            "--key",
            "id",
            "--ignore-cols",
            "updated_at,old_meta",
            "--ignore-cols",
            "new_meta",
        )
        self.assertEqual(code, 0)

    def test_ignore_key_column_returns_exit_2(self) -> None:
        left = self._write("left.csv", "id,name\n1,Alice\n")
        right = self._write("right.csv", "id,name\n1,Alice\n")
        code, _, stderr = self._run_cli(
            str(left), str(right), "--key", "id", "--ignore-cols", "id"
        )
        self.assertEqual(code, 2)
        self.assertIn("Cannot ignore key column", stderr)

    def test_numeric_tolerance_within_and_outside_bounds(self) -> None:
        left = self._write(
            "left.jsonl",
            '{"id": 1, "metric": 10.0, "flag": false}\n'
            '{"id": 2, "metric": 5.0, "flag": true}\n',
        )
        right = self._write(
            "right.jsonl",
            '{"id": 1, "metric": 10.005, "flag": 0}\n'
            '{"id": 2, "metric": 5.02, "flag": true}\n',
        )
        code, stdout, _ = self._run_cli(
            str(left),
            str(right),
            "--key",
            "id",
            "--tolerance",
            "0.01",
            "--format",
            "json",
        )
        self.assertEqual(code, 1)
        payload = json.loads(stdout)
        # id=1: metric within tolerance (0.005 <= 0.01), but flag false vs 0 differs!
        # id=2: metric outside tolerance (0.02 > 0.01).
        self.assertEqual(len(payload["changed_rows"]), 2)
        id1_cols = [c["column"] for c in payload["changed_rows"][0]["changes"]]
        id2_cols = [c["column"] for c in payload["changed_rows"][1]["changes"]]
        self.assertEqual(id1_cols, ["flag"])
        self.assertEqual(id2_cols, ["metric"])

    def test_negative_tolerance_returns_exit_2(self) -> None:
        left = self._write("left.csv", "id,val\n1,1.0\n")
        right = self._write("right.csv", "id,val\n1,1.0\n")
        code, _, stderr = self._run_cli(
            str(left), str(right), "--key", "id", "--tolerance", "-0.1"
        )
        self.assertEqual(code, 2)
        self.assertIn("non-negative", stderr)

    def test_json_output_format_structure(self) -> None:
        left = self._write("left.csv", "id,val\n1,a\n2,b\n")
        right = self._write("right.csv", "id,val,extra\n1,a,x\n3,c,y\n")
        code, stdout, _ = self._run_cli(
            str(left), str(right), "--key", "id", "--format", "json"
        )
        self.assertEqual(code, 1)
        data = json.loads(stdout)
        self.assertEqual(
            data["summary"],
            {
                "added_columns": 1,
                "removed_columns": 0,
                "added_rows": 1,
                "removed_rows": 1,
                "changed_rows": 0,
            },
        )

    def test_cross_format_csv_vs_jsonl_with_tolerance(self) -> None:
        left = self._write("left.csv", "id,amount\n1,1.500\n")
        right = self._write("right.jsonl", '{"id": "1", "amount": 1.5005}\n')
        code, _, _ = self._run_cli(
            str(left), str(right), "--key", "id", "--tolerance", "0.001"
        )
        self.assertEqual(code, 0)

    def test_missing_file_returns_exit_2(self) -> None:
        right = self._write("right.csv", "id,val\n1,a\n")
        code, _, stderr = self._run_cli(
            str(self.tmp / "missing.csv"), str(right), "--key", "id"
        )
        self.assertEqual(code, 2)
        self.assertIn("File not found", stderr)

    def test_missing_key_column_returns_exit_2(self) -> None:
        left = self._write("left.csv", "id,val\n1,a\n")
        right = self._write("right.csv", "user_id,val\n1,a\n")
        code, _, stderr = self._run_cli(str(left), str(right), "--key", "id")
        self.assertEqual(code, 2)
        self.assertIn("not found in right dataset", stderr)

    def test_duplicate_key_returns_exit_2(self) -> None:
        left = self._write("left.csv", "id,val\n1,a\n1,b\n")
        right = self._write("right.csv", "id,val\n1,a\n")
        code, _, stderr = self._run_cli(str(left), str(right), "--key", "id")
        self.assertEqual(code, 2)
        self.assertIn("Duplicate key", stderr)

    def test_invalid_json_line_returns_exit_2(self) -> None:
        left = self._write("left.jsonl", '{"id": 1}\n{bad json\n')
        right = self._write("right.jsonl", '{"id": 1}\n')
        code, _, stderr = self._run_cli(str(left), str(right), "--key", "id")
        self.assertEqual(code, 2)
        self.assertIn("Invalid JSON", stderr)

    def test_cli_subprocess_entrypoint(self) -> None:
        left = self._write("left.csv", "id,val\n1,10\n")
        right = self._write("right.csv", "id,val\n1,20\n")
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        proc = subprocess.run(
            [sys.executable, "-m", "datadiff", str(left), str(right), "--key", "id"],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("Changed Rows (1):", proc.stdout)


if __name__ == "__main__":
    unittest.main()
