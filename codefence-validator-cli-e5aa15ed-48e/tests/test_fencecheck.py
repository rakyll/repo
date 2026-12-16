"""Offline unit tests for fencecheck."""

from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from fencecheck.cli import main
from fencecheck.parser import parse_fenced_blocks
from fencecheck.validators import validate_block


class ParserTests(unittest.TestCase):
    def test_parses_backtick_and_tilde_fences_with_line_numbers(self) -> None:
        md = (
            "# Title\n"
            "\n"
            "```python title='demo'\n"
            "x = 1\n"
            "```\n"
            "\n"
            "~~~json\n"
            "{\"ok\": true}\n"
            "~~~\n"
        )
        blocks = parse_fenced_blocks(md, file_path="doc.md")
        self.assertEqual(len(blocks), 2)

        self.assertEqual(blocks[0].lang, "python")
        self.assertEqual(blocks[0].start_line, 3)
        self.assertEqual(blocks[0].content_start_line, 4)
        self.assertEqual(blocks[0].end_line, 5)
        self.assertEqual(blocks[0].code, "x = 1")

        self.assertEqual(blocks[1].lang, "json")
        self.assertEqual(blocks[1].start_line, 7)
        self.assertEqual(blocks[1].content_start_line, 8)
        self.assertEqual(blocks[1].end_line, 9)

    def test_nested_shorter_fence_does_not_close_outer_fence(self) -> None:
        md = (
            "````python\n"
            "s = '''\n"
            "```\n"
            "'''\n"
            "````\n"
        )
        blocks = parse_fenced_blocks(md, file_path="nested.md")
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0].end_line, 5)
        self.assertIn("```", blocks[0].code)

    def test_indented_fence_strips_only_fence_indent(self) -> None:
        md = (
            "- item:\n"
            "  ```python\n"
            "  if True:\n"
            "      pass\n"
            "  ```\n"
        )
        blocks = parse_fenced_blocks(md, file_path="list.md")
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0].code, "if True:\n    pass")
        self.assertEqual(validate_block(blocks[0]), [])


class ValidatorTests(unittest.TestCase):
    def test_valid_python_and_py_blocks_pass(self) -> None:
        md = "```python\na = 1 + 2\n```\n\n```py\ndef f():\n    return 42\n```\n"
        for block in parse_fenced_blocks(md, "ok.md"):
            self.assertEqual(validate_block(block), [])

    def test_invalid_python_reports_exact_file_and_line(self) -> None:
        md = (
            "# Header\n"
            "\n"
            "```python\n"
            "x = 1\n"
            "def broken(:\n"
            "    pass\n"
            "```\n"
        )
        blocks = parse_fenced_blocks(md, "guide.md")
        diags = validate_block(blocks[0])
        self.assertEqual(len(diags), 1)
        self.assertEqual(diags[0].file, "guide.md")
        self.assertEqual(diags[0].line, 5)
        self.assertEqual(diags[0].lang, "python")
        self.assertIn("guide.md:5", diags[0].format_text())

    def test_valid_and_invalid_json_line_numbers(self) -> None:
        md = (
            "```json\n"
            "{\"valid\": [1, 2, 3]}\n"
            "```\n"
            "\n"
            "```json\n"
            "{\n"
            "  \"a\": 1,\n"
            "  \"b\": \n"
            "}\n"
            "```\n"
        )
        blocks = parse_fenced_blocks(md, "cfg.md")
        self.assertEqual(validate_block(blocks[0]), [])
        diags = validate_block(blocks[1])
        self.assertEqual(len(diags), 1)
        self.assertEqual(diags[0].file, "cfg.md")
        self.assertEqual(diags[0].line, 9)
        self.assertEqual(diags[0].validator, "json")

    def test_valid_ini_and_cfg_blocks_pass(self) -> None:
        md = (
            "```ini\n"
            "[section]\n"
            "key = value\n"
            "```\n"
            "\n"
            "```cfg\n"
            "[app]\n"
            "debug = false\n"
            "```\n"
        )
        for block in parse_fenced_blocks(md, "settings.md"):
            self.assertEqual(validate_block(block), [])

    def test_invalid_ini_reports_exact_file_and_line(self) -> None:
        md = (
            "Intro\n"
            "```ini\n"
            "orphan_key = 1\n"
            "```\n"
        )
        blocks = parse_fenced_blocks(md, "bad_ini.md")
        diags = validate_block(blocks[0])
        self.assertEqual(len(diags), 1)
        self.assertEqual(diags[0].file, "bad_ini.md")
        self.assertEqual(diags[0].line, 3)
        self.assertEqual(diags[0].validator, "ini")

    def test_unsupported_languages_are_skipped(self) -> None:
        md = (
            "```bash\n"
            "if [ broken\n"
            "```\n"
            "\n"
            "```\n"
            "not valid python or json {{{\n"
            "```\n"
        )
        for block in parse_fenced_blocks(md, "misc.md"):
            self.assertEqual(validate_block(block), [])


