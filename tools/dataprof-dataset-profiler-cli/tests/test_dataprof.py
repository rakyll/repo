"""Offline unit tests for DataProf CLI and profiling engine."""

from __future__ import annotations

import io
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from dataprof.cli import main
from dataprof.formatter import format_report
from dataprof.loader import DataLoadError, load_dataset
from dataprof.profiler import profile_column, profile_dataset


class TestDataProf(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmpdir.name)

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_01_load_and_profile_csv(self) -> None:
        csv_path = self.tmp / "users.csv"
        csv_path.write_text(
            "id,age,city,active\n"
            "1,20,NYC,true\n"
            "2,30,LA,false\n"
            "3,,NYC,true\n"
            "4,40,SF,true\n",
            encoding="utf-8",
        )
        cols, rows, fmt = load_dataset(str(csv_path))
        self.assertEqual(fmt, "csv")
        self.assertEqual(cols, ["id", "age", "city", "active"])

        report = profile_dataset(cols, rows, top_k=2, source=str(csv_path), fmt=fmt)
        self.assertEqual(report["row_count"], 4)
        self.assertEqual(report["column_count"], 4)

        by_name = {c["name"]: c for c in report["columns"]}
        self.assertEqual(by_name["id"]["inferred_type"], "int")
        self.assertEqual(by_name["age"]["null_count"], 1)
        self.assertAlmostEqual(by_name["age"]["null_rate"], 0.25)
        self.assertEqual(by_name["age"]["numeric_stats"]["min"], 20.0)
        self.assertEqual(by_name["age"]["numeric_stats"]["max"], 40.0)
        self.assertAlmostEqual(by_name["age"]["numeric_stats"]["mean"], 30.0)
        self.assertAlmostEqual(by_name["age"]["numeric_stats"]["median"], 30.0)
        self.assertAlmostEqual(by_name["age"]["numeric_stats"]["stddev"], 10.0)
        self.assertEqual(by_name["city"]["cardinality"], 3)
        self.assertEqual(by_name["city"]["top_values"][0], {"value": "NYC", "count": 2})
        self.assertEqual(by_name["active"]["inferred_type"], "bool")

    def test_02_load_and_profile_json(self) -> None:
        json_path = self.tmp / "items.json"
        payload = [
            {"sku": "A1", "price": 10, "ok": True},
            {"sku": "A2", "price": 15.5, "ok": True},
            {"sku": "A3", "price": None, "ok": False},
        ]
        json_path.write_text(json.dumps(payload), encoding="utf-8")

        cols, rows, fmt = load_dataset(str(json_path))
        self.assertEqual(fmt, "json")
        report = profile_dataset(cols, rows, source=str(json_path), fmt=fmt)
        by_name = {c["name"]: c for c in report["columns"]}

        self.assertEqual(by_name["price"]["inferred_type"], "float")
        self.assertEqual(by_name["price"]["quality_flags"], [])
        self.assertEqual(by_name["ok"]["inferred_type"], "bool")
        self.assertEqual(by_name["sku"]["cardinality"], 3)

    def test_03_load_and_profile_jsonl(self) -> None:
        jsonl_path = self.tmp / "events.jsonl"
        jsonl_path.write_text(
            '{"env": "prod", "latency": 12}\n'
            "\n"
            '{"env": "prod", "latency": 18, "note": "ok"}\n',
            encoding="utf-8",
        )
        cols, rows, fmt = load_dataset(str(jsonl_path))
        self.assertEqual(fmt, "jsonl")
        self.assertEqual(cols, ["env", "latency", "note"])

        report = profile_dataset(cols, rows, source=str(jsonl_path), fmt=fmt)
        by_name = {c["name"]: c for c in report["columns"]}
        self.assertIn("constant_column", by_name["env"]["quality_flags"])
        self.assertIn("constant_column", by_name["note"]["quality_flags"])
        self.assertEqual(by_name["note"]["null_count"], 1)

    def test_04_bool_not_confused_with_int(self) -> None:
        col = profile_column("mixed_bool_int", [True, 1, False, 0])
        self.assertEqual(col["inferred_type"], "mixed")
        self.assertIn("mixed_types", col["quality_flags"])
        self.assertEqual(col["observed_types"], ["bool", "int"])
        self.assertIsNone(col["numeric_stats"])

    def test_05_mixed_types_flag_string_and_number(self) -> None:
        col = profile_column("score", ["10", "20", "N/A", "30"])
        self.assertEqual(col["inferred_type"], "mixed")
        self.assertEqual(col["observed_types"], ["int", "string"])
        self.assertIn("mixed_types", col["quality_flags"])
        self.assertIsNone(col["numeric_stats"])

    def test_06_constant_column_flag(self) -> None:
        col = profile_column("country", ["US", "US", None, "US"])
        self.assertEqual(col["cardinality"], 1)
        self.assertIn("constant_column", col["quality_flags"])
        self.assertNotIn("all_null", col["quality_flags"])

    def test_07_all_null_column_flag(self) -> None:
        col = profile_column("empty_col", [None, "", "   ", float("nan")])
        self.assertEqual(col["inferred_type"], "null")
        self.assertEqual(col["null_count"], 4)
        self.assertAlmostEqual(col["null_rate"], 1.0)
        self.assertEqual(col["cardinality"], 0)
        self.assertIn("all_null", col["quality_flags"])
        self.assertNotIn("constant_column", col["quality_flags"])

    def test_08_single_numeric_value_stddev_is_zero(self) -> None:
        col = profile_column("single", [42])
        self.assertEqual(col["numeric_stats"]["min"], 42.0)
        self.assertEqual(col["numeric_stats"]["max"], 42.0)
        self.assertEqual(col["numeric_stats"]["mean"], 42.0)
        self.assertEqual(col["numeric_stats"]["median"], 42.0)
        self.assertEqual(col["numeric_stats"]["stddev"], 0.0)

    def test_09_top_k_ordering_and_limit(self) -> None:
        col = profile_column("tag", ["b", "a", "b", "c", "a", "b", "d"], top_k=2)
        self.assertEqual(
            col["top_values"],
            [{"value": "b", "count": 3}, {"value": "a", "count": 2}],
        )

    def test_10_output_formats_json_markdown_table(self) -> None:
        report = profile_dataset(
            columns=["x", "y"],
            rows=[{"x": 1, "y": "a"}, {"x": 2, "y": "a"}],
            top_k=3,
            source="sample.csv",
            fmt="csv",
        )
        json_out = format_report(report, "json")
        parsed = json.loads(json_out)
        self.assertEqual(parsed["row_count"], 2)
        self.assertEqual(parsed["flagged_column_count"], 1)

        md_out = format_report(report, "markdown")
        self.assertIn("# DataProf Report: `sample.csv`", md_out)
        self.assertIn("| Column | Type |", md_out)
        self.assertIn("constant_column", md_out)

        table_out = format_report(report, "table")
        self.assertIn("Dataset: sample.csv", table_out)
        self.assertIn("constant_column", table_out)

    def test_11_tsv_and_custom_delimiter(self) -> None:
        tsv_path = self.tmp / "data.tsv"
        tsv_path.write_text("k\tv\nalpha\t10\nbeta\t20\n", encoding="utf-8")
        cols, rows, fmt = load_dataset(str(tsv_path))
        self.assertEqual(fmt, "csv")
        self.assertEqual(cols, ["k", "v"])
        self.assertEqual(len(rows), 2)

        pipe_path = self.tmp / "data.csv"
        pipe_path.write_text("k|v\nx|1\ny|2\n", encoding="utf-8")
        cols2, rows2, _ = load_dataset(str(pipe_path), delimiter="|")
        self.assertEqual(cols2, ["k", "v"])
        self.assertEqual(rows2[1]["v"], "2")

    def test_12_stdin_autodetect_jsonl_and_json(self) -> None:
        cols, rows, fmt = load_dataset(
            "-",
            fmt="auto",
            stdin_stream=io.StringIO('{"a": 1}\n{"a": 2}\n'),
        )
        self.assertEqual(fmt, "jsonl")
        self.assertEqual(len(rows), 2)

        cols2, rows2, fmt2 = load_dataset(
            "-",
            fmt="auto",
            stdin_stream=io.StringIO('[{"a": 1}, {"a": 2}]'),
        )
        self.assertEqual(fmt2, "json")
        self.assertEqual(cols2, ["a"])
        self.assertEqual(len(rows2), 2)

    def test_13_empty_datasets_handled_gracefully(self) -> None:
        empty_json = self.tmp / "empty.json"
        empty_json.write_text("[]", encoding="utf-8")
        cols, rows, fmt = load_dataset(str(empty_json))
        report = profile_dataset(cols, rows, source=str(empty_json), fmt=fmt)
        self.assertEqual(report["row_count"], 0)
        self.assertEqual(report["column_count"], 0)
        self.assertIn("(no columns)", format_report(report, "table"))

    def test_14_error_handling_missing_and_invalid_inputs(self) -> None:
        with self.assertRaises(DataLoadError):
            load_dataset(str(self.tmp / "missing.csv"))

        bad_json = self.tmp / "bad.json"
        bad_json.write_text('{"not": "a list"}', encoding="utf-8")
        with self.assertRaises(DataLoadError):
            load_dataset(str(bad_json))

        rc = main([str(bad_json)])
        self.assertEqual(rc, 1)

        rc_neg = main([str(bad_json), "--top-k", "-1"])
        self.assertEqual(rc_neg, 2)

    def test_15_cli_subprocess_invocation(self) -> None:
        csv_path = self.tmp / "cli.csv"
        csv_path.write_text("a,b\n1,x\n2,x\n", encoding="utf-8")
        repo_root = Path(__file__).resolve().parent.parent
        proc = subprocess.run(
            [sys.executable, "-B", "-m", "dataprof", str(csv_path), "-o", "json"],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["row_count"], 2)
        self.assertEqual(data["flagged_column_count"], 1)


if __name__ == "__main__":
    unittest.main()
