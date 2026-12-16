"""Unit tests for planload.cli and planload.svg_renderer."""

import io
import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from contextlib import redirect_stdout
from pathlib import Path

from planload.cli import main


SAMPLE_SPEC = {
    "name": "Office Suite",
    "units": "m",
    "north_angle": 15.0,
    "rooms": [
        {"id": "conf", "name": "Conference", "x": 0, "y": 0, "width": 6, "height": 5},
        {"id": "server", "name": "Server Closet", "x": 6, "y": 0, "width": 3, "height": 5},
    ],
    "windows": [
        {"id": "w1", "x": 3, "y": 5, "width": 3.0, "height_m": 1.5, "orientation": "S", "room_id": "conf"},
    ],
}


class TestCLIAndSVG(unittest.TestCase):
    def test_cli_table_json_and_svg_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            in_path = tmp / "plan.json"
            in_path.write_text(json.dumps(SAMPLE_SPEC), encoding="utf-8")

            # 1. Table output to stdout + side-outputs for JSON and SVG
            json_out = tmp / "report.json"
            svg_out = tmp / "overlay.svg"
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = main(
                    [
                        str(in_path),
                        "--format",
                        "table",
                        "--min-wfr",
                        "0.12",
                        "--json-out",
                        str(json_out),
                        "--svg-out",
                        str(svg_out),
                    ]
                )
            self.assertEqual(rc, 0)
            table_txt = buf.getvalue()
            self.assertIn("Conference", table_txt)
            self.assertIn("Server Closet", table_txt)
            self.assertIn("UNDER-LIT", table_txt)
            self.assertIn("TOTAL", table_txt)

            # Verify JSON output
            parsed_json = json.loads(json_out.read_text(encoding="utf-8"))
            self.assertEqual(parsed_json["plan_name"], "Office Suite")
            self.assertEqual(parsed_json["summary"]["under_lit_room_ids"], ["server"])
            self.assertEqual(len(parsed_json["rooms"]), 2)

            # Verify SVG output is valid XML with heat-overlay elements
            svg_txt = svg_out.read_text(encoding="utf-8")
            root = ET.fromstring(svg_txt)
            self.assertTrue(root.tag.endswith("svg"))
            self.assertIn("! UNDER-LIT", svg_txt)
            self.assertIn("Scale (Cooling Load):", svg_txt)
            self.assertIn("Conference", svg_txt)

    def test_cli_json_stdout_and_fail_under_lit(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            in_path = Path(tmpdir) / "plan.json"
            in_path.write_text(json.dumps(SAMPLE_SPEC), encoding="utf-8")

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = main([str(in_path), "--format", "json", "--fail-under-lit"])
            self.assertEqual(rc, 2)
            data = json.loads(buf.getvalue())
            self.assertEqual(data["summary"]["under_lit_count"], 1)

    def test_cli_svg_stdout_with_wfr_metric(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            in_path = Path(tmpdir) / "plan.json"
            in_path.write_text(json.dumps(SAMPLE_SPEC), encoding="utf-8")

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = main([str(in_path), "--format", "svg", "--heat-metric", "wfr"])
            self.assertEqual(rc, 0)
            svg_txt = buf.getvalue()
            root = ET.fromstring(svg_txt)
            self.assertTrue(root.tag.endswith("svg"))
            self.assertIn("Window-to-Floor Ratio", svg_txt)

    def test_cli_missing_file_returns_nonzero(self) -> None:
        rc = main(["/nonexistent/floorplan.json"])
        self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()
