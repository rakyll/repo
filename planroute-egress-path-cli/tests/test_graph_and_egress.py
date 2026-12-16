"""Tests for navigation graph construction and Dijkstra shortest egress paths."""

from __future__ import annotations

import unittest

from planroute import analyze_floorplan, build_navigation_graph, parse_floorplan


class TestGraphAndEgress(unittest.TestCase):
    def test_shortest_path_picks_nearest_exit(self) -> None:
        plan = parse_floorplan(
            {
                "title": "Two-Exit Office",
                "units": "m",
                "rooms": [
                    {"id": "r_west", "name": "West Room", "x": 0, "y": 0, "width": 4, "height": 4},
                    {"id": "corr_w", "name": "West Hall", "kind": "corridor", "x": 0, "y": 4, "width": 6, "height": 2},
                    {"id": "corr_e", "name": "East Hall", "kind": "corridor", "x": 6, "y": 4, "width": 6, "height": 2},
                    {"id": "r_east", "name": "East Room", "x": 8, "y": 0, "width": 4, "height": 4},
                ],
                "walls": [
                    {"id": "w_ext_west", "x1": 0, "y1": 4, "x2": 0, "y2": 6, "kind": "exterior"},
                    {"id": "w_ext_east", "x1": 12, "y1": 4, "x2": 12, "y2": 6, "kind": "exterior"},
                ],
                "doors": [
                    {"id": "d_w", "x": 1.5, "y": 4, "width": 0.9, "orientation": "horizontal"},
                    {"id": "d_e", "x": 9.5, "y": 4, "width": 0.9, "orientation": "horizontal"},
                    {"id": "exit_west", "x": 0, "y": 4.5, "width": 1.0, "orientation": "vertical", "wall_id": "w_ext_west"},
                    {"id": "exit_east", "x": 12, "y": 4.5, "width": 1.0, "orientation": "vertical", "wall_id": "w_ext_east"},
                ],
            }
        )
        graph = build_navigation_graph(plan)
        self.assertIn("room:r_west", graph.nodes)
        self.assertTrue(graph.nodes["door:exit_west"].is_exit)
        self.assertTrue(graph.nodes["door:exit_east"].is_exit)

        report = analyze_floorplan(plan)
        paths = {p.room_id: p for p in report.egress_paths}
        self.assertTrue(paths["r_west"].reachable)
        self.assertEqual(paths["r_west"].exit_id, "exit_west")
        self.assertTrue(paths["r_east"].reachable)
        self.assertEqual(paths["r_east"].exit_id, "exit_east")
        self.assertTrue(report.passed, msg=f"Unexpected findings: {report.findings}")

    def test_unreachable_room_and_explicit_exit_marker(self) -> None:
        plan = parse_floorplan(
            {
                "units": "m",
                "rooms": [
                    {"id": "lobby", "x": 0, "y": 0, "width": 4, "height": 4},
                    {"id": "vault", "x": 10, "y": 0, "width": 3, "height": 3},
                ],
                "exits": [
                    {"id": "main_exit", "x": 2, "y": 0, "room_id": "lobby", "label": "MAIN EXIT"}
                ],
            }
        )
        report = analyze_floorplan(plan)
        paths = {p.room_id: p for p in report.egress_paths}
        self.assertTrue(paths["lobby"].reachable)
        self.assertEqual(paths["lobby"].exit_id, "main_exit")
        self.assertAlmostEqual(paths["lobby"].distance_m or 0.0, 2.0, places=4)

        self.assertFalse(paths["vault"].reachable)
        codes = {f.code for f in report.findings}
        self.assertIn("UNREACHABLE_EXIT", codes)


if __name__ == "__main__":
    unittest.main()
