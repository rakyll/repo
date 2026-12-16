"""Offline unit tests for pymetrics."""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from pymetrics.cli import main
from pymetrics.reporter import format_json, format_text
from pymetrics.scanner import Thresholds, run_audit


class PyMetricsTests(unittest.TestCase):
    def _write_file(self, root: Path, rel: str, content: str) -> Path:
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return target

    def test_simple_function_metrics(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write_file(
                root,
                "simple.py",
                "def add(a, b):\n    return a + b\n",
            )
            report = run_audit([root], display_root=root)
            self.assertEqual(report.files_scanned, 1)
            self.assertEqual(report.total_functions, 1)
            self.assertTrue(report.passed)
            fn = report.functions[0]
            self.assertEqual(fn.name, "add")
            self.assertEqual(fn.cc, 1)
            self.assertEqual(fn.max_depth, 0)
            self.assertEqual(fn.params, 2)
            self.assertEqual(fn.loc, 2)
            self.assertEqual(fn.exceeded, [])

    def test_cyclomatic_complexity_branches(self) -> None:
        code = (
            "def complex_fn(items, flag):\n"
            "    total = 0\n"
            "    if flag and items:\n"
            "        for item in items:\n"
            "            if item > 0:\n"
            "                total += item\n"
            "            elif item < 0:\n"
            "                total -= 1\n"
            "    elif not flag:\n"
            "        while total < 1:\n"
            "            total += 1\n"
            "    try:\n"
            "        val = [x for x in items if x % 2 == 0]\n"
            "    except TypeError:\n"
            "        val = []\n"
            "    return total if val else 0\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write_file(root, "branches.py", code)
            report = run_audit([root], display_root=root)
            fn = report.functions[0]
            # Base 1 + if(flag and items: +2) + for(+1) + if(+1) + elif(+1)
            # + elif(+1) + while(+1) + comp_if(+1) + except(+1) + IfExp(+1) = 11
            self.assertEqual(fn.cc, 11)
            self.assertEqual(fn.exceeded, ["cc"])
            self.assertFalse(report.passed)

    def test_max_nesting_depth_and_elif(self) -> None:
        code = (
            "def deep(items, ctx):\n"
            "    if items:\n"
            "        for x in items:\n"
            "            with ctx():\n"
            "                try:\n"
            "                    return x\n"
            "                except Exception:\n"
            "                    pass\n"
            "    elif ctx:\n"
            "        return 1\n"
            "    else:\n"
            "        return 0\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write_file(root, "depth.py", code)
            report = run_audit(
                [root],
                thresholds=Thresholds(max_depth=3),
                display_root=root,
            )
            fn = report.functions[0]
            self.assertEqual(fn.max_depth, 4)
            self.assertIn("max_depth", fn.exceeded)

    def test_elif_chain_does_not_inflate_depth(self) -> None:
        code = (
            "def classify(x):\n"
            "    if x == 1:\n"
            "        return 'a'\n"
            "    elif x == 2:\n"
            "        return 'b'\n"
            "    elif x == 3:\n"
            "        return 'c'\n"
            "    else:\n"
            "        return 'd'\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write_file(root, "elif_chain.py", code)
            report = run_audit([root], display_root=root)
            fn = report.functions[0]
            self.assertEqual(fn.max_depth, 1)
            self.assertEqual(fn.cc, 4)

    def test_nested_functions_and_methods_isolated(self) -> None:
        code = (
            "class Worker:\n"
            "    def run(self, items):\n"
            "        def helper(x):\n"
            "            if x:\n"
            "                for i in range(x):\n"
            "                    if i > 2:\n"
            "                        return i\n"
            "            return 0\n"
            "        return [helper(i) for i in items]\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write_file(root, "nested.py", code)
            report = run_audit([root], display_root=root)
            by_name = {fn.name: fn for fn in report.functions}
            self.assertIn("Worker.run", by_name)
            self.assertIn("Worker.run.<locals>.helper", by_name)
            self.assertEqual(by_name["Worker.run"].cc, 1)
            self.assertEqual(by_name["Worker.run"].max_depth, 0)
            self.assertEqual(by_name["Worker.run.<locals>.helper"].cc, 4)
            self.assertEqual(by_name["Worker.run.<locals>.helper"].max_depth, 3)

    def test_async_functions_and_constructs(self) -> None:
        code = (
            "async def fetch_all(stream, lock):\n"
            "    async with lock:\n"
            "        async for item in stream:\n"
            "            if item:\n"
            "                return item\n"
            "    return None\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write_file(root, "async_mod.py", code)
            report = run_audit([root], display_root=root)
            fn = report.functions[0]
            self.assertEqual(fn.kind, "async_function")
            self.assertEqual(fn.cc, 3)
            self.assertEqual(fn.max_depth, 3)

    def test_parameter_counting_all_kinds(self) -> None:
        code = (
            "def many_params(a, b, /, c, d=1, *args, e, **kwargs):\n"
            "    return a + b + c + d + e\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write_file(root, "params.py", code)
            report = run_audit(
                [root],
                thresholds=Thresholds(max_params=5),
                display_root=root,
            )
            fn = report.functions[0]
            self.assertEqual(fn.params, 7)
            self.assertEqual(fn.exceeded, ["params"])

    def test_function_loc_threshold(self) -> None:
        body = "\n".join(f"    x += {i}" for i in range(10))
        code = f"def long_fn(x):\n{body}\n    return x\n"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write_file(root, "loc_mod.py", code)
            report = run_audit(
                [root],
                thresholds=Thresholds(max_loc=8),
                display_root=root,
            )
            fn = report.functions[0]
            self.assertEqual(fn.loc, 12)
            self.assertEqual(fn.exceeded, ["loc"])

    def test_ignore_globs_and_default_ignores(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write_file(root, "app.py", "def ok():\n    return 1\n")
            self._write_file(
                root,
                "vendor/bad.py",
                "def too_many(a, b, c, d, e, f, g):\n    return a\n",
            )
            self._write_file(
                root,
                "__pycache__/cached.py",
                "def ignored_cache(a, b, c, d, e, f, g):\n    return a\n",
            )
            report = run_audit(
                [root],
                ignore_globs=["vendor/**"],
                display_root=root,
            )
            self.assertEqual(report.files_scanned, 1)
            self.assertEqual(report.total_functions, 1)
            self.assertTrue(report.passed)

    def test_syntax_error_produces_warning(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write_file(root, "broken.py", "def broken(:\n    pass\n")
            self._write_file(root, "good.py", "def ok():\n    return 1\n")
            report = run_audit([root], display_root=root)
            self.assertEqual(report.files_scanned, 1)
            self.assertEqual(len(report.warnings), 1)
            self.assertIn("broken.py", report.warnings[0])

    def test_format_text_and_verbose(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write_file(
                root,
                "mod.py",
                "def f(a, b, c):\n    if a:\n        return b\n    return c\n",
            )
            report = run_audit(
                [root],
                thresholds=Thresholds(max_params=2),
                display_root=root,
            )
            text = format_text(report, verbose=True)
            self.assertIn("PyMetrics Complexity Report", text)
            self.assertIn("Summary: FAIL", text)
            self.assertIn("Findings (exceeded thresholds):", text)
            self.assertIn("exceeded: params", text)
            self.assertIn("All Functions:", text)

    def test_format_json_structure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write_file(root, "mod.py", "def ok(x):\n    return x\n")
            report = run_audit([root], display_root=root)
            payload = json.loads(format_json(report))
            self.assertTrue(payload["summary"]["passed"])
            self.assertEqual(payload["summary"]["files_scanned"], 1)
            self.assertEqual(payload["summary"]["total_functions"], 1)
            self.assertEqual(payload["findings"], [])
            self.assertEqual(payload["functions"][0]["name"], "ok")

    def test_cli_exit_codes_and_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = self._write_file(
                root,
                "sample.py",
                "def fn(a, b, c):\n    if a:\n        if b:\n            return c\n    return 0\n",
            )
            stdout_pass = io.StringIO()
            with contextlib.redirect_stdout(stdout_pass):
                rc_pass = main([str(target), "--max-cc", "5", "--max-depth", "3"])
            self.assertEqual(rc_pass, 0)

            stdout_fail = io.StringIO()
            with contextlib.redirect_stdout(stdout_fail):
                rc_fail = main(
                    [str(target), "--max-depth", "1", "--format", "json"]
                )
            self.assertEqual(rc_fail, 1)
            data = json.loads(stdout_fail.getvalue())
            self.assertFalse(data["summary"]["passed"])
            self.assertEqual(data["findings"][0]["exceeded"], ["max_depth"])

            stderr_missing = io.StringIO()
            with contextlib.redirect_stderr(stderr_missing):
                rc_missing = main([str(root / "does_not_exist.py")])
            self.assertEqual(rc_missing, 2)

    def test_subprocess_module_entrypoint(self) -> None:
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        proc = subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                "pymetrics",
                "pymetrics",
                "--format",
                "json",
            ],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        self.assertIn(proc.returncode, (0, 1))
        payload = json.loads(proc.stdout)
        self.assertGreater(payload["summary"]["files_scanned"], 0)
        self.assertGreater(payload["summary"]["total_functions"], 0)


if __name__ == "__main__":
    unittest.main()
