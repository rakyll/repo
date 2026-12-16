"""Offline unit tests for errguard."""

from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from errguard.cli import main
from errguard.scanner import (
    RULE_BARE_EXCEPT,
    RULE_BROAD_EXCEPT,
    RULE_RAISE_WITHOUT_FROM,
    RULE_SWALLOWED_EXCEPT,
    scan_source,
)


class TestErrGuardScanner(unittest.TestCase):
    """Tests for AST scanning rules in errguard.scanner."""

    def test_detects_bare_except(self) -> None:
        code = (
            "try:\n"
            "    do_work()\n"
            "except:\n"
            "    handle_error()\n"
        )
        findings = scan_source(code, path="sample.py")
        self.assertEqual([f.rule for f in findings], [RULE_BARE_EXCEPT])
        self.assertEqual(findings[0].line, 3)

    def test_detects_swallowed_pass(self) -> None:
        code = (
            "try:\n"
            "    do_work()\n"
            "except ValueError:\n"
            "    pass\n"
        )
        findings = scan_source(code, path="sample.py")
        self.assertEqual([f.rule for f in findings], [RULE_SWALLOWED_EXCEPT])

    def test_detects_swallowed_continue(self) -> None:
        code = (
            "for item in items:\n"
            "    try:\n"
            "        process(item)\n"
            "    except KeyError:\n"
            "        continue\n"
        )
        findings = scan_source(code, path="sample.py")
        self.assertEqual([f.rule for f in findings], [RULE_SWALLOWED_EXCEPT])

    def test_detects_broad_except_without_logging_or_reraise(self) -> None:
        code = (
            "try:\n"
            "    do_work()\n"
            "except Exception:\n"
            "    fallback = 1\n"
        )
        findings = scan_source(code, path="sample.py")
        self.assertEqual([f.rule for f in findings], [RULE_BROAD_EXCEPT])

    def test_detects_broad_base_exception_without_logging_or_reraise(self) -> None:
        code = (
            "try:\n"
            "    do_work()\n"
            "except BaseException as exc:\n"
            "    cleanup(exc)\n"
        )
        findings = scan_source(code, path="sample.py")
        self.assertEqual([f.rule for f in findings], [RULE_BROAD_EXCEPT])

    def test_allows_broad_except_with_logging_or_print_or_warn(self) -> None:
        code = (
            "import logging\n"
            "import warnings\n"
            "try:\n"
            "    a()\n"
            "except Exception as exc:\n"
            "    logging.error('failed: %s', exc)\n"
            "try:\n"
            "    b()\n"
            "except Exception as exc:\n"
            "    warnings.warn(str(exc))\n"
            "try:\n"
            "    c()\n"
            "except Exception as exc:\n"
            "    print(exc)\n"
        )
        findings = scan_source(code, path="sample.py")
        self.assertEqual(findings, [])

    def test_allows_broad_except_with_bare_reraise(self) -> None:
        code = (
            "try:\n"
            "    do_work()\n"
            "except Exception:\n"
            "    cleanup()\n"
            "    raise\n"
        )
        findings = scan_source(code, path="sample.py")
        self.assertEqual(findings, [])

    def test_detects_raise_without_from_inside_except(self) -> None:
        code = (
            "try:\n"
            "    do_work()\n"
            "except ValueError:\n"
            "    raise RuntimeError('boom')\n"
        )
        findings = scan_source(code, path="sample.py")
        self.assertEqual([f.rule for f in findings], [RULE_RAISE_WITHOUT_FROM])
        self.assertEqual(findings[0].line, 4)

    def test_allows_raise_with_from_and_ignores_nested_def_raise(self) -> None:
        code = (
            "try:\n"
            "    do_work()\n"
            "except ValueError as err:\n"
            "    def helper():\n"
            "        raise KeyError('inside nested function')\n"
            "    raise RuntimeError('wrapped') from err\n"
            "try:\n"
            "    other_work()\n"
            "except TypeError:\n"
            "    raise RuntimeError('suppressed') from None\n"
        )
        findings = scan_source(code, path="sample.py")
        self.assertEqual(findings, [])

    def test_clean_specific_exception_handling(self) -> None:
        code = (
            "try:\n"
            "    value = int(raw)\n"
            "except ValueError:\n"
            "    value = 0\n"
        )
        findings = scan_source(code, path="clean.py")
        self.assertEqual(findings, [])


class TestErrGuardCLI(unittest.TestCase):
    """Tests for CLI flags, output formats, ignore globs, and exit codes."""

    def test_cli_exit_code_zero_when_clean(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            clean_file = Path(tmp) / "ok.py"
            clean_file.write_text(
                "try:\n    x = 1\nexcept ValueError:\n    x = 2\n",
                encoding="utf-8",
            )
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                code = main([str(clean_file)])
            self.assertEqual(code, 0)
            self.assertIn("found 0 issue(s)", stdout.getvalue())

    def test_cli_exit_code_one_and_text_format(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad_file = Path(tmp) / "bad.py"
            bad_file.write_text(
                "try:\n    x = 1\nexcept:\n    pass\n",
                encoding="utf-8",
            )
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                code = main([str(bad_file), "--format", "text"])
            self.assertEqual(code, 1)
            output = stdout.getvalue()
            self.assertIn(RULE_BARE_EXCEPT, output)
            self.assertIn(RULE_SWALLOWED_EXCEPT, output)
            self.assertIn("bad.py:3:1:", output)

    def test_cli_json_format(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad_file = Path(tmp) / "bad.py"
            bad_file.write_text(
                "try:\n    x = 1\nexcept ValueError:\n    raise RuntimeError('x')\n",
                encoding="utf-8",
            )
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                code = main([str(bad_file), "--format", "json"])
            self.assertEqual(code, 1)
            payload = json.loads(stdout.getvalue())
            self.assertEqual(payload["files_scanned"], 1)
            self.assertEqual(payload["findings_count"], 1)
            self.assertEqual(payload["findings"][0]["rule"], RULE_RAISE_WITHOUT_FROM)

    def test_cli_ignore_globs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "good.py").write_text("x = 1\n", encoding="utf-8")
            ignored_dir = root / "ignored_pkg"
            ignored_dir.mkdir()
            (ignored_dir / "bad.py").write_text(
                "try:\n    x = 1\nexcept:\n    pass\n",
                encoding="utf-8",
            )
            (root / "skip_me.py").write_text(
                "try:\n    x = 1\nexcept:\n    pass\n",
                encoding="utf-8",
            )
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                code = main(
                    [
                        str(root),
                        "--ignore",
                        "ignored_pkg",
                        "--ignore",
                        "skip_*.py",
                        "--format",
                        "json",
                    ]
                )
            self.assertEqual(code, 0)
            payload = json.loads(stdout.getvalue())
            self.assertEqual(payload["files_scanned"], 1)
            self.assertEqual(payload["findings_count"], 0)


if __name__ == "__main__":
    unittest.main()
