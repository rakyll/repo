"""Tests for parser normalization, area calculations, and wall lengths."""

from __future__ import annotations

import json
import unittest

from floorplan import ParseError, compute_area_report, parse_json, wall_length


SAMPLE_SPEC = {
    "title": "Two Bedroom Flat",
    "units": "m",
    "rooms": [
        {"id": "living", "name": "Living Room", "x": 0, "y": 0, "width": 5, "height": 4},
        {"id": "kitchen", "name": "Kitchen", "x": 5, "y": 0, "width": 3, "height": 4},
    ],
    "walls": [
        {"id": "w_top", "x1": 0, "y1": 0, "x2": 8, "y2": 0, "kind": "exterior"},
        {"id": "w_bot", "x1": 0, "y1": 4, "x2": 8, "y2": 4, "kind": "exterior"},
        {"id": "w_left", "x1": 0, "y1": 0, "x2": 0, "y2": 4, "kind": "exterior"},
        {"id": "w_right", "x1": 8, "y1": 0, "x2": 8, "y2": 4, "kind": "exterior"},
        {"id": "w_div", "x1": 5, "y1": 0, "x2": 5, "y2": 4, "kind": "interior"},
    ],
    "doors": [
        {"id": "d1", "x": 5, "y": 1.5, "width": 0.9, "orientation": "vertical", "wall_id": "w_div"}
    ],
    "windows": [
        {"id": "win1", "x": 1.5, "y": 0, "width": 1.6, "orientation": "horizontal", "wall_id": "w_top"}
    ],
    "furniture": [
        {"id": "sofa", "name": "Sofa", "x": 0.5, "y": 0.5, "width": 2.2, "height": 0.9, "room_id": "living"}
    ],
}


class TestGeometryAndParser(unittest.TestCase):
    def test_area_and_wall_lengths(self) -> None:
        plan = parse_json(json.dumps(SAMPLE_SPEC))
        report = compute_area_report(plan)

        self.assertEqual(report["room_count"], 2)
        self.assertAlmostEqual(report["total_area"], 32.0)
        self.assertAlmostEqual(report["total_area_sqm"], 32.0)
        self.assertEqual(report["rooms"][0]["area"], 20.0)
        self.assertEqual(report["rooms"][1]["area"], 12.0)

        # Exterior: 8 + 8 + 4 + 4 = 24, Interior: 4, Total: 28
        self.assertAlmostEqual(report["total_wall_length"], 28.0)
        self.assertAlmostEqual(report["wall_lengths_by_kind"]["exterior"], 24.0)
        self.assertAlmostEqual(report["wall_lengths_by_kind"]["interior"], 4.0)

    def test_diagonal_wall_length(self) -> None:
        spec = {
            "walls": [{"id": "diag", "x1": 0, "y1": 0, "x2": 3, "y2": 4}],
        }
        plan = parse_json(json.dumps(spec))
        self.assertAlmostEqual(wall_length(plan.walls[0]), 5.0)

    def test_scale_and_units_normalization(self) -> None:
        spec = {
            "units": "ft",
            "scale": 2.0,
            "rooms": [{"id": "r1", "name": "Den", "x": 1, "y": 1, "width": 5, "height": 5}],
        }
        plan = parse_json(json.dumps(spec))
        self.assertEqual(plan.scale, 1.0)
        self.assertAlmostEqual(plan.rooms[0].x, 2.0)
        self.assertAlmostEqual(plan.rooms[0].width, 10.0)
        report = compute_area_report(plan)
        self.assertAlmostEqual(report["total_area"], 100.0)
        # 100 sq ft = 100 * 0.3048^2 = 9.290304 sqm
        self.assertAlmostEqual(report["total_area_sqm"], 9.290304, places=5)

    def test_invalid_json_raises_parse_error(self) -> None:
        with self.assertRaises(ParseError):
            parse_json("{not valid json")

    def test_unsupported_units_raises_parse_error(self) -> None:
        with self.assertRaises(ParseError):
            parse_json(json.dumps({"units": "yards"}))


if __name__ == "__main__":
    unittest.main()
