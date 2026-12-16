"""Unit tests for planbom.parser."""

from __future__ import annotations

import math
import unittest

from planbom.parser import FloorplanParseError, parse_floorplan_dict


class TestFloorplanParser(unittest.TestCase):
    def test_units_cm_and_scale(self) -> None:
        data = {
            "title": "CM Apartment",
            "units": "cm",
            "scale": 1.0,
            "ceiling_height": 280,
            "rooms": [
                {"id": "r1", "name": "Living", "width": 400, "height": 300, "finish": "oak"}
            ],
            "doors": [{"width": 90, "height": 210, "count": 1}],
            "windows": [{"width": 120, "height": 150, "count": 2}],
            "furniture": [{"name": "sofa", "count": 1}, {"name": "chair", "count": 2}],
        }
        plan = parse_floorplan_dict(data)
        self.assertEqual(plan.title, "CM Apartment")
        self.assertEqual(plan.source_units, "cm")
        self.assertAlmostEqual(plan.params.ceiling_height_m, 2.8)
        self.assertAlmostEqual(plan.rooms[0].area_m2, 12.0)
        self.assertAlmostEqual(plan.rooms[0].perimeter_m, 14.0)
        self.assertEqual(plan.rooms[0].floor_material, "oak")
        self.assertAlmostEqual(plan.doors[0].width_m, 0.9)
        self.assertAlmostEqual(plan.doors[0].height_m or 0.0, 2.1)
        self.assertAlmostEqual(plan.windows[0].width_m, 1.2)
        self.assertEqual(plan.windows[0].count, 2)
        self.assertEqual(len(plan.furniture), 2)

    def test_units_ft_in_mm(self) -> None:
        ft_plan = parse_floorplan_dict(
            {"units": "ft", "rooms": [{"width": 10, "height": 10}]}
        )
        self.assertAlmostEqual(ft_plan.rooms[0].area_m2, (10 * 0.3048) ** 2, places=6)

        in_plan = parse_floorplan_dict(
            {"units": "in", "rooms": [{"width": 100, "height": 50}]}
        )
        self.assertAlmostEqual(
            in_plan.rooms[0].area_m2, (100 * 0.0254) * (50 * 0.0254), places=6
        )

        mm_plan = parse_floorplan_dict(
            {"units": "mm", "scale": 2.0, "rooms": [{"width": 1000, "height": 1000}]}
        )
        # 1000mm * scale 2.0 = 2m -> 4 m2
        self.assertAlmostEqual(mm_plan.rooms[0].area_m2, 4.0, places=6)

    def test_polygon_room_and_wall_variants(self) -> None:
        data = {
            "units": "m",
            "rooms": [
                {
                    "id": "poly",
                    "name": "L-Shape",
                    "points": [[0, 0], [4, 0], [4, 2], [2, 2], [2, 3], [0, 3]],
                }
            ],
            "walls": [
                {"start": [0, 0], "end": [4, 0]},
                {"x1": 4, "y1": 0, "x2": 4, "y2": 2},
                {"points": [[4, 2], [2, 2], [2, 3]]},
                {"length": 4.0},
            ],
        }
        plan = parse_floorplan_dict(data)
        # L-shape area: 4*2 + 2*1 = 10 m2; perimeter = 4+2+2+1+2+3 = 14 m
        self.assertAlmostEqual(plan.rooms[0].area_m2, 10.0)
        self.assertAlmostEqual(plan.rooms[0].perimeter_m, 14.0)
        self.assertAlmostEqual(plan.walls[0].length_m, 4.0)
        self.assertAlmostEqual(plan.walls[1].length_m, 2.0)
        self.assertAlmostEqual(plan.walls[2].length_m, 3.0)
        self.assertAlmostEqual(plan.walls[3].length_m, 4.0)

    def test_invalid_units_and_polygon(self) -> None:
        with self.assertRaises(FloorplanParseError):
            parse_floorplan_dict({"units": "yards"})
        with self.assertRaises(FloorplanParseError):
            parse_floorplan_dict({"rooms": [{"points": [[0, 0], [1, 1]]}]})
        with self.assertRaises(FloorplanParseError):
            parse_floorplan_dict({"scale": -1})


if __name__ == "__main__":
    unittest.main()
