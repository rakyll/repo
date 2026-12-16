"""Unit tests for typecov.analyzer."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from typecov.analyzer import analyze_paths, analyze_source, discover_python_files


class TestAnalyzer(unittest.TestCase):
    def test_fully_typed_function(self) -> None:
        src = (
            "def add(a: int, b: int) -> int:\n"
            "    return a + b\n"
        )
        report = analyze_source(src, path="sample.py")
        self.assertEqual(report.total_params, 2)
        self.assertEqual(report.typed_params, 2)
        self.assertEqual(report.total_returns, 1)
        self.assertEqual(report.typed_returns, 1)
        self.assertEqual(report.coverage_percent, 100.0)
        self.assertEqual(report.missing_params, [])
        self.assertEqual(report.missing_returns, [])
        self.assertEqual(report.any_usages, [])
        self.assertEqual(report.type_ignores, [])

    def test_missing_param_and_return_annotations(self) -> None:
        src = (
            "def greet(name: str, age):\n"
            "    return f'{name}: {age}'\n"
        )
        report = analyze_source(src, path="greet.py")
        self.assertEqual(report.total_params, 2)
        self.assertEqual(report.typed_params, 1)
        self.assertEqual(report.total_returns, 1)
        self.assertEqual(report.typed_returns, 0)
        self.assertAlmostEqual(report.coverage_percent, 33.33, places=2)
        self.assertEqual(len(report.missing_params), 1)
        self.assertEqual(report.missing_params[0].parameter, "age")
        self.assertEqual(report.missing_params[0].function, "greet")
        self.assertEqual(len(report.missing_returns), 1)
        self.assertEqual(report.missing_returns[0].function, "greet")

    def test_async_function_and_variadic_kwonly_params(self) -> None:
        src = (
            "async def fetch(url: str, /, *args: str, timeout: float = 1.0, **kwargs) -> bytes:\n"
            "    return b''\n"
        )
        report = analyze_source(src)
        self.assertEqual(report.total_params, 4)
        self.assertEqual(report.typed_params, 3)
        self.assertEqual(report.total_returns, 1)
        self.assertEqual(report.typed_returns, 1)
        self.assertEqual(report.coverage_percent, 80.0)
        self.assertEqual([m.parameter for m in report.missing_params], ["kwargs"])

    def test_class_methods_self_and_cls_excluded_but_not_staticmethod(self) -> None:
        src = (
            "class Service:\n"
            "    def run(self, x: int) -> None:\n"
            "        pass\n"
            "    @classmethod\n"
            "    def create(cls, name: str) -> 'Service':\n"
            "        return cls()\n"
            "    @staticmethod\n"
            "    def helper(val) -> int:\n"
            "        return int(val)\n"
        )
        report = analyze_source(src)
        # run: x (typed), return (typed) -> 2/2
        # create: name (typed), return (typed) -> 2/2
        # helper: val (untyped), return (typed) -> 1/2
        self.assertEqual(report.total_params, 3)
        self.assertEqual(report.typed_params, 2)
        self.assertEqual(report.total_returns, 3)
        self.assertEqual(report.typed_returns, 3)
        self.assertEqual(len(report.missing_params), 1)
        self.assertEqual(report.missing_params[0].function, "Service.helper")
        self.assertEqual(report.missing_params[0].parameter, "val")

    def test_nested_functions_qualname(self) -> None:
        src = (
            "def outer(x: int) -> int:\n"
            "    def inner(y):\n"
            "        return x + y\n"
            "    return inner(1)\n"
        )
        report = analyze_source(src)
        self.assertEqual(report.missing_params[0].function, "outer.inner")
        self.assertEqual(report.missing_returns[0].function, "outer.inner")

    def test_empty_module_coverage_is_100(self) -> None:
        report = analyze_source("CONST = 42\n")
        self.assertEqual(report.total_annotations, 0)
        self.assertEqual(report.coverage_percent, 100.0)

    def test_any_usage_detection(self) -> None:
        src = (
            "import typing\n"
            "from typing import Any\n"
            "import typing_extensions\n"
            "\n"
            "def f(a: Any, b: typing.Any, c: typing_extensions.Any) -> Any:\n"
            "    return a\n"
        )
        report = analyze_source(src)
        details = [u.detail for u in report.any_usages]
        self.assertEqual(details, ["Any", "typing.Any", "typing_extensions.Any", "Any"])

    def test_type_ignore_detection_skips_strings(self) -> None:
        src = (
            'TEXT = "# type: ignore should not match inside a string"\n'
            "x = 1  # type: ignore\n"
            "y = 2  # type: ignore[assignment]\n"
        )
        report = analyze_source(src)
        self.assertEqual(len(report.type_ignores), 2)
        self.assertEqual([t.lineno for t in report.type_ignores], [2, 3])
        self.assertIn("type: ignore[assignment]", report.type_ignores[1].comment)

    def test_package_discovery_skips_pycache_and_aggregates(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            pkg = root / "mypkg"
            pkg.mkdir()
            (pkg / "__init__.py").write_text("", encoding="utf-8")
            (pkg / "a.py").write_text("def f(x: int) -> int:\n    return x\n", encoding="utf-8")
            (pkg / "b.py").write_text("def g(y):\n    return y\n", encoding="utf-8")
            pycache = pkg / "__pycache__"
            pycache.mkdir()
            (pycache / "ignored.py").write_text("def bad(z):\n    return z\n", encoding="utf-8")

            files = discover_python_files([pkg])
            names = [p.name for p in files]
            self.assertEqual(names, ["__init__.py", "a.py", "b.py"])

            pkg_report = analyze_paths([pkg])
            self.assertEqual(len(pkg_report.files), 3)
            # a.py has 2/2, b.py has 0/2, __init__.py has 0/0 -> total 2/4 = 50.0%
            self.assertEqual(pkg_report.coverage_percent, 50.0)


if __name__ == "__main__":
    unittest.main()
