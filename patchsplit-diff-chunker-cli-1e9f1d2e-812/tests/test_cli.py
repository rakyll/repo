"""Unit tests for patchsplit.cli."""

import io
import json
from pathlib import Path
import tempfile
import unittest

from patchsplit.cli import run


class TestCLI(unittest.TestCase):
    SAMPLE_PATCH = (
        "diff --git a/src/app.py b/src/app.py\n"
        "--- a/src/app.py\n"
        "+++ b/src/app.py\n"
        "@@ -1 +1 @@\n"
        "-old\n"
        "+new\n"
        "diff --git a/src/__pycache__/app.cpython-311.pyc b/src/__pycache__/app.cpython-311.pyc\n"
        "Binary files a/src/__pycache__/app.cpython-311.pyc and b/src/__pycache__/app.cpython-311.pyc differ\n"
        "diff --git a/tmp/ignore.txt b/tmp/ignore.txt\n"
        "--- a/tmp/ignore.txt\n"
        "+++ b/tmp/ignore.txt\n"
        "@@ -1 +1 @@\n"
        "-1\n"
        "+2\n"
    )

    def test_cli_stdin_json_manifest_and_out_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            out_dir = Path(tmpdir) / "chunks"
            stdout = io.StringIO()
            stderr = io.StringIO()
            rc = run(
                [
                    "--out-dir",
                    str(out_dir),
                    "--max-kb",
                    "512",
                    "--exclude",
                    "tmp/*",
                    "--format",
                    "json",
                ],
                stdin=io.StringIO(self.SAMPLE_PATCH),
                stdout=stdout,
                stderr=stderr,
            )
            self.assertEqual(rc, 0, stderr.getvalue())
            manifest = json.loads(stdout.getvalue())
            self.assertEqual(manifest["total_files_parsed"], 3)
            self.assertEqual(manifest["kept_files"], 1)
            self.assertEqual(len(manifest["excluded_files"]), 2)
            self.assertEqual(manifest["chunk_count"], 1)
            chunk_file = out_dir / "chunk-0001.patch"
            self.assertTrue(chunk_file.is_file())
            self.assertIn("src/app.py", chunk_file.read_text(encoding="utf-8"))

    def test_cli_file_input_and_text_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            patch_path = Path(tmpdir) / "input.patch"
            patch_path.write_text(self.SAMPLE_PATCH, encoding="utf-8")
            out_dir = Path(tmpdir) / "out"
            stdout = io.StringIO()
            stderr = io.StringIO()
            rc = run(
                [
                    str(patch_path),
                    "--out-dir",
                    str(out_dir),
                    "--format",
                    "text",
                ],
                stdout=stdout,
                stderr=stderr,
            )
            self.assertEqual(rc, 0, stderr.getvalue())
            out_text = stdout.getvalue()
            self.assertIn("files: 2 kept, 1 excluded (3 parsed)", out_text)
            self.assertIn("chunk-0001.patch:", out_text)

    def test_cli_invalid_max_kb_returns_error(self) -> None:
        stdout = io.StringIO()
        stderr = io.StringIO()
        rc = run(
            ["--max-kb", "0"],
            stdin=io.StringIO(""),
            stdout=stdout,
            stderr=stderr,
        )
        self.assertEqual(rc, 2)
        self.assertIn("--max-kb", stderr.getvalue())

    def test_cli_missing_input_file_returns_error(self) -> None:
        stdout = io.StringIO()
        stderr = io.StringIO()
        rc = run(
            ["/nonexistent/path/missing.patch"],
            stdout=stdout,
            stderr=stderr,
        )
        self.assertEqual(rc, 2)
        self.assertIn("not found", stderr.getvalue())

    def test_cli_empty_input_produces_zero_chunks(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            out_dir = Path(tmpdir) / "empty_out"
            stdout = io.StringIO()
            stderr = io.StringIO()
            rc = run(
                ["--out-dir", str(out_dir), "--format", "json"],
                stdin=io.StringIO(""),
                stdout=stdout,
                stderr=stderr,
            )
            self.assertEqual(rc, 0)
            manifest = json.loads(stdout.getvalue())
            self.assertEqual(manifest["chunk_count"], 0)
            self.assertEqual(manifest["total_bytes"], 0)
            self.assertTrue(out_dir.is_dir())


if __name__ == "__main__":
    unittest.main()
