"""Unit tests for the 3-font text-to-banner renderer."""

from __future__ import annotations

import string
import unittest

from ascii_art.banner import FONTS, list_fonts, render_banner


class TestBanner(unittest.TestCase):
    def test_three_built_in_fonts(self) -> None:
        fonts = list_fonts()
        self.assertEqual([f.name for f in fonts], ["block", "slant", "mini"])
        self.assertEqual(len(FONTS), 3)

    def test_glyph_completeness_rectangularity_and_pure_ascii(self) -> None:
        required_chars = (
            set(string.ascii_uppercase)
            | set(string.digits)
            | set(" !?.,:-_/+=()'\"@#&*")
        )
        for font_name, font in FONTS.items():
            self.assertTrue(
                required_chars.issubset(font.glyphs.keys()),
                msg=f"Missing glyphs in font {font_name}: {required_chars - font.glyphs.keys()}",
            )
            for ch, glyph in font.glyphs.items():
                self.assertEqual(
                    len(glyph),
                    font.height,
                    msg=f"Font {font_name} glyph {ch!r} height mismatch",
                )
                widths = {len(row) for row in glyph}
                self.assertEqual(
                    len(widths),
                    1,
                    msg=f"Font {font_name} glyph {ch!r} is not rectangular: {widths}",
                )
                for row in glyph:
                    self.assertTrue(
                        all(32 <= ord(c) <= 126 for c in row),
                        msg=f"Non-printable ASCII in {font_name} glyph {ch!r}: {row!r}",
                    )

    def test_render_banner_determinism_and_options(self) -> None:
        for font_name, font in FONTS.items():
            out1 = render_banner("Hello 123!", font=font_name)
            out2 = render_banner("HELLO 123!", font=font_name)
            self.assertEqual(out1, out2)
            self.assertEqual(len(out1.splitlines()), font.height)

        multiline = render_banner("AB\nCD", font="mini")
        # 3 lines + 1 blank separator line + 3 lines = 7 lines
        self.assertEqual(len(multiline.splitlines()), 7)

        wide = render_banner("AB", font="block", spacing=3)
        narrow = render_banner("AB", font="block", spacing=0)
        self.assertGreater(len(wide.splitlines()[0]), len(narrow.splitlines()[0]))

    def test_banner_errors(self) -> None:
        with self.assertRaises(ValueError):
            render_banner("HI", font="unknown")
        with self.assertRaises(ValueError):
            render_banner("HI", spacing=-1)


if __name__ == "__main__":
    unittest.main()
