"""Golden-file snapshot tests for deterministic ASCII output."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import unittest

from ascii_art.banner import render_banner
from ascii_art.gallery import render_gallery
from ascii_art.image_converter import image_to_ascii
from tests.fixtures.generate_fixtures import FIXTURE_DIR

REPO_ROOT = Path(__file__).resolve().parent.parent
GOLDEN_DIR = Path(__file__).resolve().parent / "golden"


def _cli_stdout(*args: str) -> str:
    res = subprocess.run(
        [sys.executable, "-m", "ascii_art", *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return res.stdout.rstrip("\n")


def _build_snapshots() -> dict[str, str]:
    return {
        "image_circle_rgba.txt": image_to_ascii(
            FIXTURE_DIR / "circle_rgba.png", width=24, ramp="standard"
        ),
        "image_gradient_rgb_jpg.txt": image_to_ascii(
            FIXTURE_DIR / "gradient_rgb.jpg", width=32, ramp="detailed"
        ),
        "image_checker_gray_invert.txt": image_to_ascii(
            FIXTURE_DIR / "checker_gray.png", width=16, ramp="simple", invert=True
        ),
        "banner_block_hello.txt": render_banner("HELLO!", font="block"),
        "banner_slant_hello.txt": render_banner("HELLO!", font="slant"),
        "banner_mini_hello.txt": render_banner("HELLO!", font="mini"),
        "banner_slant_multiline.txt": render_banner("ASCII\n2026!", font="slant"),
        "gallery_all.txt": render_gallery(include_header=True),
        "cli_gallery_list.txt": _cli_stdout("gallery", "--list"),
    }


class TestGoldenSnapshots(unittest.TestCase):
    def test_golden_snapshots(self) -> None:
        update = os.environ.get("UPDATE_SNAPSHOTS") == "1"
        snapshots = _build_snapshots()

        if update:
            GOLDEN_DIR.mkdir(parents=True, exist_ok=True)
            for name, content in snapshots.items():
                (GOLDEN_DIR / name).write_text(content + "\n", encoding="utf-8")

        for name, actual in snapshots.items():
            with self.subTest(snapshot=name):
                golden_path = GOLDEN_DIR / name
                self.assertTrue(
                    golden_path.is_file(),
                    msg=f"Missing golden file: {golden_path}",
                )
                expected = golden_path.read_text(encoding="utf-8").rstrip("\n")
                self.assertEqual(actual, expected)


if __name__ == "__main__":
    unittest.main()
