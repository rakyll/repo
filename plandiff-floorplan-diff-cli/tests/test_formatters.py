import json
import unittest
import xml.etree.ElementTree as ET

from plandiff.diff import RegressionConfig, diff_plans
from plandiff.formatters import format_json, format_markdown, format_svg
from plandiff.schema import parse_floorplan


class TestFormatters(unittest.TestCase):
    def setUp(self) -> None:
        self.plan_a = parse_floorplan(
            {
                "title": "Plan A",
                "units": "m",
                "rooms": [
                    {"id": "r1", "name": "Living", "x": 0, "y": 0, "width": 4, "height": 4},
                    {"id": "r2", "name": "Closet", "x": 4, "y": 0, "width": 1, "height": 2},
                ],
                "walls": [{"id": "w1", "x1": 0, "y1": 0, "x2": 5, "y2": 0}],
                "doors": [{"id": "d1", "x": 1, "y": 0, "width": 0.9}],
                "furniture": [{"id": "f1", "name": "Table", "x": 1, "y": 1, "width": 1, "height": 1}],
            }
        )
        self.plan_b = parse_floorplan(
            {
                "title": "Plan B",
                "units": "m",
                "rooms": [
                    {"id": "r1", "name": "Living", "x": 0, "y": 0, "width": 5, "height": 4},
                    {"id": "r3", "name": "Office", "x": 5, "y": 0, "width": 3, "height": 4},
                ],
                "walls": [{"id": "w1", "x1": 0, "y1": 0, "x2": 8, "y2": 0}],
                "doors": [{"id": "d1", "x": 1, "y": 0, "width": 0.9}],
                "furniture": [{"id": "f1", "name": "Table", "x": 2, "y": 1.5, "width": 1, "height": 1}],
            }
        )

    def test_deterministic_json(self) -> None:
        res1 = diff_plans(self.plan_a, self.plan_b)
        res2 = diff_plans(self.plan_a, self.plan_b)
        j1 = format_json(res1)
        j2 = format_json(res2)
        self.assertEqual(j1, j2)
        parsed = json.loads(j1)
        self.assertEqual(parsed["units"], "m")
        self.assertEqual(parsed["summary"]["counts"]["rooms"]["added"], 1)
        self.assertEqual(parsed["summary"]["counts"]["rooms"]["removed"], 1)
        self.assertEqual(parsed["summary"]["counts"]["rooms"]["resized"], 1)

    def test_markdown_summary(self) -> None:
        res = diff_plans(
            self.plan_a,
            self.plan_b,
            regression_config=RegressionConfig(max_total_area=20.0),
        )
        md = format_markdown(res)
        self.assertIn("# PlanDiff Summary: Plan A -> Plan B", md)
        self.assertIn("## Summary by Category", md)
        self.assertIn("Regression Checks: FAILED", md)
        self.assertIn("max_total_area", md)

    def test_svg_overlay_valid_xml_and_colors(self) -> None:
        res = diff_plans(self.plan_a, self.plan_b)
        svg = format_svg(res)
        root = ET.fromstring(svg)
        self.assertTrue(root.tag.endswith("svg"))
        # Green (added), Red (removed), Amber (moved), Blue (resized), Muted (unchanged)
        for color in ("#16a34a", "#dc2626", "#d97706", "#2563eb", "#94a3b8"):
            self.assertIn(color, svg)
        self.assertIn('id="legend"', svg)
        self.assertIn("plandiff-arrow", svg)


if __name__ == "__main__":
    unittest.main()
