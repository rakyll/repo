"""Unit tests for plancheck.models and plancheck.rules."""

import unittest

from plancheck.models import FloorplanError, parse_floorplan
from plancheck.rules import lint_floorplan


class TestRules(unittest.TestCase):
    def test_clean_floorplan_has_no_defects(self) -> None:
        fp = parse_floorplan(
            {
                "bounds": {"x": 0, "y": 0, "width": 1000, "height": 800},
                "min_walkway": 60,
                "rooms": [
                    {"id": "r1", "x": 0, "y": 0, "width": 500, "height": 800},
                    {"id": "r2", "x": 500, "y": 0, "width": 500, "height": 800},
                ],
                "furniture": [
                    {"id": "f1", "room_id": "r1", "x": 50, "y": 100, "width": 100, "height": 80},
                    {"id": "f2", "room_id": "r1", "x": 230, "y": 100, "width": 100, "height": 80},
                ],
                "openings": [
                    {
                        "id": "d1",
                        "type": "door",
                        "x": 200,
                        "y": 0,
                        "width": 90,
                        "height": 10,
                        "swing_direction": "south",
                        "clearance_depth": 80,
                    }
                ],
            }
        )
        self.assertEqual(lint_floorplan(fp), [])

    def test_overlapping_rooms_and_furniture(self) -> None:
        fp = parse_floorplan(
            {
                "width": 1000,
                "height": 800,
                "rooms": [
                    {"id": "r1", "x": 0, "y": 0, "width": 500, "height": 500},
                    {"id": "r2", "x": 450, "y": 0, "width": 500, "height": 500},
                ],
                "furniture": [
                    {"id": "sofa", "x": 100, "y": 100, "width": 200, "height": 100},
                    {"id": "table", "x": 250, "y": 150, "width": 100, "height": 100},
                ],
            }
        )
        defects = lint_floorplan(fp)
        rule_ids = [d.rule_id for d in defects]
        self.assertIn("PC101", rule_ids)
        self.assertIn("PC102", rule_ids)
        pc101 = next(d for d in defects if d.rule_id == "PC101")
        self.assertEqual(pc101.element_ids, ("r1", "r2"))
        self.assertEqual(pc101.coordinates["x"], 450.0)
        self.assertEqual(pc101.coordinates["width"], 50.0)

    def test_out_of_bounds_elements(self) -> None:
        fp = parse_floorplan(
            {
                "bounds": {"x": 0, "y": 0, "width": 500, "height": 500},
                "rooms": [
                    {"id": "r_oob", "x": 400, "y": 0, "width": 150, "height": 300},
                    {"id": "r_ok", "x": 0, "y": 0, "width": 300, "height": 300},
                ],
                "furniture": [
                    {"id": "f_oob", "x": -10, "y": 50, "width": 50, "height": 50},
                    {"id": "f_outside_room", "room_id": "r_ok", "x": 260, "y": 50, "width": 80, "height": 50},
                ],
                "openings": [
                    {"id": "w_oob", "type": "window", "x": 480, "y": 100, "width": 40, "height": 10},
                ],
            }
        )
        defects = lint_floorplan(fp)
        by_rule = {d.rule_id: d for d in defects}
        self.assertIn("PC201", by_rule)
        self.assertEqual(by_rule["PC201"].element_ids, ("r_oob",))
        self.assertIn("PC202", by_rule)
        self.assertEqual(by_rule["PC202"].element_ids, ("f_oob",))
        self.assertIn("PC203", by_rule)
        self.assertEqual(by_rule["PC203"].element_ids, ("w_oob",))
        self.assertIn("PC204", by_rule)
        self.assertEqual(by_rule["PC204"].element_ids, ("f_outside_room", "r_ok"))

    def test_blocked_doors_and_windows(self) -> None:
        fp = parse_floorplan(
            {
                "width": 800,
                "height": 600,
                "furniture": [
                    {"id": "cabinet", "x": 110, "y": 30, "width": 80, "height": 60},
                    {"id": "desk", "x": 10, "y": 250, "width": 80, "height": 120},
                ],
                "doors": [
                    {
                        "id": "front_door",
                        "x": 100,
                        "y": 0,
                        "width": 90,
                        "height": 10,
                        "swing_direction": "south",
                        "clearance_depth": 80,
                    }
                ],
                "windows": [
                    {
                        "id": "west_window",
                        "x": 0,
                        "y": 260,
                        "width": 10,
                        "height": 100,
                        "clearance": {"x": 10, "y": 260, "width": 40, "height": 100},
                    }
                ],
            }
        )
        defects = lint_floorplan(fp)
        rule_ids = [d.rule_id for d in defects]
        self.assertIn("PC301", rule_ids)
        self.assertIn("PC302", rule_ids)

    def test_walkway_clearance_and_flush_exemption(self) -> None:
        fp = parse_floorplan(
            {
                "width": 800,
                "height": 600,
                "min_walkway": 60,
                "rooms": [
                    {"id": "r1", "x": 0, "y": 0, "width": 400, "height": 600},
                    {"id": "r2", "x": 400, "y": 0, "width": 400, "height": 600},
                ],
                "furniture": [
                    {"id": "a", "room_id": "r1", "x": 50, "y": 50, "width": 100, "height": 100},
                    # 30 cm gap from 'a' -> should trigger PC401
                    {"id": "b", "room_id": "r1", "x": 180, "y": 50, "width": 100, "height": 100},
                    # Flush against 'b' (0 cm gap) -> should NOT trigger PC401
                    {"id": "c", "room_id": "r1", "x": 280, "y": 50, "width": 50, "height": 100},
                    # Different room, 20 cm from 'c' across wall -> should NOT trigger PC401
                    {"id": "d", "room_id": "r2", "x": 350, "y": 50, "width": 50, "height": 100},
                ],
            }
        )
        defects = lint_floorplan(fp)
        pc401 = [d for d in defects if d.rule_id == "PC401"]
        self.assertEqual(len(pc401), 1)
        self.assertEqual(pc401[0].element_ids, ("a", "b"))
        self.assertAlmostEqual(pc401[0].coordinates["clearance"], 30.0)

    def test_schema_validation_errors(self) -> None:
        with self.assertRaises(FloorplanError):
            parse_floorplan({})
        with self.assertRaises(FloorplanError):
            parse_floorplan({"width": -10, "height": 100})
        with self.assertRaises(FloorplanError):
            parse_floorplan(
                {
                    "width": 500,
                    "height": 500,
                    "rooms": [
                        {"id": "dup", "x": 0, "y": 0, "width": 100, "height": 100},
                        {"id": "dup", "x": 100, "y": 0, "width": 100, "height": 100},
                    ],
                }
            )


if __name__ == "__main__":
    unittest.main()
