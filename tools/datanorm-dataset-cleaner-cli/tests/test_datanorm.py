"""Offline unit tests for DataNorm CLI and cleaner library."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from datanorm.cleaner import CleanConfig, clean_dataset, format_summary
from datanorm.cli import main


class TestDataNormCleaner(unittest.TestCase):
    def test_csv_trim_and_null_normalization(self) -> None:
        raw = " name , age , city \n Alice , 30 , NYC \n Bob , NA , null \n Carol , N/A , \n"
        out, summary = clean_dataset(
            raw,
            CleanConfig(input_format="csv", output_format="csv"),
        )
        expected = "name,age,city\nAlice,30,NYC\nBob,,\nCarol,,\n"
        self.assertEqual(out, expected)
        self.assertEqual(summary.rows_in, 3)
        self.assertEqual(summary.rows_out, 3)
        self.assertEqual(summary.cells_trimmed, 9)
        self.assertEqual(summary.nulls_standardized, 4)

    def test_tsv_to_json_conversion(self) -> None:
        raw = "id\tstatus\tnote\n1\tactive\t ok \n2\tnone\t-\n"
        out, summary = clean_dataset(
            raw,
            CleanConfig(input_format="tsv", output_format="json"),
        )
        parsed = json.loads(out)
        self.assertEqual(
            parsed,
            [
                {"id": "1", "status": "active", "note": "ok"},
                {"id": "2", "status": None, "note": "-"},
            ],
        )
        self.assertEqual(summary.input_format, "tsv")
        self.assertEqual(summary.output_format, "json")

    def test_flatten_nested_json_to_csv(self) -> None:
        raw = json.dumps(
            [
                {
                    "id": 1,
                    "user": {"name": " Alice ", "meta": {"role": "admin"}},
                    "tags": ["a", "b"],
                },
                {
                    "id": 2,
                    "user": {"name": "Bob", "meta": {}},
                    "tags": [],
                },
            ]
        )
        out, summary = clean_dataset(
            raw,
            CleanConfig(
                input_format="json",
                output_format="csv",
                flatten=True,
                flatten_sep=".",
                null_output="NULL",
            ),
        )
        expected = (
            'id,user.name,user.meta.role,tags,user.meta\n'
            '1,Alice,admin,"[""a"", ""b""]",NULL\n'
            '2,Bob,NULL,[],NULL\n'
        )
        self.assertEqual(out, expected)
        self.assertTrue(summary.flattened)

    def test_jsonl_sparse_keys_and_custom_null_tokens(self) -> None:
        raw = (
            '{"a": " 1 ", "b": "MISSING"}\n'
            '{"a": "2", "c": "n/a"}\n'
        )
        out, summary = clean_dataset(
            raw,
            CleanConfig(
                input_format="jsonl",
                output_format="jsonl",
                null_tokens=("MISSING", "n/a"),
                null_case_insensitive=False,
            ),
        )
        lines = [json.loads(line) for line in out.strip().splitlines()]
        self.assertEqual(
            lines,
            [
                {"a": "1", "b": None, "c": None},
                {"a": "2", "b": None, "c": None},
            ],
        )
        self.assertEqual(summary.nulls_standardized, 2)

    def test_no_trim_and_no_null_normalize(self) -> None:
        raw = "k,v\n 1 , null \n"
        out, summary = clean_dataset(
            raw,
            CleanConfig(
                input_format="csv",
                output_format="json",
                trim=False,
                normalize_nulls=False,
            ),
        )
        self.assertEqual(json.loads(out), [{"k": " 1 ", "v": " null "}])
        self.assertEqual(summary.cells_trimmed, 0)
        self.assertEqual(summary.nulls_standardized, 0)

    def test_deterministic_dedupe_preserving_first_order(self) -> None:
        raw = (
            "id,name,extra\n"
            "1,Alice,x\n"
            "2,Bob,y\n"
            "1, Alice ,x\n"
            "3,Carol,z\n"
            "2,Bob,y\n"
        )
        out, summary = clean_dataset(
            raw,
            CleanConfig(input_format="csv", output_format="csv", dedupe=True),
        )
        self.assertEqual(out, "id,name,extra\n1,Alice,x\n2,Bob,y\n3,Carol,z\n")
        self.assertEqual(summary.rows_in, 5)
        self.assertEqual(summary.rows_out, 3)
        self.assertEqual(summary.rows_deduped, 2)

    def test_dedupe_with_unhashable_nested_values_and_dedupe_by(self) -> None:
        raw = json.dumps(
            [
                {"id": 1, "tags": ["x", "y"], "score": 10},
                {"id": 1, "tags": ["x", "y"], "score": 20},
                {"id": 2, "tags": ["z"], "score": 30},
            ]
        )
        out, summary = clean_dataset(
            raw,
            CleanConfig(
                input_format="json",
                output_format="json",
                dedupe=True,
                dedupe_by=["id", "tags"],
            ),
        )
        self.assertEqual(
            json.loads(out),
            [
                {"id": 1, "tags": ["x", "y"], "score": 10},
                {"id": 2, "tags": ["z"], "score": 30},
            ],
        )
        self.assertEqual(summary.rows_deduped, 1)

    def test_rename_and_select_columns(self) -> None:
        raw = "first_name,last_name,age\nAda,Lovelace,36\n"
        out, summary = clean_dataset(
            raw,
            CleanConfig(
                input_format="csv",
                output_format="csv",
                rename={"first_name": "first", "last_name": "last"},
                select=["last", "first", "missing_col"],
                null_output="?",
            ),
        )
        self.assertEqual(out, "last,first,missing_col\nLovelace,Ada,?\n")
        self.assertEqual(summary.columns_out, ["last", "first", "missing_col"])
        self.assertEqual(summary.renamed_columns, {"first_name": "first", "last_name": "last"})

    def test_rename_collision_raises_value_error(self) -> None:
        raw = "a,b\n1,2\n"
        with self.assertRaises(ValueError):
            clean_dataset(raw, CleanConfig(rename={"a": "b"}))

    def test_drop_empty_rows(self) -> None:
        raw = "a,b\n1,2\n , NA \nNULL,none\n3,4\n"
        out, summary = clean_dataset(
            raw,
            CleanConfig(input_format="csv", output_format="csv", drop_empty_rows=True),
        )
        self.assertEqual(out, "a,b\n1,2\n3,4\n")
        self.assertEqual(summary.empty_rows_dropped, 2)
        self.assertEqual(summary.rows_out, 2)

    def test_stdin_stdout_auto_detection_for_all_formats(self) -> None:
        # TSV stdin -> CSV stdout
        stdin = io.StringIO("x\ty\n 1 \t NA \n")
        stdout = io.StringIO()
        stderr = io.StringIO()
        rc = main(
            ["-t", "csv", "--summary", "json"],
            stdin_stream=stdin,
            stdout_stream=stdout,
            stderr_stream=stderr,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stdout.getvalue(), "x,y\n1,\n")
        summary_json = json.loads(stderr.getvalue())
        self.assertEqual(summary_json["input_format"], "tsv")
        self.assertEqual(summary_json["output_format"], "csv")

        # JSONL stdin -> JSON stdout
        stdin2 = io.StringIO('{"a": 1}\n{"a": 2}\n')
        stdout2 = io.StringIO()
        stderr2 = io.StringIO()
        rc2 = main(
            ["-t", "json", "--compact"],
            stdin_stream=stdin2,
            stdout_stream=stdout2,
            stderr_stream=stderr2,
        )
        self.assertEqual(rc2, 0)
        self.assertEqual(stdout2.getvalue(), '[{"a": 1}, {"a": 2}]\n')

    def test_file_io_and_summary_file_via_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            in_file = tmp / "input.json"
            out_file = tmp / "output.tsv"
            sum_file = tmp / "summary.txt"

            in_file.write_text(
                json.dumps(
                    [
                        {"user": {"name": " Alice "}, "role": "NA"},
                        {"user": {"name": "Alice"}, "role": "null"},
                    ]
                ),
                encoding="utf-8",
            )

            stdout = io.StringIO()
            stderr = io.StringIO()
            rc = main(
                [
                    str(in_file),
                    "-o",
                    str(out_file),
                    "--flatten",
                    "--dedupe",
                    "--rename",
                    "user.name=name",
                    "--summary",
                    "text",
                    "--summary-output",
                    str(sum_file),
                ],
                stdout_stream=stdout,
                stderr_stream=stderr,
            )
            self.assertEqual(rc, 0)
            self.assertEqual(stderr.getvalue(), "")
            self.assertEqual(out_file.read_text(encoding="utf-8"), "name\trole\nAlice\t\n")
            summary_text = sum_file.read_text(encoding="utf-8")
            self.assertIn("DataNorm Cleaning Summary", summary_text)
            self.assertIn("json -> tsv", summary_text)
            self.assertIn("Rows deduplicated: 1", summary_text)

    def test_subprocess_cli_module_invocation(self) -> None:
        env = dict(os.environ)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "datanorm",
                "-f",
                "csv",
                "-t",
                "jsonl",
                "--dedupe",
            ],
            input="id,val\n1, a \n1,a\n2,NULL\n",
            text=True,
            capture_output=True,
            env=env,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertEqual(proc.stdout, '{"id": "1", "val": "a"}\n{"id": "2", "val": null}\n')

    def test_empty_input_and_error_handling(self) -> None:
        out, summary = clean_dataset("", CleanConfig(input_format="csv", output_format="csv"))
        self.assertEqual(out, "")
        self.assertEqual(summary.rows_in, 0)

        stdin = io.StringIO("{not valid json")
        stdout = io.StringIO()
        stderr = io.StringIO()
        rc = main(["-f", "json"], stdin_stream=stdin, stdout_stream=stdout, stderr_stream=stderr)
        self.assertEqual(rc, 1)
        self.assertIn("datanorm: error:", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
