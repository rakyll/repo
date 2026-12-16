import io
import json
from pathlib import Path
import tempfile
import unittest

import applycheck


class ApplyCheckTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name) / "repo"
        self.repo.mkdir()
        self.patches_dir = Path(self._tmp.name) / "patches"
        self.patches_dir.mkdir()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _write_repo_file(self, rel: str, content: str) -> Path:
        p = self.repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return p

    def _write_patch(self, name: str, content: str) -> Path:
        p = self.patches_dir / name
        p.write_text(content, encoding="utf-8")
        return p

    def _run_cli(
        self, args: list[str], stdin_text: str = ""
    ) -> tuple[int, str, str]:
        out = io.StringIO()
        err = io.StringIO()
        inp = io.StringIO(stdin_text)
        code = applycheck.main(args, stdout=out, stderr=err, stdin=inp)
        return code, out.getvalue(), err.getvalue()

    def test_clean_modify_patch_returns_zero(self) -> None:
        self._write_repo_file("hello.py", "line1\nline2\nline3\n")
        patch = self._write_patch(
            "modify.patch",
            (
                "diff --git a/hello.py b/hello.py\n"
                "--- a/hello.py\n"
                "+++ b/hello.py\n"
                "@@ -1,3 +1,3 @@\n"
                " line1\n"
                "-line2\n"
                "+line2_updated\n"
                " line3\n"
            ),
        )
        code, out, err = self._run_cli(["--repo", str(self.repo), str(patch)])
        self.assertEqual(code, 0, err)
        self.assertIn("APPLICABLE", out)
        self.assertIn("[OK] modify: hello.py", out)

    def test_clean_new_file_patch_returns_zero(self) -> None:
        patch = self._write_patch(
            "new_file.patch",
            (
                "diff --git a/pkg/new_mod.py b/pkg/new_mod.py\n"
                "new file mode 100644\n"
                "--- /dev/null\n"
                "+++ b/pkg/new_mod.py\n"
                "@@ -0,0 +1,2 @@\n"
                "+def greet():\n"
                "+    return 'hi'\n"
            ),
        )
        code, out, _ = self._run_cli(
            ["--repo", str(self.repo), "--format", "json", str(patch)]
        )
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertTrue(data["applicable"])
        self.assertEqual(data["files"][0]["operation"], "add")
        self.assertEqual(data["files"][0]["status"], "applicable")

    def test_clean_delete_file_patch_returns_zero(self) -> None:
        self._write_repo_file("obsolete.txt", "old1\nold2\n")
        patch = self._write_patch(
            "delete.patch",
            (
                "diff --git a/obsolete.txt b/obsolete.txt\n"
                "deleted file mode 100644\n"
                "--- a/obsolete.txt\n"
                "+++ /dev/null\n"
                "@@ -1,2 +0,0 @@\n"
                "-old1\n"
                "-old2\n"
            ),
        )
        code, out, _ = self._run_cli(
            ["--repo", str(self.repo), "--format", "json", str(patch)]
        )
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertTrue(data["applicable"])
        self.assertEqual(data["files"][0]["operation"], "delete")

    def test_clean_rename_with_hunk_returns_zero(self) -> None:
        self._write_repo_file("old_name.py", "a = 1\nb = 2\n")
        patch = self._write_patch(
            "rename.patch",
            (
                "diff --git a/old_name.py b/new_name.py\n"
                "similarity index 80%\n"
                "rename from old_name.py\n"
                "rename to new_name.py\n"
                "--- a/old_name.py\n"
                "+++ b/new_name.py\n"
                "@@ -1,2 +1,2 @@\n"
                " a = 1\n"
                "-b = 2\n"
                "+b = 3\n"
            ),
        )
        code, out, _ = self._run_cli(
            ["--repo", str(self.repo), "--format", "json", str(patch)]
        )
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertTrue(data["applicable"])
        self.assertEqual(data["files"][0]["operation"], "rename")

    def test_new_file_collision_flagged(self) -> None:
        self._write_repo_file("news_summarizer/__init__.py", "# existing\n")
        patch = self._write_patch(
            "collision.patch",
            (
                "diff --git a/news_summarizer/__init__.py b/news_summarizer/__init__.py\n"
                "new file mode 100644\n"
                "--- /dev/null\n"
                "+++ b/news_summarizer/__init__.py\n"
                "@@ -0,0 +1 @@\n"
                "+# conflicting init\n"
            ),
        )
        code, out, _ = self._run_cli(
            ["--repo", str(self.repo), "--format", "json", str(patch)]
        )
        self.assertEqual(code, 1)
        data = json.loads(out)
        self.assertFalse(data["applicable"])
        self.assertEqual(data["collision_paths"], ["news_summarizer/__init__.py"])
        self.assertEqual(data["files"][0]["status"], "collision")

    def test_rename_destination_collision_flagged(self) -> None:
        self._write_repo_file("src.py", "x = 1\n")
        self._write_repo_file("dst.py", "y = 2\n")
        patch = self._write_patch(
            "rename_collision.patch",
            (
                "diff --git a/src.py b/dst.py\n"
                "rename from src.py\n"
                "rename to dst.py\n"
            ),
        )
        code, out, _ = self._run_cli(
            ["--repo", str(self.repo), "--format", "json", str(patch)]
        )
        self.assertEqual(code, 1)
        data = json.loads(out)
        self.assertEqual(data["collision_paths"], ["dst.py"])
        self.assertEqual(data["files"][0]["status"], "collision")

    def test_duplicate_new_file_in_same_patch_flagged(self) -> None:
        patch = self._write_patch(
            "dup.patch",
            (
                "diff --git a/dup.py b/dup.py\n"
                "new file mode 100644\n"
                "--- /dev/null\n"
                "+++ b/dup.py\n"
                "@@ -0,0 +1 @@\n"
                "+one\n"
                "diff --git a/dup.py b/dup.py\n"
                "new file mode 100644\n"
                "--- /dev/null\n"
                "+++ b/dup.py\n"
                "@@ -0,0 +1 @@\n"
                "+two\n"
            ),
        )
        code, out, _ = self._run_cli(
            ["--repo", str(self.repo), "--format", "json", str(patch)]
        )
        self.assertEqual(code, 1)
        data = json.loads(out)
        self.assertEqual(data["collision_paths"], ["dup.py"])
        self.assertTrue(data["files"][0]["applicable"])
        self.assertFalse(data["files"][1]["applicable"])

    def test_missing_target_on_modify_flagged(self) -> None:
        patch = self._write_patch(
            "missing_mod.patch",
            (
                "diff --git a/missing.py b/missing.py\n"
                "--- a/missing.py\n"
                "+++ b/missing.py\n"
                "@@ -1,1 +1,1 @@\n"
                "-old\n"
                "+new\n"
            ),
        )
        code, out, _ = self._run_cli(
            ["--repo", str(self.repo), "--format", "json", str(patch)]
        )
        self.assertEqual(code, 1)
        data = json.loads(out)
        self.assertEqual(data["files"][0]["status"], "missing_target")
        self.assertEqual(data["summary"]["missing_targets"], 1)

    def test_missing_target_on_delete_and_rename_flagged(self) -> None:
        patch = self._write_patch(
            "missing_del_ren.patch",
            (
                "diff --git a/gone.txt b/gone.txt\n"
                "deleted file mode 100644\n"
                "--- a/gone.txt\n"
                "+++ /dev/null\n"
                "@@ -1,1 +0,0 @@\n"
                "-bye\n"
                "diff --git a/no_src.txt b/no_dst.txt\n"
                "rename from no_src.txt\n"
                "rename to no_dst.txt\n"
            ),
        )
        code, out, _ = self._run_cli(
            ["--repo", str(self.repo), "--format", "json", str(patch)]
        )
        self.assertEqual(code, 1)
        data = json.loads(out)
        self.assertEqual(data["summary"]["missing_targets"], 2)

    def test_hunk_context_mismatch_reports_failing_line_numbers(self) -> None:
        self._write_repo_file(
            "app.py",
            "def f():\n    x = 1\n    y = 2\n    return x + y\n",
        )
        patch = self._write_patch(
            "mismatch.patch",
            (
                "diff --git a/app.py b/app.py\n"
                "--- a/app.py\n"
                "+++ b/app.py\n"
                "@@ -1,2 +1,2 @@\n"
                " def f():\n"
                "-    x = 1\n"
                "+    x = 10\n"
                "@@ -3,2 +3,2 @@\n"
                "     y = 999\n"
                "-    return x + y\n"
                "+    return x * y\n"
            ),
        )
        code, out, _ = self._run_cli(
            ["--repo", str(self.repo), "--format", "json", str(patch)]
        )
        self.assertEqual(code, 1)
        data = json.loads(out)
        self.assertEqual(data["files"][0]["status"], "hunk_mismatch")
        self.assertEqual(data["files"][0]["failing_hunk_lines"], [3])

    def test_hunk_exceeding_file_length_flagged(self) -> None:
        self._write_repo_file("short.txt", "only one line\n")
        patch = self._write_patch(
            "too_long.patch",
            (
                "diff --git a/short.txt b/short.txt\n"
                "--- a/short.txt\n"
                "+++ b/short.txt\n"
                "@@ -5,2 +5,2 @@\n"
                "-line5\n"
                "+line5_new\n"
                " line6\n"
            ),
        )
        code, out, _ = self._run_cli(
            ["--repo", str(self.repo), "--format", "json", str(patch)]
        )
        self.assertEqual(code, 1)
        data = json.loads(out)
        self.assertEqual(data["files"][0]["failing_hunk_lines"], [5])

    def test_multifile_patch_mixed_results_text_and_json(self) -> None:
        self._write_repo_file("ok.txt", "alpha\nbeta\n")
        self._write_repo_file("exists.txt", "already here\n")
        self._write_repo_file("bad_hunk.txt", "wrong\ncontent\n")
        patch = self._write_patch(
            "multi.patch",
            (
                "diff --git a/ok.txt b/ok.txt\n"
                "--- a/ok.txt\n"
                "+++ b/ok.txt\n"
                "@@ -1,2 +1,2 @@\n"
                " alpha\n"
                "-beta\n"
                "+gamma\n"
                "diff --git a/exists.txt b/exists.txt\n"
                "new file mode 100644\n"
                "--- /dev/null\n"
                "+++ b/exists.txt\n"
                "@@ -0,0 +1 @@\n"
                "+new\n"
                "diff --git a/bad_hunk.txt b/bad_hunk.txt\n"
                "--- a/bad_hunk.txt\n"
                "+++ b/bad_hunk.txt\n"
                "@@ -1,2 +1,2 @@\n"
                " expected\n"
                "-content\n"
                "+updated\n"
            ),
        )
        code_txt, out_txt, _ = self._run_cli(
            ["--repo", str(self.repo), "--format", "text", str(patch)]
        )
        self.assertEqual(code_txt, 1)
        self.assertIn("FAILED (1/3 files applicable)", out_txt)
        self.assertIn("collision_paths: exists.txt", out_txt)
        self.assertIn("failing hunk lines: 1", out_txt)

        code_json, out_json, _ = self._run_cli(
            ["--repo", str(self.repo), "--format", "json", str(patch)]
        )
        self.assertEqual(code_json, 1)
        data = json.loads(out_json)
        self.assertEqual(data["summary"]["total_files"], 3)
        self.assertEqual(data["summary"]["applicable_files"], 1)
        self.assertEqual(data["summary"]["failing_files"], 2)
        self.assertEqual(data["summary"]["collisions"], 1)
        self.assertEqual(data["summary"]["hunk_mismatches"], 1)

    def test_stdin_patch_input_supported(self) -> None:
        self._write_repo_file("stdin.txt", "hello\n")
        patch_text = (
            "diff --git a/stdin.txt b/stdin.txt\n"
            "--- a/stdin.txt\n"
            "+++ b/stdin.txt\n"
            "@@ -1,1 +1,1 @@\n"
            "-hello\n"
            "+world\n"
        )
        code, out, _ = self._run_cli(
            ["--repo", str(self.repo), "--format", "json", "-"],
            stdin_text=patch_text,
        )
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["patch"], "<stdin>")
        self.assertTrue(data["applicable"])

    def test_plain_unified_diff_with_timestamps_and_no_newline(self) -> None:
        self._write_repo_file("plain.txt", "foo\nbar")
        patch = self._write_patch(
            "plain.patch",
            (
                "--- plain.txt\t2026-01-01 00:00:00\n"
                "+++ plain.txt\t2026-01-01 00:01:00\n"
                "@@ -1,2 +1,2 @@\n"
                " foo\n"
                "-bar\n"
                "\\ No newline at end of file\n"
                "+baz\n"
                "\\ No newline at end of file\n"
            ),
        )
        code, out, _ = self._run_cli(
            ["--repo", str(self.repo), "--format", "json", str(patch)]
        )
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertTrue(data["applicable"])

    def test_error_cases_and_path_traversal_return_one(self) -> None:
        # Missing repo
        code1, _, err1 = self._run_cli(
            ["--repo", str(self.repo / "nope"), "missing.patch"]
        )
        self.assertEqual(code1, 1)
        self.assertIn("does not exist", err1)

        # Missing patch file (JSON)
        code2, out2, _ = self._run_cli(
            ["--repo", str(self.repo), "--format", "json", "nope.patch"]
        )
        self.assertEqual(code2, 1)
        self.assertIn("error", json.loads(out2))

        # Path traversal attempt
        traversal_patch = self._write_patch(
            "escape.patch",
            (
                "diff --git a/../escape.txt b/../escape.txt\n"
                "new file mode 100644\n"
                "--- /dev/null\n"
                "+++ b/../escape.txt\n"
                "@@ -0,0 +1 @@\n"
                "+bad\n"
            ),
        )
        code3, out3, _ = self._run_cli(
            ["--repo", str(self.repo), "--format", "json", str(traversal_patch)]
        )
        self.assertEqual(code3, 1)
        self.assertEqual(json.loads(out3)["files"][0]["status"], "invalid_path")


if __name__ == "__main__":
    unittest.main()
