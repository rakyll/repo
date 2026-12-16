"""Unit tests for datasql.cli."""

from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from datasql.cli import main


class TestCLI(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_cli_multi_file_join_json_output_file(self) -> None:
        users = self.root / "users.csv"
        users.write_text("id,name\n1,Alice\n2,Bob\n", encoding="utf-8")
        scores = self.root / "scores.json"
        scores.write_text('[{"user_id": 1, "points": 42}]', encoding="utf-8")
        out_file = self.root / "result.json"

        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            code = main(
                [
                    "-t",
                    f"u={users}",
                    "-t",
                    f"s={scores}",
                    "-q",
                    "SELECT u.name, s.points FROM u JOIN s ON u.id = s.user_id",
                    "-f",
                    "json",
                    "-o",
                    str(out_file),
                ]
            )
        self.assertEqual(code, 0, stderr.getvalue())
        self.assertEqual(json.loads(out_file.read_text(encoding="utf-8")), [{"name": "Alice", "points": 42}])

    def test_cli_schema_flag(self) -> None:
        csv_path = self.root / "items.csv"
        csv_path.write_text("sku,qty,price\nA1,5,19.99\n", encoding="utf-8")

        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = main([str(csv_path), "--schema"])
        self.assertEqual(code, 0)
        output = stdout.getvalue()
        self.assertIn("Table: items (1 rows)", output)
        self.assertIn("- sku: TEXT", output)
        self.assertIn("- qty: INTEGER", output)
        self.assertIn("- price: REAL", output)

    def test_cli_error_missing_file(self) -> None:
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            code = main([str(self.root / "nonexistent.csv"), "-q", "SELECT 1"])
        self.assertEqual(code, 1)
        self.assertIn("Error:", stderr.getvalue())

    def test_cli_error_invalid_sql_and_unsupported_extension(self) -> None:
        bad_ext = self.root / "data.txt"
        bad_ext.write_text("hello", encoding="utf-8")
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            code = main([str(bad_ext), "-q", "SELECT 1"])
        self.assertEqual(code, 1)
        self.assertIn("Unsupported file extension", stderr.getvalue())

        good_csv = self.root / "good.csv"
        good_csv.write_text("a\n1\n", encoding="utf-8")
        stderr2 = io.StringIO()
        with contextlib.redirect_stderr(stderr2):
            code2 = main([str(good_csv), "-q", "SELECT * FROM missing_table"])
        self.assertEqual(code2, 1)
        self.assertIn("SQL execution failed", stderr2.getvalue())


if __name__ == "__main__":
    unittest.main()
