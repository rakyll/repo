"""Unit tests for the image-to-ASCII converter."""

from __future__ import annotations

import unittest

from ascii_art.image_converter import (
    RAMPS,
    ConversionOptions,
    convert_image_to_ascii,
    image_to_ascii,
    resolve_ramp,
)
from ascii_art.image_io import ImageData
from tests.fixtures.generate_fixtures import FIXTURE_DIR


class TestImageConverter(unittest.TestCase):
    def test_options_validation(self) -> None:
        with self.assertRaises(ValueError):
            ConversionOptions(width=0)
        with self.assertRaises(ValueError):
            ConversionOptions(aspect_ratio=0)
        with self.assertRaises(ValueError):
            ConversionOptions(ramp="x")

    def test_resolve_ramp_presets_and_invert(self) -> None:
        for name, chars in RAMPS.items():
            self.assertEqual(resolve_ramp(name), chars)
            self.assertEqual(resolve_ramp(name, invert=True), chars[::-1])
        self.assertEqual(resolve_ramp("#. "), "#. ")

    def test_solid_black_and_white_mapping(self) -> None:
        black = ImageData(width=4, height=4, pixels=((0, 0, 0),) * 16, format="PNG")
        white = ImageData(width=4, height=4, pixels=((255, 255, 255),) * 16, format="PNG")

        out_black = convert_image_to_ascii(black, width=4, aspect_ratio=1.0, ramp="standard")
        out_white = convert_image_to_ascii(white, width=4, aspect_ratio=1.0, ramp="standard")
        self.assertEqual(out_black, "\n".join(["@@@@"] * 4))
        self.assertEqual(out_white, "\n".join(["    "] * 4))

        out_black_inv = convert_image_to_ascii(
            black, width=4, aspect_ratio=1.0, ramp="standard", invert=True
        )
        self.assertEqual(out_black_inv, "\n".join(["    "] * 4))

    def test_output_dimensions_and_determinism(self) -> None:
        path = FIXTURE_DIR / "gradient_rgb.png"
        art1 = image_to_ascii(path, width=20, aspect_ratio=0.5, ramp="detailed")
        art2 = image_to_ascii(path, width=20, aspect_ratio=0.5, ramp="detailed")
        self.assertEqual(art1, art2)
        lines = art1.splitlines()
        self.assertEqual(len(lines), 5)  # 16 * (20/32) * 0.5 = 5
        self.assertTrue(all(len(line) == 20 for line in lines))


if __name__ == "__main__":
    unittest.main()
