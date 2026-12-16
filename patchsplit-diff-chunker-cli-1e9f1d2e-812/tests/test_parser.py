"""Unit tests for patchsplit.parser."""

import unittest

from patchsplit.parser import parse_diff


class TestParser(unittest.TestCase):
    def test_parse_git_diff_multiple_files(self) -> None:
        diff = (
            "diff --git a/src/a.py b/src/a.py\n"
            "index 1111111..2222222 100644\n"
            "--- a/src/a.py\n"
            "+++ b/src/a.py\n"
            "@@ -1,2 +1,3 @@\n"
            " line1\n"
            "+line2\n"
            " line3\n"
            "diff --git a/src/b.py b/src/b.py\n"
            "new file mode 100644\n"
            "index 0000000..3333333\n"
            "--- /dev/null\n"
            "+++ b/src/b.py\n"
            "@@ -0,0 +1 @@\n"
            "+print('hi')\n"
        )
        files = parse_diff(diff)
        self.assertEqual(len(files), 2)
        self.assertEqual(files[0].old_path, "src/a.py")
        self.assertEqual(files[0].new_path, "src/a.py")
        self.assertEqual(len(files[0].hunks), 1)
        self.assertFalse(files[0].is_new_file)
        self.assertEqual(files[1].new_path, "src/b.py")
        self.assertIsNone(files[1].old_path)
        self.assertTrue(files[1].is_new_file)
        self.assertEqual(files[0].render() + files[1].render(), diff)

    def test_parse_plain_unified_diff_with_timestamps(self) -> None:
        diff = (
            "--- foo.txt\t2026-01-01 00:00:00\n"
            "+++ foo.txt\t2026-01-02 00:00:00\n"
            "@@ -1,2 +1,2 @@\n"
            "-old\n"
            "+new\n"
            " same\n"
        )
        files = parse_diff(diff)
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0].old_path, "foo.txt")
        self.assertEqual(files[0].new_path, "foo.txt")
        self.assertEqual(files[0].render(), diff)

    def test_deleted_dash_lines_inside_hunk_not_misread_as_header(self) -> None:
        diff = (
            "--- a/doc.md\n"
            "+++ b/doc.md\n"
            "@@ -1,3 +1,2 @@\n"
            " title\n"
            "--- subtitle\n"
            "+++ keep\n"
        )
        files = parse_diff(diff)
        self.assertEqual(len(files), 1)
        self.assertEqual(len(files[0].hunks), 1)
        self.assertEqual(files[0].render(), diff)

    def test_parse_binary_and_rename_diff(self) -> None:
        diff = (
            "diff --git a/old_name.bin b/new_name.bin\n"
            "similarity index 100%\n"
            "rename from old_name.bin\n"
            "rename to new_name.bin\n"
            "Binary files a/old_name.bin and b/new_name.bin differ\n"
        )
        files = parse_diff(diff)
        self.assertEqual(len(files), 1)
        self.assertTrue(files[0].is_binary)
        self.assertEqual(files[0].old_path, "old_name.bin")
        self.assertEqual(files[0].new_path, "new_name.bin")
        self.assertEqual(files[0].render(), diff)


if __name__ == "__main__":
    unittest.main()
