"""Unit tests for termchart.parser and termchart.scaler."""

import unittest

from termchart.parser import parse_text
from termchart.scaler import compute_scale, format_tick, map_to_pixels, normalize_value


class TestParser(unittest.TestCase):
    def test_parse_csv_with_header_and_multi_series(self) -> None:
        csv_text = "month,revenue,cost\nJan,100,60\nFeb,150,80\nMar,120,70\n"
        ds = parse_text(csv_text, fmt="csv")
        self.assertEqual(ds.labels, ("Jan", "Feb", "Mar"))
        self.assertEqual(len(ds.series), 2)
        self.assertEqual(ds.series[0].name, "revenue")
        self.assertEqual(ds.series[0].values, (100.0, 150.0, 120.0))
        self.assertEqual(ds.series[1].name, "cost")
        self.assertEqual(ds.series[1].values, (60.0, 80.0, 70.0))

    def test_parse_csv_headerless_numbers(self) -> None:
        csv_text = "10\n20\n30\n"
        ds = parse_text(csv_text, fmt="csv")
        self.assertEqual(ds.labels, ("1", "2", "3"))
        self.assertEqual(ds.series[0].values, (10.0, 20.0, 30.0))

    def test_parse_jsonl_objects_and_field_selection(self) -> None:
        jsonl_text = (
            '{"ts": "t1", "cpu": 25.5, "mem": 40}\n'
            '{"ts": "t2", "cpu": 55.0, "mem": 45}\n'
        )
        ds = parse_text(jsonl_text, fmt="auto", label_field="ts", value_fields=["cpu"])
        self.assertEqual(ds.labels, ("t1", "t2"))
        self.assertEqual(len(ds.series), 1)
        self.assertEqual(ds.series[0].name, "cpu")
        self.assertEqual(ds.series[0].values, (25.5, 55.0))

    def test_parse_empty_and_non_finite_raises(self) -> None:
        empty = parse_text("   \n\n", fmt="auto")
        self.assertTrue(empty.is_empty)

        with self.assertRaises(ValueError):
            parse_text('{"x": "a", "y": NaN}\n', fmt="jsonl")


class TestScaler(unittest.TestCase):
    def test_compute_scale_empty_single_constant(self) -> None:
        empty_scale = compute_scale([])
        self.assertTrue(empty_scale.is_empty)
        self.assertTrue(empty_scale.is_constant)
        self.assertGreater(empty_scale.span, 0.0)

        single_scale = compute_scale([42.0])
        self.assertFalse(single_scale.is_empty)
        self.assertTrue(single_scale.is_constant)
        self.assertLess(single_scale.axis_min, 42.0)
        self.assertGreater(single_scale.axis_max, 42.0)

        const_scale = compute_scale([5.0, 5.0, 5.0], include_zero=True)
        self.assertTrue(const_scale.is_constant)
        self.assertEqual(const_scale.axis_min, 0.0)
        self.assertGreaterEqual(const_scale.axis_max, 5.0)

    def test_normalize_map_and_format_tick(self) -> None:
        scale = compute_scale([0.0, 25.0, 100.0])
        self.assertAlmostEqual(normalize_value(0.0, scale), 0.0)
        self.assertAlmostEqual(normalize_value(100.0, scale), 1.0)
        self.assertEqual(map_to_pixels(0.0, scale, 11), 0)
        self.assertEqual(map_to_pixels(100.0, scale, 11), 10)
        self.assertEqual(format_tick(10.0), "10")
        self.assertEqual(format_tick(-0.0), "0")


if __name__ == "__main__":
    unittest.main()
