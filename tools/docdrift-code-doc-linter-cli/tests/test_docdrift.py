"""Offline unit tests for DocDrift CLI and linting engine."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from docdrift.cli import main
from docdrift.linter import lint_repository


class DocDriftTests(unittest.TestCase):
    """Test suite covering AST/argparse indexing, Markdown checks, and CLI."""

    def _make_repo(self, files: dict[str, str]) -> tempfile.TemporaryDirectory[str]:
        tmp = tempfile.TemporaryDirectory()
        root = Path(tmp.name)
        for rel, content in files.items():
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        return tmp

    def test_01_valid_argparse_flags_pass(self) -> None:
        with self._make_repo({
            "app.py": (
                "import argparse\n"
                "p = argparse.ArgumentParser()\n"
                "p.add_argument('--verbose', '-v', action='store_true')\n"
                "p.add_argument('--output', default='out.txt')\n"
            ),
            "README.md": (
                "# App\n\n"
                "Run with `--verbose` and `--output` or `--help`.\n\n"
                "```bash\n"
                "python app.py --verbose --output out.txt\n"
                "```\n"
            ),
        }) as tmp:
            res = lint_repository(Path(tmp))
            self.assertEqual(res.findings, [])
            self.assertEqual(res.exit_code, 0)

    def test_02_unknown_flag_in_prose_and_fence_detected(self) -> None:
        with self._make_repo({
            "app.py": (
                "import argparse\n"
                "p = argparse.ArgumentParser()\n"
                "p.add_argument('--root')\n"
            ),
            "README.md": (
                "Use `--bogus-flag` here.\n\n"
                "```sh\n"
                "app --missing-opt\n"
                "```\n"
            ),
        }) as tmp:
            res = lint_repository(Path(tmp))
            self.assertEqual(res.exit_code, 1)
            self.assertEqual(len(res.findings), 2)
            self.assertEqual([f.kind for f in res.findings], ["unknown-flag", "unknown-flag"])
            self.assertEqual([f.detail for f in res.findings], ["--bogus-flag", "--missing-opt"])

    def test_03_boolean_optional_action_supports_no_prefix(self) -> None:
        with self._make_repo({
            "cli.py": (
                "import argparse\n"
                "p = argparse.ArgumentParser()\n"
                "p.add_argument('--color', action=argparse.BooleanOptionalAction)\n"
            ),
            "README.md": "Use `--color` or `--no-color`.\n",
        }) as tmp:
            res = lint_repository(Path(tmp))
            self.assertEqual(res.findings, [])

    def test_04_inline_python_symbols_validated_against_ast(self) -> None:
        with self._make_repo({
            "mypkg/__init__.py": "",
            "mypkg/core.py": (
                "class Engine:\n"
                "    def run(self):\n"
                "        pass\n\n"
                "def helper():\n"
                "    return 1\n"
            ),
            "README.md": (
                "Call `helper()`, `Engine.run()`, and `mypkg.core.Engine`.\n"
                "Broken refs: `nonexistent()` and `mypkg.core.Missing`.\n"
            ),
        }) as tmp:
            res = lint_repository(Path(tmp))
            self.assertEqual(res.exit_code, 1)
            details = [f.detail for f in res.findings]
            self.assertEqual(details, ["mypkg.core.Missing", "nonexistent"])

    def test_05_inline_filenames_builtins_and_stdlib_ignored(self) -> None:
        with self._make_repo({
            "mod.py": "def ok():\n    pass\n",
            "README.md": (
                "Edit `README.md`, `config.json`, `script.py`, `example.com`.\n"
                "Uses `os.path.join`, `json.loads()`, `len()`, and `ok()`.\n"
            ),
        }) as tmp:
            res = lint_repository(Path(tmp))
            self.assertEqual(res.findings, [])

    def test_06_python_fence_syntax_error_detected(self) -> None:
        with self._make_repo({
            "mod.py": "x = 1\n",
            "README.md": (
                "# Example\n\n"
                "```python\n"
                "def broken(:\n"
                "    pass\n"
                "```\n"
            ),
        }) as tmp:
            res = lint_repository(Path(tmp))
            self.assertEqual(res.exit_code, 1)
            self.assertEqual(len(res.findings), 1)
            self.assertEqual(res.findings[0].kind, "invalid-python-syntax")
            self.assertEqual(res.findings[0].line, 4)

    def test_07_python_fence_import_symbol_drift_detected(self) -> None:
        with self._make_repo({
            "mypkg/__init__.py": "",
            "mypkg/api.py": "def real_fn():\n    return 42\n",
            "README.md": (
                "```py\n"
                "import json\n"
                "from mypkg.api import real_fn, ghost_fn\n"
                "```\n"
            ),
        }) as tmp:
            res = lint_repository(Path(tmp))
            self.assertEqual(res.exit_code, 1)
            self.assertEqual(len(res.findings), 1)
            self.assertEqual(res.findings[0].kind, "missing-symbol")
            self.assertEqual(res.findings[0].detail, "mypkg.api.ghost_fn")

    def test_08_json_fence_valid_and_invalid(self) -> None:
        with self._make_repo({
            "mod.py": "x = 1\n",
            "README.md": (
                "```json\n"
                "{\"ok\": true}\n"
                "```\n\n"
                "```json\n"
                "{\"bad\": }\n"
                "```\n"
            ),
        }) as tmp:
            res = lint_repository(Path(tmp))
            self.assertEqual(res.exit_code, 1)
            self.assertEqual(len(res.findings), 1)
            self.assertEqual(res.findings[0].kind, "invalid-json-syntax")
            self.assertEqual(res.findings[0].line, 6)

    def test_09_ignore_globs_skip_matching_files(self) -> None:
        with self._make_repo({
            "app.py": "x = 1\n",
            "README.md": "Clean doc.\n",
            "docs/draft.md": "Uses `--unknown` and `bad_fn()`.\n",
        }) as tmp:
            res_without_ignore = lint_repository(Path(tmp))
            self.assertEqual(res_without_ignore.exit_code, 1)

            res_with_ignore = lint_repository(Path(tmp), ignore_globs=["docs/*"])
            self.assertEqual(res_with_ignore.exit_code, 0)
            self.assertEqual(res_with_ignore.findings, [])

    def test_10_cli_json_format_output_and_exit_code(self) -> None:
        with self._make_repo({
            "app.py": "import argparse\np = argparse.ArgumentParser()\np.add_argument('--ok')\n",
            "README.md": "Use `--nope`.\n",
        }) as tmp:
            env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
            proc = subprocess.run(
                [sys.executable, "-m", "docdrift", "--root", tmp, "--format", "json"],
                capture_output=True,
                text=True,
                env=env,
                check=False,
            )
            self.assertEqual(proc.returncode, 1)
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["summary"]["total"], 1)
            self.assertEqual(payload["findings"][0]["kind"], "unknown-flag")
            self.assertEqual(payload["findings"][0]["detail"], "--nope")

    def test_11_cli_text_format_clean_exit_zero(self) -> None:
        with self._make_repo({
            "app.py": "import argparse\np = argparse.ArgumentParser()\np.add_argument('--ok')\n",
            "README.md": "Use `--ok`.\n",
        }) as tmp:
            env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
            proc = subprocess.run(
                [sys.executable, "-m", "docdrift", "--root", tmp, "--format", "text"],
                capture_output=True,
                text=True,
                env=env,
                check=False,
            )
            self.assertEqual(proc.returncode, 0)
            self.assertIn("0 issue(s) found.", proc.stdout)

    def test_12_cli_invalid_root_returns_exit_one(self) -> None:
        code = main(["--root", "/nonexistent/path/that/does/not/exist"])
        self.assertEqual(code, 1)

    def test_13_tilde_fences_and_async_functions_supported(self) -> None:
        with self._make_repo({
            "async_mod.py": "async def fetch_data():\n    return {}\n",
            "README.md": (
                "Call `fetch_data()`.\n\n"
                "~~~json\n"
                "{\"status\": \"ok\"}\n"
                "~~~\n"
            ),
        }) as tmp:
            res = lint_repository(Path(tmp))
            self.assertEqual(res.findings, [])


if __name__ == "__main__":
    unittest.main()
