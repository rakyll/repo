"""Offline unit tests for the deadcode CLI and scanner."""

from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from deadcode.cli import main
from deadcode.scanner import scan_paths


class DeadCodeScannerTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _write(self, rel_path: str, content: str) -> Path:
        target = self.root / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return target

    def test_detects_unused_imports_with_line_numbers(self) -> None:
        self._write("pkg/__init__.py", "")
        self._write(
            "pkg/app.py",
            "import os\n"
            "import sys as system\n"
            "from math import sqrt, pi\n\n"
            "def calc(x: float) -> float:\n"
            "    return sqrt(x)\n",
        )
        self._write("pkg/__main__.py", "from .app import calc\ncalc(4.0)\n")

        findings = scan_paths([self.root], cwd=self.root)
        unused = [f for f in findings if f.type == "unused_import"]
        names_lines = {(f.name, f.line, f.file) for f in unused}
        self.assertEqual(
            names_lines,
            {
                ("os", 1, "pkg/app.py"),
                ("system", 2, "pkg/app.py"),
                ("pi", 3, "pkg/app.py"),
            },
        )

    def test_ignores_future_imports_and_used_aliases(self) -> None:
        self._write("pkg/__init__.py", "")
        self._write(
            "pkg/__main__.py",
            "from __future__ import annotations\n"
            "import json as j\n\n"
            "def run() -> str:\n"
            "    return j.dumps({})\n\n"
            "run()\n",
        )
        findings = scan_paths([self.root], cwd=self.root)
        self.assertEqual(findings, [])

    def test_respects_dunder_all_for_imports_and_defs(self) -> None:
        self._write(
            "pkg/__init__.py",
            "from .api import exported_fn\n__all__ = ['exported_fn']\n",
        )
        self._write(
            "pkg/api.py",
            "from pathlib import Path\n\n"
            "__all__ = ['Path', 'exported_fn', 'ExportedClass']\n\n"
            "def exported_fn():\n"
            "    return 1\n\n"
            "class ExportedClass:\n"
            "    pass\n",
        )
        findings = scan_paths([self.root], cwd=self.root)
        self.assertEqual(findings, [])

    def test_detects_unreferenced_function_including_self_recursive(self) -> None:
        self._write("pkg/__init__.py", "")
        self._write(
            "pkg/__main__.py",
            "def dead_helper(n: int) -> int:\n"
            "    if n <= 0:\n"
            "        return 0\n"
            "    return dead_helper(n - 1)\n",
        )
        findings = scan_paths([self.root], cwd=self.root)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].type, "unreferenced_function")
        self.assertEqual(findings[0].name, "dead_helper")
        self.assertEqual(findings[0].line, 1)

    def test_detects_unreferenced_class(self) -> None:
        self._write("pkg/__init__.py", "")
        self._write(
            "pkg/__main__.py",
            "class UnusedModel:\n"
            "    value = 42\n",
        )
        findings = scan_paths([self.root], cwd=self.root)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].type, "unreferenced_class")
        self.assertEqual(findings[0].name, "UnusedModel")
        self.assertEqual(findings[0].line, 1)

    def test_cross_module_function_and_class_references_not_flagged(self) -> None:
        self._write("pkg/__init__.py", "")
        self._write(
            "pkg/helpers.py",
            "def greet(name: str) -> str:\n"
            "    return f'hi {name}'\n\n"
            "class Greeter:\n"
            "    pass\n",
        )
        self._write(
            "pkg/__main__.py",
            "from pkg import helpers\n"
            "from .helpers import Greeter\n\n"
            "print(helpers.greet('world'), Greeter())\n",
        )
        findings = scan_paths([self.root], cwd=self.root)
        self.assertEqual(findings, [])

    def test_detects_orphaned_module(self) -> None:
        self._write("pkg/__init__.py", "")
        self._write("pkg/__main__.py", "print('ok')\n")
        self._write("pkg/orphan.py", "X = 1\n")

        findings = scan_paths([self.root], cwd=self.root)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].type, "orphaned_module")
        self.assertEqual(findings[0].file, "pkg/orphan.py")
        self.assertEqual(findings[0].line, 1)

    def test_entrypoints_not_flagged_as_orphaned(self) -> None:
        self._write("pkg/__init__.py", "")
        self._write("pkg/__main__.py", "print('main')\n")
        self._write(
            "pkg/cli_entry.py",
            "def run():\n"
            "    return 0\n\n"
            "if __name__ == '__main__':\n"
            "    run()\n",
        )
        findings = scan_paths([self.root], cwd=self.root)
        self.assertEqual(findings, [])

    def test_parent_init_dunder_all_prevents_orphaned_module(self) -> None:
        self._write("pkg/__init__.py", "__all__ = ['plugin']\n")
        self._write("pkg/plugin.py", "VALUE = 10\n")
        findings = scan_paths([self.root], cwd=self.root)
        self.assertEqual(findings, [])

    def test_ignore_globs_exclude_files_and_directories(self) -> None:
        self._write("pkg/__init__.py", "")
        self._write("pkg/__main__.py", "print('ok')\n")
        self._write("pkg/ignored_mod.py", "import os\n")
        self._write("tests/test_sample.py", "import sys\n")

        findings = scan_paths(
            [self.root],
            ignore_patterns=["tests/*", "*ignored*"],
            cwd=self.root,
        )
        self.assertEqual(findings, [])

    def test_cli_format_json_and_text(self) -> None:
        self._write("pkg/__init__.py", "")
        self._write("pkg/__main__.py", "import os\n")

        json_buf = io.StringIO()
        with contextlib.redirect_stdout(json_buf):
            code = main([str(self.root), "--format", "json"])
        self.assertEqual(code, 0)
        data = json.loads(json_buf.getvalue())
        self.assertEqual(data["summary"]["total"], 1)
        self.assertEqual(data["summary"]["unused_import"], 1)
        self.assertEqual(data["findings"][0]["name"], "os")
        self.assertEqual(data["findings"][0]["line"], 1)

        text_buf = io.StringIO()
        with contextlib.redirect_stdout(text_buf):
            code_text = main([str(self.root), "--format", "text"])
        self.assertEqual(code_text, 0)
        self.assertIn("[unused_import]", text_buf.getvalue())
        self.assertIn("Unused import 'os'", text_buf.getvalue())

    def test_cli_strict_exit_codes(self) -> None:
        self._write("pkg/__init__.py", "")
        clean_file = self._write("pkg/__main__.py", "print('clean')\n")

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code_clean = main([str(self.root), "--strict"])
        self.assertEqual(code_clean, 0)
        self.assertIn("No dead code found.", buf.getvalue())

        clean_file.write_text("import os\n", encoding="utf-8")
        buf2 = io.StringIO()
        with contextlib.redirect_stdout(buf2):
            code_dirty = main([str(self.root), "--strict"])
        self.assertEqual(code_dirty, 1)

    def test_cli_missing_path_returns_exit_2(self) -> None:
        err_buf = io.StringIO()
        with contextlib.redirect_stderr(err_buf):
            code = main([str(self.root / "nonexistent")])
        self.assertEqual(code, 2)
        self.assertIn("Path not found", err_buf.getvalue())


if __name__ == "__main__":
    unittest.main()
