"""Offline unit tests for secaudit."""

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

from secaudit.cli import main
from secaudit.reporter import format_json, format_text
from secaudit.scanner import Severity, scan_path, scan_source


class TestScannerRules(unittest.TestCase):
    def test_detects_eval_and_exec(self) -> None:
        code = (
            "import builtins\n"
            "x = eval('1 + 1')\n"
            "exec('print(1)')\n"
            "builtins.eval('2 + 2')\n"
        )
        findings = scan_source(code, "app.py")
        self.assertEqual(len(findings), 3)
        self.assertTrue(all(f.rule_id == "SEC001" for f in findings))
        self.assertTrue(all(f.severity == Severity.HIGH for f in findings))
        self.assertEqual([f.line for f in findings], [2, 3, 4])

    def test_detects_pickle_and_marshal_loads(self) -> None:
        code = (
            "import pickle\n"
            "import marshal as m\n"
            "from pickle import loads as ploads\n"
            "pickle.load(open('a.pkl', 'rb'))\n"
            "ploads(b'data')\n"
            "m.loads(b'data')\n"
            "m.load(open('b.mar', 'rb'))\n"
        )
        findings = scan_source(code, "deser.py")
        self.assertEqual(len(findings), 4)
        self.assertTrue(all(f.rule_id == "SEC002" for f in findings))
        self.assertEqual([f.line for f in findings], [4, 5, 6, 7])

    def test_detects_subprocess_shell_true_only(self) -> None:
        code = (
            "import subprocess\n"
            "from subprocess import Popen\n"
            "subprocess.run('ls -la', shell=True)\n"
            "Popen('id', shell=True)\n"
            "subprocess.run(['ls', '-la'], shell=False)\n"
            "subprocess.call(['echo', 'ok'])\n"
        )
        findings = scan_source(code, "proc.py")
        self.assertEqual(len(findings), 2)
        self.assertTrue(all(f.rule_id == "SEC003" for f in findings))
        self.assertEqual([f.line for f in findings], [3, 4])

    def test_detects_weak_hashes_and_allows_sha256(self) -> None:
        code = (
            "import hashlib\n"
            "from hashlib import sha1\n"
            "a = hashlib.md5(b'abc')\n"
            "b = sha1(b'abc')\n"
            "c = hashlib.new('MD5', b'abc')\n"
            "d = hashlib.new(name='sha1')\n"
            "ok1 = hashlib.sha256(b'abc')\n"
            "ok2 = hashlib.new('sha256', b'abc')\n"
        )
        findings = scan_source(code, "hashes.py")
        self.assertEqual(len(findings), 4)
        self.assertTrue(all(f.rule_id == "SEC004" for f in findings))
        self.assertTrue(all(f.severity == Severity.MEDIUM for f in findings))
        self.assertEqual([f.line for f in findings], [3, 4, 5, 6])

    def test_detects_tempfile_mktemp_and_allows_mkstemp(self) -> None:
        code = (
            "import tempfile\n"
            "from tempfile import mktemp\n"
            "p1 = tempfile.mktemp()\n"
            "p2 = mktemp(prefix='tmp_')\n"
            "fd, p3 = tempfile.mkstemp()\n"
        )
        findings = scan_source(code, "tmp.py")
        self.assertEqual(len(findings), 2)
        self.assertTrue(all(f.rule_id == "SEC005" for f in findings))
        self.assertEqual([f.line for f in findings], [3, 4])

    def test_detects_sql_dynamic_formatting_and_allows_parameterized(self) -> None:
        code = (
            "def query(cur, uid):\n"
            "    cur.execute(f'SELECT * FROM users WHERE id = {uid}')\n"
            "    cur.execute('SELECT * FROM users WHERE id = {}'.format(uid))\n"
            "    cur.execute('SELECT * FROM users WHERE id = %s' % uid)\n"
            "    cur.executemany('DELETE FROM users WHERE id = ' + uid, [])\n"
            "    cur.execute('SELECT * FROM users WHERE id = ?', (uid,))\n"
            "    cur.executemany('INSERT INTO t VALUES (?)', [(1,), (2,)])\n"
        )
        findings = scan_source(code, "db.py")
        self.assertEqual(len(findings), 4)
        self.assertTrue(all(f.rule_id == "SEC006" for f in findings))
        self.assertEqual([f.line for f in findings], [2, 3, 4, 5])


