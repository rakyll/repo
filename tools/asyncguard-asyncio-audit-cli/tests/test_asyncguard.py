"""Offline unit tests for AsyncGuard."""

from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from asyncguard.cli import main
from asyncguard.reporter import format_report
from asyncguard.scanner import scan_path, scan_source


class TestBlockingCalls(unittest.TestCase):
    def test_detects_time_sleep_in_async_def(self) -> None:
        src = (
            "import time\n"
            "async def worker():\n"
            "    time.sleep(1)\n"
        )
        findings = scan_source(src)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].rule, "blocking-call")
        self.assertEqual(findings[0].symbol, "time.sleep")

    def test_detects_aliased_sleep_and_subprocess(self) -> None:
        src = (
            "from time import sleep as pause\n"
            "import subprocess as sp\n"
            "async def run_job():\n"
            "    pause(0.5)\n"
            "    sp.run(['echo', 'hi'])\n"
        )
        findings = scan_source(src)
        self.assertEqual(len(findings), 2)
        self.assertEqual([f.symbol for f in findings], ["time.sleep", "subprocess.run"])

    def test_detects_requests_urllib_and_open_in_async_def(self) -> None:
        src = (
            "import requests\n"
            "import urllib.request\n"
            "async def fetch():\n"
            "    r = requests.get('https://example.com')\n"
            "    u = urllib.request.urlopen('https://example.com')\n"
            "    f = open('data.txt', 'r')\n"
            "    return r, u, f\n"
        )
        findings = scan_source(src)
        self.assertEqual(len(findings), 3)
        self.assertEqual(
            [f.symbol for f in findings],
            ["requests.get", "urllib.request.urlopen", "open"],
        )

    def test_ignores_blocking_calls_in_sync_def_and_to_thread(self) -> None:
        src = (
            "import asyncio\n"
            "import time\n"
            "def sync_helper():\n"
            "    time.sleep(1)\n"
            "    return open('a.txt')\n"
            "async def ok():\n"
            "    def inner():\n"
            "        time.sleep(1)\n"
            "    await asyncio.to_thread(time.sleep, 1)\n"
            "    await asyncio.to_thread(inner)\n"
        )
        findings = scan_source(src)
        self.assertEqual(findings, [])


class TestUnawaitedCoroutines(unittest.TestCase):
    def test_detects_unawaited_local_async_def(self) -> None:
        src = (
            "async def compute():\n"
            "    return 42\n"
            "async def caller():\n"
            "    compute()\n"
        )
        findings = scan_source(src)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].rule, "unawaited-coroutine")
        self.assertEqual(findings[0].symbol, "compute")

    def test_detects_unawaited_asyncio_sleep(self) -> None:
        src = (
            "import asyncio\n"
            "async def caller():\n"
            "    asyncio.sleep(1)\n"
        )
        findings = scan_source(src)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].rule, "unawaited-coroutine")
        self.assertEqual(findings[0].symbol, "asyncio.sleep")

    def test_allows_awaited_returned_yielded_and_passed_coroutines(self) -> None:
        src = (
            "import asyncio\n"
            "async def work():\n"
            "    return 1\n"
            "async def ok_await():\n"
            "    await work()\n"
            "    t = asyncio.create_task(work())\n"
            "    await asyncio.gather(work(), asyncio.sleep(0))\n"
            "    return t\n"
            "def ok_return():\n"
            "    return work()\n"
            "async def ok_var():\n"
            "    coro = work()\n"
            "    return await coro\n"
        )
        findings = scan_source(src)
        self.assertEqual(findings, [])

    def test_detects_unawaited_async_method_on_self(self) -> None:
        src = (
            "class Service:\n"
            "    async def ping(self):\n"
            "        return 'pong'\n"
            "    async def run(self):\n"
            "        self.ping()\n"
        )
        findings = scan_source(src)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].rule, "unawaited-coroutine")
        self.assertEqual(findings[0].symbol, "self.ping")


