"""Unit tests for termchart.renderers."""

import unittest

from termchart.parser import Series
from termchart.renderers import SPARK_BLOCKS, render_bar, render_line, render_sparkline


class TestRenderers(unittest.TestCase):
    def test_render_bar_deterministic_and_labels(self) -> None:
        out1 = render_bar([10, 20, 40], labels=["A", "B", "C"], width=36, title="Counts", legend="Units")
        out2 = render_bar([10, 20, 40], labels=["A", "B", "C"], width=36, title="Counts", legend="Units")
        self.assertEqual(out1, out2)
        self.assertIn("Counts", out1)
        self.assertIn("Legend: █ Units", out1)
        self.assertIn("A │", out1)
        self.assertIn("40", out1)

    def test_render_bar_edge_cases(self) -> None:
        self.assertEqual(render_bar([]), "(empty)")
        single = render_bar([7], labels=["only"], width=30)
        self.assertIn("only │", single)
        self.assertIn("7", single)
        const = render_bar([5, 5], labels=["x", "y"], width=30)
        self.assertIn("x │", const)
        self.assertIn("y │", const)

    def test_render_line_braille_and_multi_series(self) -> None:
        s1 = Series(name="cpu", labels=("1", "2", "3", "4"), values=(10.0, 40.0, 20.0, 50.0))
        s2 = Series(name="mem", labels=("1", "2", "3", "4"), values=(20.0, 30.0, 35.0, 25.0))
        out = render_line([s1, s2], width=30, height=6, title="System")
        self.assertIn("System", out)
        self.assertIn("Legend: cpu, mem", out)
        braille_chars = [ch for ch in out if 0x2800 <= ord(ch) <= 0x28FF]
        self.assertGreater(len(braille_chars), 0)
        # Ensure at least some non-blank Braille dots were plotted
        self.assertTrue(any(ord(ch) > 0x2800 for ch in braille_chars))

    def test_render_line_edge_cases(self) -> None:
        self.assertEqual(render_line([]), "(empty)")
        single = render_line([42.0], width=24, height=4)
        self.assertTrue(any(0x2800 < ord(ch) <= 0x28FF for ch in single))
        const = render_line([10.0, 10.0, 10.0], width=24, height=4)
        self.assertTrue(any(0x2800 < ord(ch) <= 0x28FF for ch in const))

    def test_render_sparkline_and_downsampling(self) -> None:
        out = render_sparkline([0, 5, 10], label="Load", legend="req/s")
        self.assertEqual(out, f"Load: {SPARK_BLOCKS[0]}{SPARK_BLOCKS[4]}{SPARK_BLOCKS[7]} [req/s]")

        downsampled = render_sparkline([1, 2, 3, 4, 5, 6, 7, 8], width=4)
        self.assertEqual(len(downsampled), 4)

        self.assertEqual(render_sparkline([]), "(empty)")
        self.assertEqual(render_sparkline([42]), SPARK_BLOCKS[3])
        self.assertEqual(render_sparkline([7, 7, 7]), SPARK_BLOCKS[3] * 3)


if __name__ == "__main__":
    unittest.main()
