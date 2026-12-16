"""Unit tests for the FlakeGuard CLI interface."""

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from flakeguard.cli import main


class TestFlakeCLI(unittest.TestCase):
    def test_cli_format_text_includes_details(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "test_sample.py"
            target.write_text("import time\ntime.sleep(0.5)\n", encoding="utf-8")

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = main(["--format", "text", str(target)])

            output = buf.getvalue()
            self.assertEqual(code, 0)
            self.assertIn(str(target), output)
            self.assertIn(":2:1:", output)
            self.assertIn("[ERROR]", output)
            self.assertIn("FG001", output)
            self.assertIn("Scanned 1 file(s): 1 hazard(s) found.", output)

    def test_cli_format_json_structure(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "test_sample.py"
            target.write_text("import random\nrandom.randint(1, 3)\n", encoding="utf-8")

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = main(["--format", "json", str(target)])

            payload = json.loads(buf.getvalue())
            self.assertEqual(code, 0)
            self.assertEqual(payload["files_scanned"], 1)
            self.assertEqual(payload["total_findings"], 1)
            self.assertEqual(payload["severity_counts"], {"warning": 1})
            self.assertEqual(payload["findings"][0]["rule_id"], "FG002")
            self.assertEqual(payload["findings"][0]["line"], 2)
            self.assertEqual(payload["findings"][0]["severity"], "warning")

    def test_cli_strict_exit_code_1_on_hazards(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "test_hazard.py"
            target.write_text("import os\nos.system('true')\n", encoding="utf-8")

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = main(["--strict", str(target)])

            self.assertEqual(code, 1)

    def test_cli_strict_exit_code_0_when_clean(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "test_clean.py"
            target.write_text("def test_ok():\n    assert 1 + 1 == 2\n", encoding="utf-8")

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = main(["--strict", str(target)])

            self.assertEqual(code, 0)

    def test_cli_missing_path_returns_exit_code_2(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = main(["/nonexistent/path/to/test_file.py"])

        self.assertEqual(code, 2)
        self.assertIn("Path not found", buf.getvalue())

    def test_python_module_entrypoint(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "test_mod.py"
            target.write_text("def test_ok():\n    assert True\n", encoding="utf-8")

            proc = subprocess.run(
                [sys.executable, "-m", "flakeguard", "--format", "json", "--strict", str(target)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0)
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["total_findings"], 0)


if __name__ == "__main__":
    unittest.main()
