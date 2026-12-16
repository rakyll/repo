"""Unit tests for plancheck.geometry."""

import math
import unittest

from plancheck.geometry import Rect, contains, intersection, pinch_point, rect_distance


class TestGeometry(unittest.TestCase):
    def test_intersection_overlapping(self) -> None:
        a = Rect(0, 0, 100, 100)
        b = Rect(50, 60, 100, 100)
        inter = intersection(a, b)
        self.assertIsNotNone(inter)
        assert inter is not None
        self.assertEqual(inter.x, 50)
        self.assertEqual(inter.y, 60)
        self.assertEqual(inter.width, 50)
        self.assertEqual(inter.height, 40)

    def test_intersection_touching_edges_returns_none(self) -> None:
        a = Rect(0, 0, 100, 100)
        b = Rect(100, 0, 50, 100)
        self.assertIsNone(intersection(a, b))

    def test_contains_inside_and_flush(self) -> None:
        outer = Rect(0, 0, 500, 400)
        self.assertTrue(contains(outer, Rect(0, 0, 500, 400)))
        self.assertTrue(contains(outer, Rect(10, 20, 100, 100)))
        self.assertFalse(contains(outer, Rect(-1, 0, 100, 100)))
        self.assertFalse(contains(outer, Rect(450, 0, 60, 100)))

    def test_rect_distance(self) -> None:
        a = Rect(0, 0, 100, 100)
        # Disjoint horizontally by 45
        b = Rect(145, 20, 50, 50)
        self.assertAlmostEqual(rect_distance(a, b), 45.0)
        # Touching
        c = Rect(100, 0, 50, 50)
        self.assertAlmostEqual(rect_distance(a, c), 0.0)
        # Overlapping
        d = Rect(50, 50, 100, 100)
        self.assertAlmostEqual(rect_distance(a, d), 0.0)
        # Diagonal: dx=30, dy=40 -> 50
        e = Rect(130, 140, 20, 20)
        self.assertAlmostEqual(rect_distance(a, e), 50.0)

    def test_pinch_point(self) -> None:
        a = Rect(0, 0, 100, 100)
        b = Rect(140, 20, 50, 60)
        px, py = pinch_point(a, b)
        self.assertTrue(math.isclose(px, 120.0))
        self.assertTrue(math.isclose(py, 50.0))


if __name__ == "__main__":
    unittest.main()
