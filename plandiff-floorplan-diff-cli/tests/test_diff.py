import unittest

from plandiff.diff import RegressionConfig, diff_plans
from plandiff.schema import parse_floorplan


class TestDiffEngine(unittest.TestCase):
    def test_unit_aware_unchanged_across_units(self) -> None:
        a = parse_floorplan(
            {
                "title": "Rev 1",
                "units": "m",
                "rooms": [{"id": "r1", "name": "Kitchen", "x": 0, "y": 0, "width": 4, "height": 3}],
                "walls": [{"id": "w1", "x1": 0, "y1": 0, "x2": 4, "y2": 0, "thickness": 0.2}],
                "doors": [{"id": "d1", "x": 1, "y": 0, "width": 0.9}],
                "windows": [{"id": "win1", "x": 2.5, "y": 0, "width": 1.2}],
                "furniture": [{"id": "f1", "x": 1, "y": 1, "width": 2, "height": 1}],
            }
        )
        b = parse_floorplan(
            {
                "title": "Rev 2",
                "units": "cm",
                "rooms": [{"id": "r1", "name": "Kitchen", "x": 0, "y": 0, "width": 400, "height": 300}],
                "walls": [{"id": "w1", "x1": 0, "y1": 0, "x2": 400, "y2": 0, "thickness": 20}],
                "doors": [{"id": "d1", "x": 100, "y": 0, "width": 90}],
                "windows": [{"id": "win1", "x": 250, "y": 0, "width": 120}],
                "furniture": [{"id": "f1", "x": 100, "y": 100, "width": 200, "height": 100}],
            }
        )
        res = diff_plans(a, b)
        self.assertFalse(res.summary["has_changes"])
        self.assertAlmostEqual(res.summary["room_area_m2"]["delta"], 0.0)
        self.assertAlmostEqual(res.summary["wall_length_m"]["delta"], 0.0)

    def test_all_change_types_and_deltas(self) -> None:
        a = parse_floorplan(
            {
                "units": "m",
                "rooms": [
                    {"id": "r_resized", "name": "Living", "x": 0, "y": 0, "width": 4, "height": 4},
                    {"id": "r_removed", "name": "Pantry", "x": 4, "y": 0, "width": 2, "height": 2},
                ],
                "walls": [
                    {"id": "w_resized", "x1": 0, "y1": 0, "x2": 4, "y2": 0},
                    {"id": "w_moved", "x1": 0, "y1": 4, "x2": 4, "y2": 4},
                ],
                "doors": [
                    {"id": "d_moved", "x": 1, "y": 0, "width": 0.9, "swing": "in"},
                    {"id": "d_mod", "x": 2, "y": 0, "width": 0.9, "swing": "in"},
                ],
                "windows": [
                    {"id": "win_kept", "x": 0.5, "y": 4, "width": 1.2},
                ],
                "furniture": [
                    {"id": "f_moved_resized", "x": 1, "y": 1, "width": 1, "height": 1},
                ],
            }
        )
        b = parse_floorplan(
            {
                "units": "m",
                "rooms": [
                    {"id": "r_resized", "name": "Living", "x": 0, "y": 0, "width": 5, "height": 4},
                    {"id": "r_added", "name": "Study", "x": 5, "y": 0, "width": 3, "height": 3},
                ],
                "walls": [
                    {"id": "w_resized", "x1": 0, "y1": 0, "x2": 5, "y2": 0},
                    {"id": "w_moved", "x1": 0, "y1": 5, "x2": 4, "y2": 5},
                ],
                "doors": [
                    {"id": "d_moved", "x": 2, "y": 0, "width": 0.9, "swing": "in"},
                    {"id": "d_mod", "x": 2, "y": 0, "width": 0.9, "swing": "out"},
                ],
                "windows": [
                    {"id": "win_kept", "x": 0.5, "y": 4, "width": 1.2},
                    {"id": "win_added", "x": 3, "y": 0, "width": 1.5},
                ],
                "furniture": [
                    {"id": "f_moved_resized", "x": 2, "y": 2, "width": 2, "height": 1},
                ],
            }
        )
        res = diff_plans(a, b)
        self.assertTrue(res.summary["has_changes"])

        rooms = {ed.id: ed for ed in res.categories["rooms"]}
        self.assertEqual(rooms["r_resized"].status, "resized")
        self.assertAlmostEqual(rooms["r_resized"].d_width, 1.0)
        self.assertAlmostEqual(rooms["r_resized"].d_area, 4.0)
        self.assertEqual(rooms["r_removed"].status, "removed")
        self.assertAlmostEqual(rooms["r_removed"].d_area, -4.0)
        self.assertEqual(rooms["r_added"].status, "added")
        self.assertAlmostEqual(rooms["r_added"].d_area, 9.0)

        walls = {ed.id: ed for ed in res.categories["walls"]}
        self.assertEqual(walls["w_resized"].status, "resized")
        self.assertAlmostEqual(walls["w_resized"].d_length, 1.0)
        self.assertEqual(walls["w_moved"].status, "moved")
        self.assertAlmostEqual(walls["w_moved"].dy, 1.0)

        doors = {ed.id: ed for ed in res.categories["doors"]}
        self.assertEqual(doors["d_moved"].status, "moved")
        self.assertAlmostEqual(doors["d_moved"].dx, 1.0)
        self.assertEqual(doors["d_mod"].status, "modified")
        self.assertIn("swing", doors["d_mod"].property_changes)

        windows = {ed.id: ed for ed in res.categories["windows"]}
        self.assertEqual(windows["win_kept"].status, "unchanged")
        self.assertEqual(windows["win_added"].status, "added")

        furn = {ed.id: ed for ed in res.categories["furniture"]}
        self.assertEqual(furn["f_moved_resized"].status, "moved_and_resized")
        self.assertAlmostEqual(furn["f_moved_resized"].d_area, 1.0)

        # Total room area: before 16+4=20, after 20+9=29 -> +9
        self.assertAlmostEqual(res.summary["room_area_m2"]["before"], 20.0)
        self.assertAlmostEqual(res.summary["room_area_m2"]["after"], 29.0)
        self.assertAlmostEqual(res.summary["room_area_m2"]["delta"], 9.0)

    def test_regression_checks(self) -> None:
        a = parse_floorplan(
            {
                "units": "m",
                "rooms": [{"id": "r1", "x": 0, "y": 0, "width": 5, "height": 4}],
                "doors": [{"id": "d1", "x": 1, "y": 0, "width": 0.9}],
                "furniture": [
                    {"id": "f1", "x": 0.5, "y": 0.5, "width": 1.0, "height": 1.0},
                    {"id": "f2", "x": 3.0, "y": 0.5, "width": 1.0, "height": 1.0},
                ],
            }
        )
        b = parse_floorplan(
            {
                "units": "m",
                "rooms": [{"id": "r1", "x": 0, "y": 0, "width": 4, "height": 3}],
                "doors": [{"id": "d1", "x": 1, "y": 0, "width": 0.65}],
                "furniture": [
                    {"id": "f1", "x": 0.5, "y": 0.5, "width": 1.0, "height": 1.0},
                    {"id": "f2", "x": 1.8, "y": 0.5, "width": 1.0, "height": 1.0},
                ],
            }
        )
        cfg = RegressionConfig(
            min_total_area=15.0,
            max_area_loss=5.0,
            min_room_area=13.0,
            min_clearance=0.8,
        )
        res = diff_plans(a, b, regression_config=cfg)
        self.assertTrue(res.has_regressions)
        rules = [r.rule for r in res.regressions]
        self.assertIn("min_total_area", rules)
        self.assertIn("max_area_loss", rules)
        self.assertIn("min_room_area", rules)
        self.assertEqual(rules.count("min_clearance"), 2)  # door width 0.65 + furniture gap 0.3


if __name__ == "__main__":
    unittest.main()
