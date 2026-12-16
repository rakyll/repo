"""Unit tests for patchsplit.chunker."""

import unittest

from patchsplit.chunker import chunk_diffs
from patchsplit.parser import parse_diff


class TestChunker(unittest.TestCase):
    def test_packs_multiple_small_files_into_chunks_under_max_kb(self) -> None:
        file_template = (
            "diff --git a/f{i}.py b/f{i}.py\n"
            "--- a/f{i}.py\n"
            "+++ b/f{i}.py\n"
            "@@ -1,2 +1,2 @@\n"
            "-old_{pad}\n"
            "+new_{pad}\n"
        )
        pad = "x" * 200
        diff = "".join(file_template.format(i=i, pad=pad) for i in range(4))
        parsed = parse_diff(diff)

        # Each file diff is ~500 bytes; 1 KiB = 1024 bytes fits 2 files per chunk.
        chunks = chunk_diffs(parsed, max_kb=1.0)
        self.assertEqual(len(chunks), 2)
        for ch in chunks:
            self.assertLessEqual(ch.size_bytes, 1024)
            self.assertFalse(ch.oversized)
        self.assertEqual(chunks[0].files, ["f0.py", "f1.py"])
        self.assertEqual(chunks[1].files, ["f2.py", "f3.py"])

    def test_splits_multi_hunk_file_preserving_headers_and_adjusting_offsets(self) -> None:
        hunk1 = "@@ -1,2 +1,4 @@\n a\n+b1\n+b2\n c\n" + "".join(
            f"+extra1_{i}_" + ("y" * 40) + "\n" for i in range(6)
        )
        # Fix hunk1 new_count to match actual lines (2 context + 8 added = 10)
        hunk1 = "@@ -1,2 +1,10 @@\n a\n+b1\n+b2\n" + "".join(
            f"+extra1_{i}_" + ("y" * 40) + "\n" for i in range(6)
        ) + " c\n"
        hunk2 = "@@ -50,2 +58,8 @@\n x\n" + "".join(
            f"+extra2_{i}_" + ("z" * 40) + "\n" for i in range(6)
        ) + " y\n"
        diff = (
            "diff --git a/big.py b/big.py\n"
            "index 1111111..2222222 100644\n"
            "--- a/big.py\n"
            "+++ b/big.py\n"
            + hunk1
            + hunk2
        )
        parsed = parse_diff(diff)
        chunks = chunk_diffs(parsed, max_kb=0.6)  # 614 bytes
        self.assertEqual(len(chunks), 2)
        self.assertIn("diff --git a/big.py b/big.py", chunks[0].content)
        self.assertIn("diff --git a/big.py b/big.py", chunks[1].content)
        # Hunk 1 had delta = +8 (10 - 2), so hunk 2 old_start 50 -> 58
        self.assertIn("@@ -58,2 +58,8 @@", chunks[1].content)

    def test_splits_new_file_with_continuation_header(self) -> None:
        hunk1 = "@@ -0,0 +1,6 @@\n" + "".join(
            f"+line1_{i}_" + ("a" * 50) + "\n" for i in range(6)
        )
        hunk2 = "@@ -0,0 +7,6 @@\n" + "".join(
            f"+line2_{i}_" + ("b" * 50) + "\n" for i in range(6)
        )
        diff = (
            "diff --git a/newmod.py b/newmod.py\n"
            "new file mode 100644\n"
            "index 0000000..1234567\n"
            "--- /dev/null\n"
            "+++ b/newmod.py\n"
            + hunk1
            + hunk2
        )
        parsed = parse_diff(diff)
        chunks = chunk_diffs(parsed, max_kb=0.6)
        self.assertEqual(len(chunks), 2)
        self.assertIn("new file mode 100644", chunks[0].content)
        self.assertIn("--- /dev/null", chunks[0].content)
        self.assertNotIn("new file mode 100644", chunks[1].content)
        self.assertIn("--- a/newmod.py", chunks[1].content)

    def test_indivisible_oversized_hunk_marked_oversized(self) -> None:
        big_line = "+" + ("q" * 800) + "\n"
        diff = (
            "diff --git a/huge.txt b/huge.txt\n"
            "--- a/huge.txt\n"
            "+++ b/huge.txt\n"
            "@@ -1 +1,2 @@\n"
            " ctx\n"
            + big_line
        )
        parsed = parse_diff(diff)
        chunks = chunk_diffs(parsed, max_kb=0.5)  # 512 bytes
        self.assertEqual(len(chunks), 1)
        self.assertTrue(chunks[0].oversized)
        self.assertGreater(chunks[0].size_bytes, 512)


if __name__ == "__main__":
    unittest.main()
