"""Unit tests for parser and validator."""

import unittest

from plancad.errors import ParseError, ValidationError
from plancad.parser import parse_floorplan_dict, parse_floorplan_json
from plancad.validator import validate_floorplan


class TestParserAndValidator(unittest.TestCase):
    def test_parse_and_validate_complete_schema(self) -> None:
        raw = {
            "title": "Two Room Plan",
            "units": "m",
            "scale": 1.0,
            "width": 10.0,
            "height": 8.0,
            "rooms": [
                {
                    "id": "living",
                    "name": "Living Room",
                    "points": [[0, 0], [5, 0], [5, 4], [0, 4]],
                },
                {
                    "id": "kitchen",
                    "label": "Kitchen",
                    "x": 5,
                    "y": 0,
                    "width": 4,
                    "height": 4,
                },
            ],
            "walls": [
                {"id": "w_south", "start": [0, 0], "end": [9, 0], "thickness": 0.2},
                {"id": "w_north", "x1": 0, "y1": 4, "x2": 9, "y2": 4, "thickness": 0.2},
            ],
            "doors": [
                {"id": "d1", "wall_id": "w_south", "offset": 1.0, "width": 0.9, "height": 2.1},
            ],
            "windows": [
                {"id": "win1", "wall_id": "w_north", "offset": 2.0, "width": 1.5, "height": 1.2, "sill_height": 0.9},
            ],
            "furniture": [{"type": "sofa", "x": 1.5, "y": 2.0}],
        }
        fp = parse_floorplan_dict(raw)
        validate_floorplan(fp)

        self.assertEqual(fp.title, "Two Room Plan")
        self.assertEqual(len(fp.rooms), 2)
        self.assertAlmostEqual(fp.rooms[0].area, 20.0)
        self.assertAlmostEqual(fp.rooms[1].area, 16.0)
        self.assertEqual(len(fp.walls), 2)
        self.assertAlmostEqual(fp.walls[0].length, 9.0)
        self.assertEqual(len(fp.doors), 1)
        self.assertEqual(len(fp.windows), 1)
        self.assertEqual(len(fp.furniture), 1)

    def test_snap_opening_by_position(self) -> None:
        raw = {
            "walls": [
                {"id": "w1", "start": {"x": 0, "y": 0}, "end": {"x": 6, "y": 0}},
            ],
            "doors": [
                {"id": "d1", "position": [3.0, 0.05], "width": 1.0},
            ],
        }
        fp = parse_floorplan_dict(raw)
        validate_floorplan(fp)
        self.assertEqual(fp.doors[0].wall_id, "w1")
        self.assertAlmostEqual(fp.doors[0].offset or 0.0, 2.5)

    def test_parse_errors(self) -> None:
        with self.assertRaises(ParseError):
            parse_floorplan_json("{bad json")
        with self.assertRaises(ParseError):
            parse_floorplan_dict(["not", "a", "dict"])
        with self.assertRaises(ParseError):
            parse_floorplan_dict({"scale": True})
        with self.assertRaises(ParseError):
            parse_floorplan_dict({"walls": [{"start": [0, 0]}]})

    def test_validation_errors(self) -> None:
        # Zero-length wall
        fp_zero_wall = parse_floorplan_dict({"walls": [{"id": "w1", "start": [1, 1], "end": [1, 1]}]})
        with self.assertRaises(ValidationError):
            validate_floorplan(fp_zero_wall)

        # Degenerate room
        fp_bad_room = parse_floorplan_dict({"rooms": [{"id": "r1", "points": [[0, 0], [1, 0], [2, 0]]}]})
        with self.assertRaises(ValidationError):
            validate_floorplan(fp_bad_room)

        # Unknown wall_id
        fp_bad_ref = parse_floorplan_dict({
            "walls": [{"id": "w1", "start": [0, 0], "end": [4, 0]}],
            "doors": [{"id": "d1", "wall_id": "missing", "offset": 1.0, "width": 0.9}],
        })
        with self.assertRaises(ValidationError):
            validate_floorplan(fp_bad_ref)

        # Opening exceeds wall length
        fp_oob = parse_floorplan_dict({
            "walls": [{"id": "w1", "start": [0, 0], "end": [2, 0]}],
            "windows": [{"id": "win1", "wall_id": "w1", "offset": 1.5, "width": 1.0}],
        })
        with self.assertRaises(ValidationError):
            validate_floorplan(fp_oob)

        # Overlapping openings
        fp_overlap = parse_floorplan_dict({
            "walls": [{"id": "w1", "start": [0, 0], "end": [5, 0]}],
            "doors": [{"id": "d1", "wall_id": "w1", "offset": 1.0, "width": 1.0}],
            "windows": [{"id": "win1", "wall_id": "w1", "offset": 1.5, "width": 1.0}],
        })
        with self.assertRaises(ValidationError):
            validate_floorplan(fp_overlap)


if __name__ == "__main__":
    unittest.main()
