"""Unit tests for patchsplit.filter."""

import unittest

from patchsplit.filter import filter_diffs
from patchsplit.parser import parse_diff


class TestFilter(unittest.TestCase):
    SAMPLE_DIFF = (
        "diff --git a/app/main.py b/app/main.py\n"
        "--- a/app/main.py\n"
        "+++ b/app/main.py\n"
        "@@ -1 +1 @@\n"
        "-a\n"
        "+b\n"
        "diff --git a/app/__pycache__/main.cpython-311.pyc b/app/__pycache__/main.cpython-311.pyc\n"
        "Binary files a/app/__pycache__/main.cpython-311.pyc and b/app/__pycache__/main.cpython-311.pyc differ\n"
        "diff --git a/dist/bundle.js b/dist/bundle.js\n"
        "--- a/dist/bundle.js\n"
        "+++ b/dist/bundle.js\n"
        "@@ -1 +1 @@\n"
        "-x\n"
        "+y\n"
        "diff --git a/logs/debug.log b/logs/debug.log\n"
        "--- a/logs/debug.log\n"
        "+++ b/logs/debug.log\n"
        "@@ -1 +1 @@\n"
        "-1\n"
        "+2\n"
    )

    def test_default_cache_excludes_strip_pycache_and_pyc(self) -> None:
        parsed = parse_diff(self.SAMPLE_DIFF)
        kept, excluded = filter_diffs(parsed)
        self.assertEqual(len(kept), 3)
        self.assertEqual(excluded, ["app/__pycache__/main.cpython-311.pyc"])

    def test_repeatable_exclude_globs(self) -> None:
        parsed = parse_diff(self.SAMPLE_DIFF)
        kept, excluded = filter_diffs(
            parsed, exclude_globs=["dist/**", "*.log"]
        )
        self.assertEqual([f.display_path for f in kept], ["app/main.py"])
        self.assertEqual(len(excluded), 3)

    def test_no_default_excludes_keeps_cache_files(self) -> None:
        parsed = parse_diff(self.SAMPLE_DIFF)
        kept, excluded = filter_diffs(
            parsed, exclude_globs=[], include_default_excludes=False
        )
        self.assertEqual(len(kept), 4)
        self.assertEqual(excluded, [])


if __name__ == "__main__":
    unittest.main()
