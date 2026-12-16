"""Tests for dead-end corridors, narrow doors/halls, and 1500mm turning circles."""

from __future__ import annotations

import unittest

from planroute import AnalysisConfig, analyze_floorplan, parse_floorplan


class TestComplianceChecks(unittest.TestCase):
    def test_dead_end_corridor_flagged(self) -> None:
        plan = parse_floorplan(
            {
                "units": "m",
                "rooms": [
                    {"id": "lobby", "x": 0, "y": 0, "width": 3, "height": 3},
                    {"id": "dead_hall", "name": "Dead Hall", "kind": "corridor", "x": 3, "y": 0, "width": 8, "height": 1.6},
                ],
                "doors": [
                    {"id": "d_exit", "x": 1, "y": 0, "width": 1.0, "orientation": "horizontal", "is_exit": True},
                    {"id": "d_hall", "x": 3, "y": 0.3, "width": 0.9, "orientation": "vertical"},
                ],
            }
        )
        report = analyze_floorplan(plan, AnalysisConfig(max_dead_end_m=6.0))
        dead_ends = [f for f in report.findings if f.code == "DEAD_END_CORRIDOR"]
        self.assertEqual(len(dead_ends), 1)
        self.assertEqual(dead_ends[0].target_id, "dead_hall")
        self.assertAlmostEqual(dead_ends[0].measured_m or 0.0, 8.0, places=3)

    def test_narrow_door_and_narrow_corridor_flagged(self) -> None:
        plan = parse_floorplan(
            {
                "units": "mm",
                "rooms": [
                    {"id": "hall", "kind": "corridor", "x": 0, "y": 0, "width": 4000, "height": 850},
                ],
                "doors": [
                    {"id": "d_tight", "x": 0, "y": 50, "width": 750, "orientation": "vertical", "is_exit": True},
                ],
            }
        )
        report = analyze_floorplan(plan)
        codes = {f.code for f in report.findings}
        self.assertIn("NARROW_DOOR", codes)
        self.assertIn("NARROW_CORRIDOR", codes)
        self.assertIn("MISSING_TURNING_CIRCLE", codes)

    def test_turning_circle_with_furniture_obstacle(self) -> None:
        # 2.5m x 2.5m room fits 1.5m circle when empty, but a central table blocks it
        plan_blocked = parse_floorplan(
            {
                "units": "m",
                "rooms": [{"id": "r1", "x": 0, "y": 0, "width": 2.5, "height": 2.5}],
                "doors": [{"id": "ex", "x": 0.8, "y": 0, "width": 0.9, "is_exit": True}],
                "furniture": [
                    {"id": "tbl", "name": "Table", "x": 0.75, "y": 0.75, "width": 1.0, "height": 1.0, "room_id": "r1"}
                ],
            }
        )
        rep_blocked = analyze_floorplan(plan_blocked)
        self.assertTrue(any(f.code == "MISSING_TURNING_CIRCLE" for f in rep_blocked.findings))

        # 3.0m x 3.0m room with table in corner still has room for 1.5m turning circle
        plan_ok = parse_floorplan(
            {
                "units": "m",
                "rooms": [{"id": "r1", "x": 0, "y": 0, "width": 3.0, "height": 3.0}],
                "doors": [{"id": "ex", "x": 1.0, "y": 0, "width": 0.9, "is_exit": True}],
                "furniture": [
                    {"id": "desk", "name": "Desk", "x": 0.0, "y": 0.0, "width": 1.0, "height": 1.0, "room_id": "r1"}
                ],
            }
        )
        rep_ok = analyze_floorplan(plan_ok)
        self.assertTrue(rep_ok.passed, msg=f"Expected pass, got: {rep_ok.findings}")


if __name__ == "__main__":
    unittest.main()