class TestBareCreateTask(unittest.TestCase):
    def test_detects_bare_asyncio_create_task_and_imported_create_task(self) -> None:
        src = (
            "import asyncio\n"
            "from asyncio import create_task\n"
            "async def bg():\n"
            "    return 1\n"
            "async def main():\n"
            "    asyncio.create_task(bg())\n"
            "    create_task(bg())\n"
        )
        findings = scan_source(src)
        self.assertEqual(len(findings), 2)
        self.assertTrue(all(f.rule == "bare-create-task" for f in findings))

    def test_allows_stored_or_taskgroup_create_task(self) -> None:
        src = (
            "import asyncio\n"
            "async def bg():\n"
            "    return 1\n"
            "async def main():\n"
            "    tasks = set()\n"
            "    t = asyncio.create_task(bg())\n"
            "    tasks.add(asyncio.create_task(bg()))\n"
            "    async with asyncio.TaskGroup() as tg:\n"
            "        tg.create_task(bg())\n"
            "    return t\n"
        )
        findings = scan_source(src)
        self.assertEqual(findings, [])


class TestScannerAndCLI(unittest.TestCase):
    def test_directory_scan_skips_pycache_and_records_syntax_errors(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "good.py").write_text("async def ok():\n    return 1\n", encoding="utf-8")
            (root / "bad.py").write_text(
                "import time\nasync def f():\n    time.sleep(1)\n", encoding="utf-8"
            )
            (root / "broken.py").write_text("def oops(:\n", encoding="utf-8")
            pycache = root / "__pycache__"
            pycache.mkdir()
            (pycache / "cached.py").write_text(
                "import time\nasync def g():\n    time.sleep(1)\n", encoding="utf-8"
            )

            result = scan_path(root)
            self.assertEqual(result.files_scanned, 2)
            self.assertEqual(len(result.findings), 1)
            self.assertEqual(len(result.errors), 1)
            self.assertIn("SyntaxError", result.errors[0])

    def test_cli_text_json_and_strict_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "sample.py"
            target.write_text(
                "import time\nasync def f():\n    time.sleep(1)\n", encoding="utf-8"
            )

            buf_non_strict = io.StringIO()
            with contextlib.redirect_stdout(buf_non_strict):
                code = main(["--format", "text", str(target)])
            self.assertEqual(code, 0)
            self.assertIn("[blocking-call]", buf_non_strict.getvalue())

            buf_strict = io.StringIO()
            with contextlib.redirect_stdout(buf_strict):
                code_strict = main(["--format", "json", "--strict", str(target)])
            self.assertEqual(code_strict, 1)
            data = json.loads(buf_strict.getvalue())
            self.assertEqual(data["files_scanned"], 1)
            self.assertEqual(data["issue_count"], 1)
            self.assertEqual(data["findings"][0]["rule"], "blocking-call")

    def test_cli_clean_strict_returns_zero_and_missing_path_returns_two(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            clean_file = Path(tmpdir) / "clean.py"
            clean_file.write_text(
                "import asyncio\nasync def f():\n    await asyncio.sleep(0)\n",
                encoding="utf-8",
            )
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = main(["--strict", str(clean_file)])
            self.assertEqual(code, 0)
            self.assertIn("No asyncio issues found", buf.getvalue())

            err_buf = io.StringIO()
            with contextlib.redirect_stderr(err_buf):
                missing_code = main([str(Path(tmpdir) / "does_not_exist.py")])
            self.assertEqual(missing_code, 2)

    def test_reporter_rejects_unknown_format(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            clean_file = Path(tmpdir) / "clean.py"
            clean_file.write_text("x = 1\n", encoding="utf-8")
            result = scan_path(clean_file)
            with self.assertRaises(ValueError):
                format_report(result, fmt="xml")


if __name__ == "__main__":
    unittest.main()
