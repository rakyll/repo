"""Unit tests for AST import scanning and sys.stdlib_module_names classification."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from stdlibguard.scanner import extract_imports_from_source, scan_paths


class TestScanner(unittest.TestCase):
    def test_extracts_stdlib_local_and_third_party_imports(self) -> None:
        source = (
            "import os\n"
            "import urllib.request as req\n"
            "from pathlib import Path\n"
            "from . import helpers\n"
            "from ..core.utils import slugify\n"
            "import my_local_mod\n"
            "import requests\n"
            "from yaml import safe_load\n"
        )
        records, errors = extract_imports_from_source(
            source=source,
            file_label="sample.py",
            local_modules={"my_local_mod"},
        )
        self.assertEqual(errors, [])
        by_raw = {r.raw_module: r for r in records}

        self.assertEqual(by_raw["os"].category, "stdlib")
        self.assertEqual(by_raw["urllib.request"].module, "urllib")
        self.assertEqual(by_raw["urllib.request"].category, "stdlib")
        self.assertEqual(by_raw["pathlib"].category, "stdlib")
        self.assertEqual(by_raw["."].category, "local")
        self.assertTrue(by_raw["."].is_relative)
        self.assertEqual(by_raw["..core.utils"].category, "local")
        self.assertEqual(by_raw["..core.utils"].level, 2)
        self.assertEqual(by_raw["my_local_mod"].category, "local")
        self.assertEqual(by_raw["requests"].category, "third_party")
        self.assertEqual(by_raw["yaml"].category, "third_party")

    def test_syntax_error_is_reported_without_crashing(self) -> None:
        records, errors = extract_imports_from_source(
            source="def broken(:\n    pass\n",
            file_label="broken.py",
        )
        self.assertEqual(records, [])
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0].file, "broken.py")
        self.assertIn("SyntaxError", errors[0].message)
        self.assertEqual(errors[0].line, 1)

    def test_scan_paths_discovers_local_packages_and_ignores_pycache(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pkg = root / "mypkg"
            pkg.mkdir()
            (pkg / "__init__.py").write_text("", encoding="utf-8")
            (pkg / "app.py").write_text(
                "import json\nimport mypkg\nimport httpx\n",
                encoding="utf-8",
            )
            cache = root / "__pycache__"
            cache.mkdir()
            (cache / "ignored.py").write_text("import bogus_pkg\n", encoding="utf-8")

            result = scan_paths([root])
            self.assertEqual(result.errors, [])
            self.assertIn("mypkg", result.local_modules)
            modules = {(r.module, r.category) for r in result.imports}
            self.assertIn(("json", "stdlib"), modules)
            self.assertIn(("mypkg", "local"), modules)
            self.assertIn(("httpx", "third_party"), modules)
            self.assertNotIn(("bogus_pkg", "third_party"), modules)

    def test_scan_paths_reports_missing_path(self) -> None:
        result = scan_paths([Path("/nonexistent/stdlibguard_missing_dir")])
        self.assertEqual(len(result.errors), 1)
        self.assertIn("does not exist", result.errors[0].message)


if __name__ == "__main__":
    unittest.main()
