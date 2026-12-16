"""Tests for SVG rendering and CLI execution."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from floorplan import parse_json, render_svg
from tests.test_geometry import SAMPLE_SPEC


class TestSvgAndCli(unittest.TestCase):
    def test_render_svg_is_valid_xml_with_layers(self) -> None:
        plan = parse_json(json.dumps(SAMPLE_SPEC))
        svg = render_svg(plan)
        root = ET.fromstring(svg)
        self.assertTrue(root.tag.endswith("svg"))
        ids = {elem.attrib.get("id") for elem in root.iter() if "id" in elem.attrib}
        for expected in ("rooms", "walls", "doors", "windows", "furniture", "dimensions", "room-living", "wall-w_top"):
            self.assertIn(expected, ids)

    def test_render_svg_no_dimensions(self) -> None:
        plan = parse_json(json.dumps(SAMPLE_SPEC))
        svg = render_svg(plan, show_dimensions=False)
        root = ET.fromstring(svg)
        ids = {elem.attrib.get("id") for elem in root.iter() if "id" in elem.attrib}
        self.assertNotIn("dimensions", ids)

    def _run_cli(self, args: list[str], stdin_data: str | None = None) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        return subprocess.run(
            [sys.executable, "-m", "floorplan", *args],
            input=stdin_data,
            text=True,
            capture_output=True,
            env=env,
            check=False,
        )

    def test_cli_stdin_to_svg_and_report(self) -> None:
        payload = json.dumps(SAMPLE_SPEC)
        res_svg = self._run_cli(["-", "--format", "svg"], stdin_data=payload)
        self.assertEqual(res_svg.returncode, 0, res_svg.stderr)
        ET.fromstring(res_svg.stdout)

        res_rep = self._run_cli(["-", "--format", "report"], stdin_data=payload)
        self.assertEqual(res_rep.returncode, 0, res_rep.stderr)
        report = json.loads(res_rep.stdout)
        self.assertAlmostEqual(report["total_area"], 32.0)
        self.assertAlmostEqual(report["total_wall_length"], 28.0)

    def test_cli_file_io_and_normalized_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            in_path = Path(tmpdir) / "spec.json"
            out_path = Path(tmpdir) / "norm.json"
            in_path.write_text(json.dumps(SAMPLE_SPEC), encoding="utf-8")

            res = self._run_cli([str(in_path), "-o", str(out_path), "--format", "json"])
            self.assertEqual(res.returncode, 0, res.stderr)
            norm = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertEqual(norm["title"], "Two Bedroom Flat")
            self.assertEqual(len(norm["rooms"]), 2)
            self.assertAlmostEqual(norm["rooms"][0]["area"], 20.0)

    def test_cli_nonzero_exit_on_validation_error(self) -> None:
        bad_spec = {
            "rooms": [
                {"id": "a", "x": 0, "y": 0, "width": 4, "height": 4},
                {"id": "b", "x": 2, "y": 2, "width": 4, "height": 4},
            ]
        }
        res = self._run_cli(["-", "--validate-only"], stdin_data=json.dumps(bad_spec))
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("overlapping_rooms", res.stderr)

    def test_cli_nonzero_exit_on_missing_file(self) -> None:
        res = self._run_cli(["/nonexistent/path/floorplan.json"])
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("error:", res.stderr)


if __name__ == "__main__":
    unittest.main()
