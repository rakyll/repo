"""Unit tests for API diffing and semver recommendations."""

from __future__ import annotations

import unittest

from apidiff.diff import compare_packages
from apidiff.extractor import extract_package_from_files


class TestDiffEngine(unittest.TestCase):
    def test_removed_symbol_and_module_are_breaking_major(self) -> None:
        old_pkg = extract_package_from_files(
            {
                "core.py": "def keep(): pass\ndef drop(): pass\n",
                "legacy.py": "VAL = 1\n",
            },
            root_label="old",
        )
        new_pkg = extract_package_from_files(
            {
                "core.py": "def keep(): pass\n",
            },
            root_label="new",
        )
        report = compare_packages(old_pkg, new_pkg)
        self.assertTrue(report.has_breaking_changes)
        self.assertEqual(report.semver_bump, "major")
        types = {c.change_type for c in report.breaking_changes}
        self.assertIn("removed_symbol", types)
        self.assertIn("removed_module", types)

    def test_signature_breaking_changes(self) -> None:
        old_src = """
def f_removed_param(a, b): pass
def f_new_required(a): pass
def f_default_changed(a, timeout=30): pass
def f_lost_default(a, retries=3): pass
def f_kind_changed(a, b): pass
def f_sync(x): pass
"""
        new_src = """
def f_removed_param(a): pass
def f_new_required(a, b): pass
def f_default_changed(a, timeout=10): pass
def f_lost_default(a, retries): pass
def f_kind_changed(a, *, b): pass
async def f_sync(x): pass
"""
        old_pkg = extract_package_from_files({"m.py": old_src}, root_label="v1")
        new_pkg = extract_package_from_files({"m.py": new_src}, root_label="v2")
        report = compare_packages(old_pkg, new_pkg)

        self.assertEqual(report.semver_bump, "major")
        change_types = {c.change_type for c in report.breaking_changes}
        self.assertEqual(
            change_types,
            {
                "removed_parameter",
                "added_required_parameter",
                "param_default_changed",
                "param_became_required",
                "param_kind_changed",
                "async_changed",
            },
        )

    def test_reordered_positional_params_is_breaking(self) -> None:
        old_pkg = extract_package_from_files({"m.py": "def calc(x, y): pass\n"}, root_label="v1")
        new_pkg = extract_package_from_files({"m.py": "def calc(y, x): pass\n"}, root_label="v2")
        report = compare_packages(old_pkg, new_pkg)
        self.assertEqual(report.semver_bump, "major")
        self.assertTrue(any(c.change_type == "param_reordered" for c in report.breaking_changes))

    def test_non_breaking_additions_recommend_minor(self) -> None:
        old_pkg = extract_package_from_files(
            {"m.py": "VERSION = '1.0'\ndef connect(host): pass\n"},
            root_label="v1",
        )
        new_pkg = extract_package_from_files(
            {
                "m.py": "VERSION = '1.1'\ndef connect(host, timeout=5, **kwargs): pass\ndef extra(): pass\n",
                "helpers.py": "def help_fn(): pass\n",
            },
            root_label="v2",
        )
        report = compare_packages(old_pkg, new_pkg)
        self.assertFalse(report.has_breaking_changes)
        self.assertEqual(report.semver_bump, "minor")
        self.assertGreaterEqual(len(report.non_breaking_changes), 4)

    def test_identical_packages_recommend_none(self) -> None:
        src = "def ping(x=1):\n    return x\n"
        old_pkg = extract_package_from_files({"m.py": src}, root_label="v1")
        new_pkg = extract_package_from_files({"m.py": src}, root_label="v2")
        report = compare_packages(old_pkg, new_pkg)
        self.assertFalse(report.has_breaking_changes)
        self.assertEqual(report.changes, [])
        self.assertEqual(report.semver_bump, "none")

    def test_class_method_removal_is_breaking(self) -> None:
        old_pkg = extract_package_from_files(
            {"c.py": "class Client:\n    def get(self, url): pass\n    def close(self): pass\n"},
            root_label="v1",
        )
        new_pkg = extract_package_from_files(
            {"c.py": "class Client:\n    def get(self, url, timeout=10): pass\n"},
            root_label="v2",
        )
        report = compare_packages(old_pkg, new_pkg)
        self.assertEqual(report.semver_bump, "major")
        self.assertEqual(len(report.breaking_changes), 1)
        self.assertEqual(report.breaking_changes[0].symbol, "Client.close")
        self.assertEqual(len(report.non_breaking_changes), 1)
        self.assertEqual(report.non_breaking_changes[0].change_type, "added_optional_parameter")


if __name__ == "__main__":
    unittest.main()
