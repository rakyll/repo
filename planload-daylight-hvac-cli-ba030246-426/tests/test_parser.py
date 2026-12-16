"""Unit tests for planload.parser."""

import json
import tempfile
import unittest
from pathlib import Path

from planload.errors import ParseError, ValidationError
from planload.parser import UNIT_TO_METERS, load_floorplan, parse_floorplan


class TestParser(unittest.TestCase):
    def test_parse_minimal_meters_with_rect_shorthand(self) -> None:
        data = {
            "name": "Studio",
            "units": "m",
            "rooms": [
                {"id": "r1", "name": "Living", "x": 0, "y": 0, "width": 5, "height": 4},
            ],
            "windows": [
                {"id": "w1", "x": 2.5, "y": 4.0, "width": 2.0, "orientation": "S", "room_id": "r1"},
            ],
        }
        spec = parse_floorplan(data)
        self.assertEqual(spec.name, "Studio")
        self.assertEqual(spec.units, "m")
        self.assertEqual(spec.scale, 1.0)
        self.assertEqual(len(spec.rooms), 1)
        self.assertEqual(len(spec.rooms[0].points), 4)
        self.assertEqual(len(spec.windows), 1)
        self.assertEqual(spec.windows[0].height_m, 1.2)

    def test_supported_units_and_scale(self) -> None:
        for unit in ("m", "cm", "mm", "ft", "in"):
            self.assertIn(unit, UNIT_TO_METERS)
            spec = parse_floorplan(
                {
                    "units": unit.upper(),
                    "scale": 2.0,
                    "rooms": [
                        {"id": "r1", "points": [[0, 0], [10, 0], [10, 10], [0, 10]]},
                    ],
                }
            )
            self.assertEqual(spec.units, unit)
            self.assertEqual(spec.scale, 2.0)

    def test_rejects_invalid_units(self) -> None:
        with self.assertRaises(ValidationError):
            parse_floorplan(
                {
                    "units": "yards",
                    "rooms": [{"id": "r1", "x": 0, "y": 0, "width": 4, "height": 4}],
                }
            )

    def test_rejects_empty_rooms_or_duplicate_ids(self) -> None:
        with self.assertRaises(ValidationError):
            parse_floorplan({"units": "m", "rooms": []})

        with self.assertRaises(ValidationError):
            parse_floorplan(
                {
                    "units": "m",
                    "rooms": [
                        {"id": "dup", "x": 0, "y": 0, "width": 3, "height": 3},
                        {"id": "dup", "x": 3, "y": 0, "width": 3, "height": 3},
                    ],
                }
            )

    def test_rejects_unknown_room_ref_on_window(self) -> None:
        with self.assertRaises(ValidationError):
            parse_floorplan(
                {
                    "units": "m",
                    "rooms": [{"id": "r1", "x": 0, "y": 0, "width": 4, "height": 4}],
                    "windows": [{"id": "w1", "x": 2, "y": 4, "width": 1, "room_id": "missing"}],
                }
            )

    def test_load_floorplan_from_file_and_missing_file(self) -> None:
        with self.assertRaises(ParseError):
            load_floorplan("/nonexistent/path/floorplan.json")

        with tempfile.TemporaryDirectory() as tmpdir:
            bad_path = Path(tmpdir) / "bad.json"
            bad_path.write_text("{not valid json", encoding="utf-8")
            with self.assertRaises(ParseError):
                load_floorplan(bad_path)

            good_path = Path(tmpdir) / "good.json"
            good_path.write_text(
                json.dumps(
                    {
                        "units": "ft",
                        "rooms": [{"id": "r1", "x": 0, "y": 0, "width": 12, "height": 10}],
                    }
                ),
                encoding="utf-8",
            )
            spec = load_floorplan(good_path)
            self.assertEqual(spec.units, "ft")
            self.assertEqual(spec.rooms[0].id, "r1")


if __name__ == "__main__":
    unittest.main()
