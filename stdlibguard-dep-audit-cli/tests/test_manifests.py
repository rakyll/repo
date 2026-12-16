"""Unit tests for requirements.txt and pyproject.toml manifest parsing."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from stdlibguard.manifests import (
    candidate_import_names,
    normalize_package_name,
    parse_pyproject_toml,
    parse_requirements_txt,
)


class TestManifests(unittest.TestCase):
    def test_package_name_normalization_and_dist_mapping(self) -> None:
        self.assertEqual(normalize_package_name("My_Cool.Pkg"), "my-cool-pkg")
        self.assertIn("pil", candidate_import_names("Pillow"))
        self.assertIn("yaml", candidate_import_names("PyYAML"))
        self.assertIn("bs4", candidate_import_names("beautifulsoup4"))
        self.assertIn("sklearn", candidate_import_names("scikit_learn"))

    def test_parse_requirements_txt_handles_comments_extras_markers_and_includes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base_req = root / "base.txt"
            base_req.write_text("PyYAML>=6.0\n", encoding="utf-8")

            req = root / "requirements.txt"
            req.write_text(
                "# Top comment\n"
                "--index-url https://pypi.org/simple\n"
                "requests[security]>=2.31.0 ; python_version >= '3.11'  # http\n"
                "Pillow==10.0.0\n"
                "-r base.txt\n"
                "my_pkg @ https://example.com/my_pkg-1.0.tar.gz\n",
                encoding="utf-8",
            )

            res = parse_requirements_txt(req)
            self.assertEqual(res.errors, [])
            names = [d.normalized_name for d in res.dependencies]
            self.assertEqual(names, ["requests", "pillow", "pyyaml", "my-pkg"])

    def test_parse_pyproject_toml_pep621_dependencies(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pyp = Path(tmp) / "pyproject.toml"
            pyp.write_text(
                '[project]\n'
                'name = "demo"\n'
                'version = "0.1.0"\n'
                'dependencies = [\n'
                '  "httpx>=0.25",\n'
                '  "python-dateutil>=2.8; python_version >= \'3.10\'",\n'
                ']\n',
                encoding="utf-8",
            )

            res = parse_pyproject_toml(pyp)
            self.assertEqual(res.errors, [])
            self.assertEqual(
                [d.normalized_name for d in res.dependencies],
                ["httpx", "python-dateutil"],
            )

    def test_parse_pyproject_toml_invalid_toml_reports_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pyp = Path(tmp) / "pyproject.toml"
            pyp.write_text("[project\nname = 'broken'\n", encoding="utf-8")

            res = parse_pyproject_toml(pyp)
            self.assertEqual(len(res.errors), 1)


if __name__ == "__main__":
    unittest.main()
