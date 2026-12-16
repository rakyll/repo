"""Unit tests for dependency auditing, CLI flags, output formats, and exit codes."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from stdlibguard.cli import main

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestAuditorAndCLI(unittest.TestCase):
    def _run_cli(self, args: list[str]) -> tuple[int, str]:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(args)
        return code, buf.getvalue()

    def test_compliant_stdlib_project_returns_zero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app.py").write_text(
                "import ast\nimport json\nimport pathlib\n",
                encoding="utf-8",
            )
            (root / "pyproject.toml").write_text(
                '[project]\nname = "pure"\nversion = "0.1.0"\ndependencies = []\n',
                encoding="utf-8",
            )

            code, out = self._run_cli([str(root), "--strict-stdlib", "--format", "json"])
            self.assertEqual(code, 0)
            payload = json.loads(out)
            self.assertTrue(payload["compliant"])
            self.assertEqual(payload["exit_code"], 0)
            self.assertEqual(payload["summary"]["third_party_imports"], 0)

    def test_flags_undeclared_and_unused_dependencies(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app.py").write_text(
                "import os\nimport requests\nimport yaml\n",
                encoding="utf-8",
            )
            (root / "requirements.txt").write_text(
                "PyYAML>=6.0\nunused-lib==1.2.3\n",
                encoding="utf-8",
            )

            code, out = self._run_cli([str(root), "--format", "json"])
            self.assertEqual(code, 1)
            payload = json.loads(out)
            self.assertFalse(payload["compliant"])
            undeclared = [d["module"] for d in payload["undeclared_dependencies"]]
            unused = [d["normalized_name"] for d in payload["unused_dependencies"]]
            self.assertEqual(undeclared, ["requests"])
            self.assertEqual(unused, ["unused-lib"])

    def test_strict_stdlib_flags_declared_third_party_imports(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app.py").write_text("from PIL import Image\n", encoding="utf-8")
            (root / "requirements.txt").write_text("Pillow>=10.0\n", encoding="utf-8")

            # Without --strict-stdlib: Pillow covers PIL -> compliant (exit 0)
            code_normal, _ = self._run_cli([str(root)])
            self.assertEqual(code_normal, 0)

            # With --strict-stdlib: third-party import PIL is flagged -> exit 1
            code_strict, out_strict = self._run_cli(
                [str(root), "--strict-stdlib", "--format", "json"]
            )
            self.assertEqual(code_strict, 1)
            payload = json.loads(out_strict)
            self.assertFalse(payload["compliant"])
            self.assertEqual(payload["summary"]["strict_stdlib_violations"], 1)
            self.assertEqual(payload["strict_stdlib_violations"][0]["module"], "PIL")

    def test_text_format_contains_expected_sections(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app.py").write_text("import httpx\n", encoding="utf-8")
            (root / "requirements.txt").write_text("click>=8.0\n", encoding="utf-8")

            code, out = self._run_cli([str(root), "--format", "text"])
            self.assertEqual(code, 1)
            self.assertIn("NON-COMPLIANT", out)
            self.assertIn("Undeclared third-party dependencies:", out)
            self.assertIn("httpx", out)
            self.assertIn("Unused declared dependencies:", out)
            self.assertIn("click", out)

    def test_invalid_target_path_returns_exit_code_one(self) -> None:
        code, out = self._run_cli(["/nonexistent/path_for_stdlibguard_test"])
        self.assertEqual(code, 1)
        self.assertIn("NON-COMPLIANT", out)

    def test_module_cli_self_check_passes_strict_stdlib(self) -> None:
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "stdlibguard",
                "stdlibguard",
                "--pyproject",
                "pyproject.toml",
                "--strict-stdlib",
                "--format",
                "json",
            ],
            cwd=REPO_ROOT,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stdout + proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertTrue(payload["compliant"])
        self.assertEqual(payload["summary"]["third_party_imports"], 0)


if __name__ == "__main__":
    unittest.main()
