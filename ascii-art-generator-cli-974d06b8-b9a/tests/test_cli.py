"""End-to-end CLI subprocess tests."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tests.fixtures.generate_fixtures import FIXTURE_DIR

REPO_ROOT = Path(__file__).resolve().parent.parent


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "ascii_art", *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


class TestCLI(unittest.TestCase):
    def test_version_and_help(self) -> None:
        ver = _run_cli("--version")
        self.assertEqual(ver.returncode, 0)
        self.assertIn("ascii-art 0.1.0", ver.stdout)

        help_res = _run_cli("--help")
        self.assertEqual(help_res.returncode, 0)
        self.assertIn("image", help_res.stdout)
        self.assertIn("banner", help_res.stdout)
        self.assertIn("gallery", help_res.stdout)

    def test_image_subcommand(self) -> None:
        ramps = _run_cli("image", "--list-ramps")
        self.assertEqual(ramps.returncode, 0)
        self.assertIn("standard", ramps.stdout)
        self.assertIn("detailed", ramps.stdout)

        png_res = _run_cli(
            "image",
            str(FIXTURE_DIR / "circle_rgba.png"),
            "--width",
            "24",
            "--ramp",
            "simple",
        )
        self.assertEqual(png_res.returncode, 0, msg=png_res.stderr)
        lines = png_res.stdout.splitlines()
        self.assertEqual(len(lines), 12)
        self.assertTrue(all(len(line) == 24 for line in lines))

        with tempfile.TemporaryDirectory() as tmp:
            out_file = Path(tmp) / "out.txt"
            jpg_res = _run_cli(
                "image",
                str(FIXTURE_DIR / "stripes_gray.jpg"),
                "--width",
                "16",
                "--invert",
                "--output",
                str(out_file),
            )
            self.assertEqual(jpg_res.returncode, 0, msg=jpg_res.stderr)
            self.assertTrue(out_file.is_file())
            self.assertEqual(len(out_file.read_text(encoding="utf-8").splitlines()[0]), 16)

    def test_banner_subcommand(self) -> None:
        fonts = _run_cli("banner", "--list-fonts")
        self.assertEqual(fonts.returncode, 0)
        self.assertIn("block", fonts.stdout)
        self.assertIn("slant", fonts.stdout)
        self.assertIn("mini", fonts.stdout)

        for font in ("block", "slant", "mini"):
            res = _run_cli("banner", "TEST", "--font", font)
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            self.assertTrue(res.stdout.strip())

    def test_gallery_subcommand(self) -> None:
        default_list = _run_cli("gallery")
        self.assertEqual(default_list.returncode, 0)
        self.assertIn("rocket", default_list.stdout)
        self.assertIn("saturn", default_list.stdout)

        show_res = _run_cli("gallery", "--show", "owl", "--no-header")
        self.assertEqual(show_res.returncode, 0)
        self.assertIn("(O,O)", show_res.stdout)

        cat_res = _run_cli("gallery", "--all", "--category", "space")
        self.assertEqual(cat_res.returncode, 0)
        self.assertIn("[rocket]", cat_res.stdout)
        self.assertIn("[saturn]", cat_res.stdout)
        self.assertNotIn("[cat]", cat_res.stdout)

    def test_cli_error_exit_codes(self) -> None:
        missing_img = _run_cli("image", "no_such_file.png")
        self.assertEqual(missing_img.returncode, 1)
        self.assertIn("error:", missing_img.stderr)

        missing_arg = _run_cli("banner")
        self.assertEqual(missing_arg.returncode, 2)

        bad_art = _run_cli("gallery", "--show", "unknown_art")
        self.assertEqual(bad_art.returncode, 1)
        self.assertIn("error:", bad_art.stderr)


if __name__ == "__main__":
    unittest.main()
