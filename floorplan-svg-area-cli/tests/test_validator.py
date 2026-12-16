"""Tests for geometric and semantic validation."""

from __future__ import annotations

import json
import unittest

from floorplan import ValidationError, parse_json, validate_floorplan


class TestValidator(unittest.TestCase):
    def test_adjacent_touching_rooms_are_valid(self) -> None:
        spec = {
            "rooms": [
                {"id": "r1", "x": 0, "y": 0, "width": 4, "height": 4},
                {"id": "r2", "x": 4, "y": 0, "width": 3, "height": 4},
            ]
        }
        plan = parse_json(json.dumps(spec))
        validate_floorplan(plan)

    def test_overlapping_rooms_flagged(self) -> None:
        spec = {
            "rooms": [
                {"id": "r1", "x": 0, "y": 0, "width": 4, "height": 4},
                {"id": "r2", "x": 3, "y": 1, "width": 3, "height": 3},
            ]
        }
        plan = parse_json(json.dumps(spec))
        with self.assertRaises(ValidationError) as ctx:
            validate_floorplan(plan)
        codes = [i.code for i in ctx.exception.issues]
        self.assertIn("overlapping_rooms", codes)

    def test_non_positive_dimensions_flagged(self) -> None:
        spec = {
            "rooms": [{"id": "r1", "x": 0, "y": 0, "width": 0, "height": 4}],
            "walls": [{"id": "w1", "x1": 1, "y1": 1, "x2": 1, "y2": 1, "thickness": -0.1}],
            "doors": [{"id": "d1", "x": 0, "y": 0, "width": -1}],
            "windows": [{"id": "win1", "x": 0, "y": 0, "width": 0}],
            "furniture": [{"id": "f1", "x": 0, "y": 0, "width": 1, "height": 0}],
        }
        plan = parse_json(json.dumps(spec))
        with self.assertRaises(ValidationError) as ctx:
            validate_floorplan(plan)
        codes = [i.code for i in ctx.exception.issues]
        self.assertGreaterEqual(codes.count("invalid_dimension"), 5)

    def test_door_outside_wall_flagged(self) -> None:
        spec = {
            "walls": [{"id": "w1", "x1": 0, "y1": 0, "x2": 4, "y2": 0}],
            "doors": [{"id": "d1", "x": 3.5, "y": 0, "width": 1.0, "wall_id": "w1"}],
        }
        plan = parse_json(json.dumps(spec))
        with self.assertRaises(ValidationError) as ctx:
            validate_floorplan(plan)
        self.assertEqual(ctx.exception.issues[0].code, "out_of_bounds")

    def test_window_not_on_any_wall_or_room_flagged(self) -> None:
        spec = {
            "rooms": [{"id": "r1", "x": 0, "y": 0, "width": 4, "height": 4}],
            "windows": [{"id": "win1", "x": 10, "y": 10, "width": 1.2}],
        }
        plan = parse_json(json.dumps(spec))
        with self.assertRaises(ValidationError) as ctx:
            validate_floorplan(plan)
        self.assertEqual(ctx.exception.issues[0].code, "out_of_bounds")

    def test_furniture_outside_room_flagged(self) -> None:
        spec = {
            "rooms": [{"id": "r1", "x": 0, "y": 0, "width": 4, "height": 4}],
            "furniture": [
                {"id": "bed", "name": "Bed", "x": 3, "y": 1, "width": 2, "height": 2, "room_id": "r1"}
            ],
        }
        plan = parse_json(json.dumps(spec))
        with self.assertRaises(ValidationError) as ctx:
            validate_floorplan(plan)
        self.assertEqual(ctx.exception.issues[0].code, "out_of_bounds")

    def test_duplicate_ids_flagged(self) -> None:
        spec = {
            "rooms": [
                {"id": "r1", "x": 0, "y": 0, "width": 2, "height": 2},
                {"id": "r1", "x": 2, "y": 0, "width": 2, "height": 2},
            ]
        }
        plan = parse_json(json.dumps(spec))
        with self.assertRaises(ValidationError) as ctx:
            validate_floorplan(plan)
        self.assertEqual(ctx.exception.issues[0].code, "duplicate_id")


if __name__ == "__main__":
    unittest.main()
