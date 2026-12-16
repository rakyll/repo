"""Unit tests for the FlakeGuard AST scanner."""

import tempfile
import unittest
from pathlib import Path

from flakeguard.scanner import scan_paths, scan_source


class TestFlakeScanner(unittest.TestCase):
    def test_detects_time_sleep_and_aliased_import(self) -> None:
        source = (
            "import time\n"
            "from time import sleep as snooze\n"
            "def test_wait():\n"
            "    time.sleep(0.5)\n"
            "    snooze(1)\n"
        )
        findings = scan_source(source, "test_sleep.py")
        self.assertEqual(len(findings), 2)
        self.assertTrue(all(f.rule_id == "FG001" for f in findings))
        self.assertTrue(all(f.severity == "error" for f in findings))
        self.assertEqual([f.line for f in findings], [4, 5])

    def test_detects_unseeded_random_usage(self) -> None:
        source = (
            "import random\n"
            "from random import choice\n"
            "def test_rand():\n"
            "    x = random.randint(1, 10)\n"
            "    y = choice(['a', 'b'])\n"
            "    rng = random.Random()\n"
            "    random.seed()\n"
        )
        findings = scan_source(source, "test_rand.py")
        self.assertEqual(len(findings), 4)
        self.assertTrue(all(f.rule_id == "FG002" for f in findings))
        self.assertTrue(all(f.severity == "warning" for f in findings))
        self.assertEqual([f.line for f in findings], [4, 5, 6, 7])

    def test_seeded_random_is_not_flagged(self) -> None:
        source = (
            "import random\n"
            "def test_seeded():\n"
            "    random.seed(42)\n"
            "    val = random.randint(1, 10)\n"
            "    rng = random.Random(123)\n"
            "    return val, rng.random()\n"
        )
        findings = scan_source(source, "test_seeded.py")
        self.assertEqual(findings, [])

    def test_detects_wall_clock_time_and_datetime_calls(self) -> None:
        source = (
            "import time\n"
            "import datetime\n"
            "from datetime import datetime as dt, date\n"
            "def test_clock():\n"
            "    t1 = time.time()\n"
            "    t2 = time.time_ns()\n"
            "    t3 = time.localtime()\n"
            "    d1 = datetime.datetime.now()\n"
            "    d2 = dt.utcnow()\n"
            "    d3 = dt.today()\n"
            "    d4 = date.today()\n"
        )
        findings = scan_source(source, "test_clock.py")
        self.assertEqual(len(findings), 7)
        self.assertTrue(all(f.rule_id == "FG003" for f in findings))
        self.assertTrue(all(f.severity == "warning" for f in findings))
        self.assertEqual([f.line for f in findings], [5, 6, 7, 8, 9, 10, 11])

    def test_deterministic_gmtime_with_timestamp_is_allowed(self) -> None:
        source = (
            "import time\n"
            "def test_epoch():\n"
            "    return time.gmtime(0), time.ctime(0)\n"
        )
        findings = scan_source(source, "test_epoch.py")
        self.assertEqual(findings, [])

    def test_detects_unmocked_network_calls(self) -> None:
        source = (
            "import urllib.request\n"
            "import http.client\n"
            "import socket\n"
            "def test_net():\n"
            "    urllib.request.urlopen('https://example.com')\n"
            "    http.client.HTTPConnection('example.com')\n"
            "    socket.socket()\n"
            "    socket.create_connection(('example.com', 80))\n"
        )
        findings = scan_source(source, "test_net.py")
        self.assertEqual(len(findings), 4)
        self.assertTrue(all(f.rule_id == "FG004" for f in findings))
        self.assertTrue(all(f.severity == "error" for f in findings))

    def test_mocked_network_calls_are_not_flagged(self) -> None:
        source = (
            "import urllib.request\n"
            "import socket\n"
            "from unittest import mock\n"
            "from unittest.mock import patch\n"
            "@patch('urllib.request.urlopen')\n"
            "def test_patched_decorator(mock_open):\n"
            "    urllib.request.urlopen('https://example.com')\n"
            "def test_patched_context():\n"
            "    with mock.patch('socket.socket'):\n"
            "        socket.socket()\n"
        )
        findings = scan_source(source, "test_net_mocked.py")
        self.assertEqual(findings, [])

    def test_detects_unmocked_subprocess_and_shell_calls(self) -> None:
        source = (
            "import os\n"
            "import subprocess\n"
            "from subprocess import Popen\n"
            "def test_subproc():\n"
            "    subprocess.run(['echo', 'hi'])\n"
            "    Popen(['ls'])\n"
            "    os.system('echo hi')\n"
            "    os.popen('ls')\n"
        )
        findings = scan_source(source, "test_subproc.py")
        self.assertEqual(len(findings), 4)
        self.assertTrue(all(f.rule_id == "FG005" for f in findings))
        self.assertTrue(all(f.severity == "error" for f in findings))

    def test_mocked_subprocess_via_patch_and_monkeypatch(self) -> None:
        source = (
            "import subprocess\n"
            "from unittest.mock import patch\n"
            "def test_with_patch():\n"
            "    with patch('subprocess.run'):\n"
            "        subprocess.run(['echo', 'ok'])\n"
            "def test_with_monkeypatch(monkeypatch):\n"
            "    monkeypatch.setattr(subprocess, 'run', lambda *a, **k: None)\n"
            "    subprocess.run(['echo', 'ok'])\n"
        )
        findings = scan_source(source, "test_subproc_mocked.py")
        self.assertEqual(findings, [])

    def test_inline_ignore_all_and_specific_rules(self) -> None:
        source = (
            "import time\n"
            "import random\n"
            "def test_ignores():\n"
            "    time.sleep(0.1)  # flakeguard: ignore\n"
            "    random.randint(1, 5)  # flakeguard: ignore[FG002]\n"
            "    time.sleep(0.2)  # flakeguard: ignore[FG002]\n"
            "    msg = '# flakeguard: ignore'\n"
            "    time.sleep(0.3)\n"
        )
        findings = scan_source(source, "test_ignores.py")
        self.assertEqual([f.line for f in findings], [6, 8])
        self.assertEqual([f.rule_id for f in findings], ["FG001", "FG001"])

    def test_scan_paths_directory_skips_pycache(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "test_a.py").write_text("import time\ntime.sleep(1)\n", encoding="utf-8")
            sub = root / "nested"
            sub.mkdir()
            (sub / "test_b.py").write_text("import random\nrandom.random()\n", encoding="utf-8")
            pycache = root / "__pycache__"
            pycache.mkdir()
            (pycache / "ignored.py").write_text("import time\ntime.sleep(1)\n", encoding="utf-8")

            result = scan_paths([root])
            self.assertEqual(result.files_scanned, 2)
            self.assertEqual(len(result.findings), 2)
            self.assertEqual([f.rule_id for f in result.findings], ["FG001", "FG002"])


if __name__ == "__main__":
    unittest.main()