class CLITests(unittest.TestCase):
    def _run_cli(self, argv: list[str]) -> tuple[int, str]:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = main(argv)
        return code, buf.getvalue()

    def test_cli_returns_zero_when_all_blocks_valid(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            doc = Path(tmp) / "valid.md"
            doc.write_text("```python\nx = 10\n```\n", encoding="utf-8")
            code, out = self._run_cli([str(doc)])
            self.assertEqual(code, 0)
            self.assertIn("0 diagnostic(s)", out)

    def test_cli_returns_one_on_validation_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            doc = Path(tmp) / "broken.md"
            doc.write_text("```json\n{bad}\n```\n", encoding="utf-8")
            code, out = self._run_cli([str(doc)])
            self.assertEqual(code, 1)
            self.assertIn(f"{doc.as_posix()}:2", out)

    def test_cli_lang_filter_skips_unselected_languages(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            doc = Path(tmp) / "mixed.md"
            doc.write_text(
                "```python\nx = 1\n```\n\n```json\n{invalid}\n```\n",
                encoding="utf-8",
            )
            code, out = self._run_cli([str(doc), "--lang", "python"])
            self.assertEqual(code, 0)
            self.assertIn("1 block(s)", out)

            code_json, _ = self._run_cli([str(doc), "--lang", "py,json"])
            self.assertEqual(code_json, 1)

    def test_cli_ignore_glob_skips_matching_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            drafts = root / "drafts"
            drafts.mkdir()
            (drafts / "wip.md").write_text("```python\ndef x(:\n```\n", encoding="utf-8")
            (root / "ok.md").write_text("```python\nx = 1\n```\n", encoding="utf-8")

            code, out = self._run_cli([str(root), "--ignore", "*/drafts/*"])
            self.assertEqual(code, 0)
            self.assertIn("Checked 1 file(s)", out)

    def test_cli_json_format_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            doc = Path(tmp) / "err.md"
            doc.write_text("```ini\nno_section = 1\n```\n", encoding="utf-8")
            code, out = self._run_cli([str(doc), "--format", "json"])
            self.assertEqual(code, 1)
            payload = json.loads(out)
            self.assertEqual(payload["files_checked"], 1)
            self.assertEqual(payload["blocks_checked"], 1)
            self.assertEqual(payload["error_count"], 1)
            self.assertEqual(payload["diagnostics"][0]["line"], 2)
            self.assertEqual(payload["diagnostics"][0]["validator"], "ini")

    def test_cli_missing_path_returns_one(self) -> None:
        code, out = self._run_cli(["/nonexistent/path/to/file.md", "--format", "json"])
        self.assertEqual(code, 1)
        payload = json.loads(out)
        self.assertEqual(payload["error_count"], 1)
        self.assertTrue(payload["errors"])

    def test_readme_self_check_passes(self) -> None:
        readme = Path(__file__).resolve().parent.parent / "README.md"
        code, out = self._run_cli([str(readme)])
        self.assertEqual(code, 0, msg=out)


if __name__ == "__main__":
    unittest.main()
