"""Unit tests for plangen.models and spec validation."""

from __future__ import annotations

import unittest

from plangen.errors import SpecValidationError
from plangen.models import parse_spec


class TestParseSpec(unittest.TestCase):
    def test_valid_spec_and_defaults(self) -> None:
        raw = {
            "footprint": {"width": 10, "height": 8, "units": "m"},
            "rooms": [
                {
                    "id": "living",
                    "name": "Living Room",
                    "type": "living",
                    "target_area": 30,
                    "min_area": 22,
                    "needs_exterior_wall": True,
                },
                {
                    "id": "kitchen",
                    "name": "Kitchen",
                    "type": "kitchen",
                    "target_area": 18,
                    "min_area": 12,
                    "min_windows": 2,
                },
            ],
            "adjacencies": [["living", "kitchen"], {"a": "kitchen", "b": "living"}],
        }
        spec = parse_spec(raw)
        self.assertEqual(spec.footprint.width, 10.0)
        self.assertEqual(spec.footprint.height, 8.0)
        self.assertEqual(spec.footprint.units, "m")
        self.assertEqual(len(spec.rooms), 2)
        self.assertTrue(spec.rooms[0].needs_exterior_wall)
        self.assertTrue(spec.rooms[1].needs_exterior_wall)
        self.assertEqual(spec.rooms[1].min_windows, 2)
        # Deduplicated canonical adjacency
        self.assertEqual(spec.adjacencies, [("kitchen", "living")])

    def test_top_level_exterior_walls(self) -> None:
        raw = {
            "footprint": {"width": 8, "height": 8},
            "rooms": [{"id": "bed", "target_area": 16}],
            "exterior_walls": ["bed"],
        }
        spec = parse_spec(raw)
        self.assertTrue(spec.rooms[0].needs_exterior_wall)

    def test_invalid_root_type(self) -> None:
        with self.assertRaises(SpecValidationError):
            parse_spec(["not", "a", "dict"])

    def test_missing_or_negative_footprint(self) -> None:
        with self.assertRaises(SpecValidationError):
            parse_spec({"rooms": [{"id": "a", "target_area": 10}]})
        with self.assertRaises(SpecValidationError):
            parse_spec(
                {"footprint": {"width": -5, "height": 5}, "rooms": [{"id": "a", "target_area": 10}]}
            )

    def test_duplicate_room_ids(self) -> None:
        with self.assertRaises(SpecValidationError):
            parse_spec(
                {
                    "footprint": {"width": 10, "height": 10},
                    "rooms": [
                        {"id": "r1", "target_area": 10},
                        {"id": "r1", "target_area": 12},
                    ],
                }
            )

    def test_min_area_exceeds_target_area(self) -> None:
        with self.assertRaises(SpecValidationError):
            parse_spec(
                {
                    "footprint": {"width": 10, "height": 10},
                    "rooms": [{"id": "r1", "target_area": 10, "min_area": 15}],
                }
            )

    def test_unknown_adjacency_and_self_loop(self) -> None:
        with self.assertRaises(SpecValidationError):
            parse_spec(
                {
                    "footprint": {"width": 10, "height": 10},
                    "rooms": [{"id": "r1", "target_area": 10}],
                    "adjacencies": [["r1", "missing"]],
                }
            )
        with self.assertRaises(SpecValidationError):
            parse_spec(
                {
                    "footprint": {"width": 10, "height": 10},
                    "rooms": [{"id": "r1", "target_area": 10}],
                    "adjacencies": [["r1", "r1"]],
                }
            )


if __name__ == "__main__":
    unittest.main()
