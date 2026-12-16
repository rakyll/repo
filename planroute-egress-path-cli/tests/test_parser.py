"""Tests for floorplan JSON parsing and unit normalization."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from planroute import ParseError, load_floorplan, parse_floorplan


class TestParser(unittest.TestCase):
    def test_unit_normalization_mm_and_ft(self) -> None:
        mm_plan = parse_floorplan(
            {
                "title": "MM Suite",
                "units": "mm",
                "rooms": [
                    {"id": "r1", "name": "Office", "x": 0, "y": 0, "width": 3000, "height": 2000},
                    {"id": "c1", "kind": "corridor", "x": 0, "y": 2000, "width": 3000, "height": 1500},
                ],
                "doors": [
                    {"id": "d1", "x": 1000, "y": 2000, "width": 900, "orientation": "horizontal"},
                    {"id": "d_exit", "x": 3000, "y": 2200, "width": 1000, "orientation": "vertical", "is_exit": True},
                ],
            }
        )
        self.assertEqual(mm_plan.units, "mm")
        self.assertAlmostEqual(mm_plan.rooms[0].width, 3.0)
        self.assertAlmostEqual(mm_plan.rooms[0].height, 2.0)
        self.assertTrue(mm_plan.rooms[1].is_corridor)
        self.assertAlmostEqual(mm_plan.doors[0].width, 0.9)
        self.assertTrue(mm_plan.doors[1].is_exit)

        ft_plan = parse_floorplan(
            {
                "units": "ft",
                "rooms": [{"id": "r1", "x": 0, "y": 0, "width": 10, "height": 10}],
            }
        )
        self.assertAlmostEqual(ft_plan.rooms[0].width, 3.048, places=4)

    def test_scale_and_cm_in_units(self) -> None:
        cm_plan = parse_floorplan(
            {
                "units": "cm",
                "scale": 2.0,
                "rooms": [{"id": "r1", "x": 0, "y": 0, "width": 100, "height": 150}],
            }
        )
        self.assertAlmostEqual(cm_plan.rooms[0].width, 2.0)
        self.assertAlmostEqual(cm_plan.rooms[0].height, 3.0)

        in_plan = parse_floorplan(
            {
                "units": "in",
                "doors": [{"id": "d1", "x": 0, "y": 0, "width": 36}],
            }
        )
        self.assertAlmostEqual(in_plan.doors[0].width, 0.9144, places=4)

    def test_invalid_inputs_raise_parse_error(self) -> None:
        with self.assertRaises(ParseError):
            parse_floorplan({"units": "yards"})
        with self.assertRaises(ParseError):
            parse_floorplan({"rooms": [{"id": "r1", "x": 0, "y": 0, "width": -1, "height": 2}]})
        with self.assertRaises(ParseError):
            parse_floorplan(
                {
                    "rooms": [
                        {"id": "dup", "x": 0, "y": 0, "width": 2, "height": 2},
                        {"id": "dup", "x": 2, "y": 0, "width": 2, "height": 2},
                    ]
                }
            )
        with self.assertRaises(ParseError):
            parse_floorplan({"doors": [{"id": "d1", "x": 0, "y": 0, "width": 1, "orientation": "diagonal"}]})

    def test_load_floorplan_from_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "plan.json"
            p.write_text(json.dumps({"title": "Disk Plan", "rooms": []}), encoding="utf-8")
            loaded = load_floorplan(p)
            self.assertEqual(loaded.title, "Disk Plan")

            bad = Path(tmp) / "bad.json"
            bad.write_text("{not valid json", encoding="utf-8")
            with self.assertRaises(ParseError):
                load_floorplan(bad)


if __name__ == "__main__":
    unittest.main()