class TestSuppressions(unittest.TestCase):
    def test_inline_secaudit_ignore_suppresses_finding(self) -> None:
        code = (
            "eval('1')  # secaudit: ignore\n"
            "eval('2')\n"
        )
        findings = scan_source(code, "sup.py")
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].line, 2)

    def test_rule_specific_ignore_and_string_comment_not_ignored(self) -> None:
        code = (
            "import hashlib\n"
            "eval('1')  # secaudit: ignore[SEC001]\n"
            "hashlib.md5(b'x')  # secaudit: ignore[SEC001]\n"
            "s = '# secaudit: ignore'\n"
            "eval(s)\n"
        )
        findings = scan_source(code, "sup2.py")
        self.assertEqual(len(findings), 2)
        self.assertEqual([(f.rule_id, f.line) for f in findings], [("SEC004", 3), ("SEC001", 5)])


class TestReportersAndCLI(unittest.TestCase):
    def test_text_report_contains_rule_severity_file_and_line(self) -> None:
        findings = scan_source("eval('x')\n", "pkg/mod.py")
        text = format_text(findings, scanned_files=1)
        self.assertIn("pkg/mod.py:1:", text)
        self.assertIn("[HIGH]", text)
        self.assertIn("SEC001", text)
        self.assertIn("Scanned 1 file(s): 1 finding(s)", text)

    def test_json_report_structure(self) -> None:
        findings = scan_source("import hashlib\nhashlib.md5(b'a')\n", "pkg/h.py")
        raw = format_json(findings, scanned_files=1)
        data = json.loads(raw)
        self.assertEqual(data["tool"], "secaudit")
        self.assertEqual(data["summary"]["scanned_files"], 1)
        self.assertEqual(data["summary"]["total_findings"], 1)
        self.assertEqual(data["findings"][0]["rule_id"], "SEC004")
        self.assertEqual(data["findings"][0]["severity"], "medium")
        self.assertEqual(data["findings"][0]["file_path"], "pkg/h.py")
        self.assertEqual(data["findings"][0]["line"], 2)

    def test_fail_on_severity_threshold_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "sample.py"
            target.write_text("import hashlib\nhashlib.md5(b'abc')\n", encoding="utf-8")

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc_none = main([str(target)])
            self.assertEqual(rc_none, 0)

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc_high = main(["--fail-on", "high", str(target)])
            self.assertEqual(rc_high, 0)

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc_med = main(["--fail-on", "medium", "--format", "json", str(target)])
            self.assertEqual(rc_med, 1)
            parsed = json.loads(buf.getvalue())
            self.assertEqual(parsed["summary"]["total_findings"], 1)

    def test_recursive_package_scan_and_exclude(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            pkg = root / "mypkg"
            sub = pkg / "sub"
            ignored_dir = pkg / "vendor"
            pycache = pkg / "__pycache__"
            sub.mkdir(parents=True)
            ignored_dir.mkdir(parents=True)
            pycache.mkdir(parents=True)

            (pkg / "__init__.py").write_text("", encoding="utf-8")
            (sub / "a.py").write_text("eval('1')\n", encoding="utf-8")
            (ignored_dir / "b.py").write_text("eval('2')\n", encoding="utf-8")
            (pycache / "c.py").write_text("eval('3')\n", encoding="utf-8")

            findings, errors = scan_path([pkg], excluded_dirs=frozenset({"__pycache__", "vendor"}))
            self.assertEqual(errors, [])
            self.assertEqual(len(findings), 1)
            self.assertTrue(findings[0].file_path.endswith("a.py"))

    def test_syntax_error_and_missing_path_handling(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            bad = Path(tmpdir) / "broken.py"
            bad.write_text("def broken(:\n", encoding="utf-8")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = main(["--format", "json", str(bad)])
            self.assertEqual(rc, 0)
            data = json.loads(buf.getvalue())
            self.assertEqual(data["summary"]["error_count"], 1)
            self.assertIn("SyntaxError", data["errors"][0]["error"])

            err_buf = io.StringIO()
            with contextlib.redirect_stderr(err_buf):
                rc_missing = main([str(Path(tmpdir) / "does_not_exist.py")])
            self.assertEqual(rc_missing, 2)

    def test_cli_module_subprocess_execution(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            sample = Path(tmpdir) / "vuln.py"
            sample.write_text("import tempfile\ntempfile.mktemp()\n", encoding="utf-8")
            env = os.environ.copy()
            env["PYTHONDONTWRITEBYTECODE"] = "1"
            proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "secaudit",
                    "--format",
                    "json",
                    "--fail-on",
                    "medium",
                    str(sample),
                ],
                capture_output=True,
                text=True,
                env=env,
                check=False,
            )
            self.assertEqual(proc.returncode, 1)
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["findings"][0]["rule_id"], "SEC005")


if __name__ == "__main__":
    unittest.main()
