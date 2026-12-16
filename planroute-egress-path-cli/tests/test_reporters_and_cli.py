"""Tests for JSON/text/SVG reporters and CLI entry points."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from planroute import analyze_floorplan, format_json_report, format_text_report, parse_floorplan, render_svg_overlay


SAMPLE_PLAN = {
    "title": "Clinic Wing",
    "units": "m",
    "rooms": [
        {"id": "wait", "name": "Waiting", "x": 0, "y": 0, "width": 4, "height": 4},
        {"id": "corr", "name": "Corridor", "kind": "corridor", "x": 4, "y": 0, "width": 4, "height": 2},
    ],
    "doors": [
        {"id": "d1", "x": 4, "y": 0.5, "width": 0.9, "orientation": "vertical"},
        {"id": "ex1", "x": 8, "y": 0.5, "width": 1.0, "orientation": "vertical", "is_exit": True},
    ],
}


class TestReportersAndCLI(unittest.TestCase):
    def test_reporters_output_valid_formats(self) -> None:
        plan = parse_floorplan(SAMPLE_PLAN)
        report = analyze_floorplan(plan)

        json_str = format_json_report(report)
        parsed = json.loads(json_str)
        self.assertEqual(parsed["title"], "Clinic Wing")
        self.assertTrue(parsed["summary"]["passed"])
        self.assertEqual(len(parsed["egress_paths"]), 2)

        text_str = format_text_report(report)
        self.assertIn("Clinic Wing", text_str)
        self.assertIn("Status: PASS", text_str)
        self.assertIn("Waiting", text_str)

        svg_str = render_svg_overlay(plan, report)
        root = ET.fromstring(svg_str)
        self.assertTrue(root.tag.endswith("svg"))
        self.assertIn("EXIT", svg_str)
        self.assertIn("polyline", svg_str)

    def test_cli_invocation_and_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            in_file = tmp_path / "clinic.json"
            in_file.write_text(json.dumps(SAMPLE_PLAN), encoding="utf-8")
            json_out = tmp_path / "out.json"
            svg_out = tmp_path / "out.svg"

            env = dict(os.environ)
            env["PYTHONDONTWRITEBYTECODE"] = "1"
            proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "planroute",
                    "analyze",
                    str(in_file),
                    "--format",
                    "text",
                    "--json-out",
                    str(json_out),
                    "--svg-out",
                    str(svg_out),
                    "--strict",
                ],
                capture_output=True,
                text=True,
                env=env,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            self.assertIn("Status: PASS", proc.stdout)
            self.assertTrue(json_out.exists())
            self.assertTrue(svg_out.exists())
            ET.fromstring(svg_out.read_text(encoding="utf-8"))

    def test_cli_strict_returns_2_on_findings(self) -> None:
        bad_plan = {
            "units": "m",
            "rooms": [{"id": "closet", "x": 0, "y": 0, "width": 1.0, "height": 1.0}],
        }
        with tempfile.TemporaryDirectory() as tmp:
            in_file = Path(tmp) / "bad.json"
            in_file.write_text(json.dumps(bad_plan), encoding="utf-8")
            env = dict(os.environ)
            env["PYTHONDONTWRITEBYTECODE"] = "1"
            proc = subprocess.run(
                [sys.executable, "-m", "planroute", str(in_file), "--format", "json", "--strict"],
                capture_output=True,
                text=True,
                env=env,
                check=False,
            )
            self.assertEqual(proc.returncode, 2)
            data = json.loads(proc.stdout)
            self.assertFalse(data["summary"]["passed"])


if __name__ == "__main__":
    unittest.main()
