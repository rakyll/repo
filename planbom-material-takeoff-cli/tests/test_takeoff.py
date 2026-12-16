"""Unit tests for planbom.takeoff."""

from __future__ import annotations

import unittest

from planbom.parser import parse_floorplan_dict
from planbom.takeoff import compute_takeoff


class TestTakeoff(unittest.TestCase):
    def test_room_derived_takeoff(self) -> None:
        plan = parse_floorplan_dict(
            {
                "title": "Studio",
                "units": "m",
                "ceiling_height": 3.0,
                "waste_pct": 10.0,
                "rooms": [
                    {"id": "r1", "name": "Main", "width": 5, "height": 4, "floor_material": "oak"},
                    {"id": "r2", "name": "Bath", "width": 2, "height": 2, "waste_pct": 15.0, "floor_material": "tile"},
                ],
                "doors": [
                    {"width": 0.9, "height": 2.0, "count": 2, "type": "interior"},
                ],
                "windows": [
                    {"width": 1.5, "height": 1.2, "count": 2, "type": "casement"},
                ],
                "furniture": [
                    {"name": "sink", "count": 1},
                    {"name": "toilet", "count": 1},
                    {"name": "bed", "count": 1},
                ],
            }
        )
        summary = compute_takeoff(plan)
        # Flooring: r1 = 20 * 1.1 = 22.0, r2 = 4 * 1.15 = 4.6 => total 26.6
        self.assertAlmostEqual(summary.total_net_flooring_m2, 24.0)
        self.assertAlmostEqual(summary.total_waste_flooring_m2, 2.6)
        self.assertAlmostEqual(summary.total_flooring_m2, 26.6)

        # Gross wall: (18 + 8) * 3.0 = 78.0 m2
        # Openings: doors = 2 * 0.9 * 2.0 = 3.6; windows = 2 * 1.5 * 1.2 = 3.6
        # Net paint = 78.0 - 7.2 = 70.8 m2
        self.assertAlmostEqual(summary.gross_wall_area_m2, 78.0)
        self.assertAlmostEqual(summary.door_opening_area_m2, 3.6)
        self.assertAlmostEqual(summary.window_opening_area_m2, 3.6)
        self.assertAlmostEqual(summary.net_wall_paint_m2, 70.8)

        # Baseboard: perimeter 26.0 - door widths (2 * 0.9 = 1.8) = 24.2 m
        self.assertAlmostEqual(summary.gross_perimeter_m, 26.0)
        self.assertAlmostEqual(summary.door_width_deduction_m, 1.8)
        self.assertAlmostEqual(summary.net_baseboard_m, 24.2)

        self.assertEqual(summary.door_count, 2)
        self.assertEqual(summary.window_count, 2)
        self.assertEqual(summary.fixture_count, 3)

    def test_explicit_walls_and_clamping_to_zero(self) -> None:
        plan = parse_floorplan_dict(
            {
                "units": "m",
                "walls": [{"length": 2.0, "height": 2.0, "sides": 1}],
                "doors": [{"width": 3.0, "height": 2.5, "count": 1}],
            }
        )
        summary = compute_takeoff(plan)
        # Gross wall = 4.0 m2, door = 7.5 m2 => clamped to 0.0
        self.assertAlmostEqual(summary.net_wall_paint_m2, 0.0)
        # Baseboard: perimeter 2.0 - 3.0 => clamped to 0.0
        self.assertAlmostEqual(summary.net_baseboard_m, 0.0)

    def test_cli_parameter_overrides(self) -> None:
        plan = parse_floorplan_dict(
            {
                "units": "m",
                "rooms": [{"width": 4, "height": 3}],
                "doors": [{"width": 1.0}],
            }
        )
        summary = compute_takeoff(
            plan,
            ceiling_height_m=2.5,
            door_height_m=2.0,
            waste_pct=5.0,
            wall_sides=2,
        )
        # 12 * 1.05 = 12.6
        self.assertAlmostEqual(summary.total_flooring_m2, 12.6)
        # Gross wall = 14 * 2.5 * 2 = 70.0; door = 1.0 * 2.0 = 2.0 => 68.0
        self.assertAlmostEqual(summary.net_wall_paint_m2, 68.0)


if __name__ == "__main__":
    unittest.main()
