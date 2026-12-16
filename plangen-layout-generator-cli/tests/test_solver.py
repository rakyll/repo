"""Unit tests for plangen.solver."""

from __future__ import annotations

import unittest

from plangen.errors import InfeasibleLayoutError
from plangen.models import parse_spec
from plangen.solver import solve_layout


def _sample_house_spec() -> dict:
    return {
        "footprint": {"width": 12, "height": 10, "units": "m"},
        "rooms": [
            {
                "id": "living",
                "name": "Living Room",
                "type": "living",
                "target_area": 36,
                "min_area": 28,
                "color": "#DDEEFF",
                "needs_exterior_wall": True,
                "min_windows": 2,
            },
            {
                "id": "kitchen",
                "name": "Kitchen",
                "type": "kitchen",
                "target_area": 24,
                "min_area": 18,
                "needs_exterior_wall": True,
            },
            {
                "id": "bed1",
                "name": "Primary Bedroom",
                "type": "bedroom",
                "target_area": 30,
                "min_area": 24,
                "needs_exterior_wall": True,
            },
            {
                "id": "bath1",
                "name": "Bathroom",
                "type": "bathroom",
                "target_area": 12,
                "min_area": 8,
            },
            {
                "id": "hall",
                "name": "Hallway",
                "type": "hallway",
                "target_area": 18,
                "min_area": 12,
            },
        ],
        "adjacencies": [
            ["living", "kitchen"],
            ["living", "hall"],
            ["hall", "bed1"],
            ["hall", "bath1"],
        ],
    }


class TestSolver(unittest.TestCase):
    def test_deterministic_output(self) -> None:
        spec = parse_spec(_sample_house_spec())
        res1 = solve_layout(spec).to_dict()
        res2 = solve_layout(spec).to_dict()
        self.assertEqual(res1, res2)

    def test_schema_compatibility_and_compliance(self) -> None:
        spec = parse_spec(_sample_house_spec())
        result = solve_layout(spec)
        data = result.to_dict()

        # Top-level keys compatible with floorplan-svg-area-cli + compliance_report
        for key in ("units", "footprint", "rooms", "walls", "doors", "windows", "compliance_report"):
            self.assertIn(key, data)

        self.assertEqual(data["units"], "m")
        self.assertEqual(len(data["rooms"]), 5)

        for room in data["rooms"]:
            for rk in ("id", "name", "type", "x", "y", "width", "height", "area", "color"):
                self.assertIn(rk, room)
            self.assertGreater(room["width"], 0)
            self.assertGreater(room["height"], 0)
            self.assertGreaterEqual(room["x"], 0)
            self.assertGreaterEqual(room["y"], 0)
            self.assertLessEqual(room["x"] + room["width"], 12.0 + 1e-4)
            self.assertLessEqual(room["y"] + room["height"], 10.0 + 1e-4)

        report = data["compliance_report"]
        self.assertTrue(report["compliant"], msg=f"Violations: {report['violations']}")
        self.assertEqual(report["summary"]["overlap_count"], 0)
        self.assertEqual(report["summary"]["area_violations"], 0)
        self.assertEqual(report["summary"]["adjacency_satisfied"], 4)
        self.assertEqual(report["summary"]["exterior_wall_satisfied"], 3)

        # Doors and windows placed
        self.assertEqual(len(data["doors"]), 4)
        self.assertEqual(len(data["windows"]), 4)  # 2 for living, 1 kitchen, 1 bed1

        # Verify every window lies on footprint exterior
        for win in data["windows"]:
            on_ext = (
                abs(win["x"] - 0.0) < 1e-4
                or abs(win["x"] - 12.0) < 1e-4
                or abs(win["y"] - 0.0) < 1e-4
                or abs(win["y"] - 10.0) < 1e-4
            )
            self.assertTrue(on_ext, msg=f"Window not on exterior wall: {win}")

    def test_scaled_target_areas_fit_footprint(self) -> None:
        raw = {
            "footprint": {"width": 10, "height": 10, "units": "m"},
            "rooms": [
                {"id": "a", "target_area": 70, "min_area": 40},
                {"id": "b", "target_area": 70, "min_area": 40},
            ],
            "adjacencies": [["a", "b"]],
        }
        result = solve_layout(parse_spec(raw))
        self.assertTrue(result.compliance_report["compliant"])
        total_area = sum(r.area for r in result.rooms)
        self.assertAlmostEqual(total_area, 100.0, places=3)

    def test_infeasible_min_area_raises(self) -> None:
        raw = {
            "footprint": {"width": 5, "height": 5, "units": "m"},
            "rooms": [
                {"id": "a", "target_area": 20, "min_area": 15},
                {"id": "b", "target_area": 20, "min_area": 15},
            ],
        }
        with self.assertRaises(InfeasibleLayoutError):
            solve_layout(parse_spec(raw))

    def test_impossible_k5_adjacency_reports_violation(self) -> None:
        # 5 mutually adjacent rooms cannot all share walls in 2D planar rectangle layout
        ids = ["r1", "r2", "r3", "r4", "r5"]
        adjs = [[ids[i], ids[j]] for i in range(5) for j in range(i + 1, 5)]
        raw = {
            "footprint": {"width": 10, "height": 10, "units": "m"},
            "rooms": [{"id": rid, "target_area": 20, "min_area": 15} for rid in ids],
            "adjacencies": adjs,
        }
        result = solve_layout(parse_spec(raw))
        self.assertFalse(result.compliance_report["compliant"])
        self.assertGreater(len(result.compliance_report["violations"]), 0)


if __name__ == "__main__":
    unittest.main()
