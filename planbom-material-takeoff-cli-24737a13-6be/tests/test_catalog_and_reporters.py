"""Unit tests for planbom.catalog, planbom.reporters, and planbom.cli."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
import tempfile
import unittest

from planbom.catalog import build_bom_report, parse_catalog_dict
from planbom.cli import main
from planbom.parser import parse_floorplan_dict
from planbom.reporters import render_report
from planbom.takeoff import compute_takeoff


SAMPLE_PLAN = {
    "title": "Sample Office",
    "units": "m",
    "ceiling_height": 3.0,
    "waste_pct": 10.0,
    "rooms": [
        {"id": "r1", "name": "Office", "width": 5, "height": 4, "floor_material": "oak"},
    ],
    "doors": [{"width": 1.0, "height": 2.0, "count": 1, "type": "wood"}],
    "windows": [{"width": 2.0, "height": 1.5, "count": 1, "type": "double"}],
    "furniture": [{"name": "desk", "count": 2}],
}

SAMPLE_CATALOG = {
    "currency": "USD",
    "items": [
        {"sku": "FLR-OAK", "category": "flooring", "material": "oak", "description": "Oak Plank", "unit": "m2", "unit_price": 50.0},
        {"sku": "PNT-INT", "category": "paint", "description": "Matte Wall Paint", "unit": "m2", "unit_price": 5.0},
        {"sku": "BSB-MDF", "category": "baseboard", "description": "MDF Baseboard", "unit": "m", "unit_price": 8.0},
        {"sku": "DOR-DEF", "category": "door", "description": "Standard Door", "unit": "ea", "unit_price": 200.0},
        {"sku": "WIN-DBL", "category": "window", "material": "double", "description": "Double Window", "unit": "ea", "unit_price": 400.0},
        {"sku": "FIX-DESK", "category": "fixture", "material": "desk", "description": "Office Desk", "unit": "ea", "unit_price": 300.0},
    ],
}


class TestCatalogAndReporters(unittest.TestCase):
    def test_bom_pricing_and_reports(self) -> None:
        plan = parse_floorplan_dict(SAMPLE_PLAN)
        takeoff = compute_takeoff(plan)
        catalog = parse_catalog_dict(SAMPLE_CATALOG)
        report = build_bom_report(takeoff, catalog)

        # Flooring: 22 m2 * 50 = 1100
        # Paint: (18*3 - 2 - 3) = 49 m2 * 5 = 245
        # Baseboard: (18 - 1) = 17 m * 8 = 136
        # Door: 1 * 200 = 200 (fallback to default door)
        # Window: 1 * 400 = 400
        # Desk: 2 * 300 = 600
        # Total = 2681.00
        self.assertAlmostEqual(report.grand_total, 2681.0)

        json_out = json.loads(render_report(report, "json"))
        self.assertEqual(json_out["title"], "Sample Office")
        self.assertAlmostEqual(json_out["grand_total"], 2681.0)

        csv_text = render_report(report, "csv")
        rows = list(csv.reader(io.StringIO(csv_text)))
        self.assertEqual(rows[0][0], "sku")
        self.assertEqual(rows[-1][0], "TOTAL")
        self.assertEqual(rows[-1][6], "2681.00")

        md_text = render_report(report, "md")
        self.assertIn("# Bill of Materials: Sample Office", md_text)
        self.assertIn("2681.00", md_text)
        self.assertIn("FLR-OAK", md_text)

    def test_cli_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            plan_path = tmp / "plan.json"
            cat_path = tmp / "catalog.json"
            out_path = tmp / "bom.md"

            plan_path.write_text(json.dumps(SAMPLE_PLAN), encoding="utf-8")
            cat_path.write_text(json.dumps(SAMPLE_CATALOG), encoding="utf-8")

            rc = main(
                [
                    str(plan_path),
                    "--catalog",
                    str(cat_path),
                    "--format",
                    "md",
                    "--output",
                    str(out_path),
                ]
            )
            self.assertEqual(rc, 0)
            content = out_path.read_text(encoding="utf-8")
            self.assertIn("Sample Office", content)
            self.assertIn("2681.00", content)

    def test_cli_missing_file_returns_2(self) -> None:
        rc = main(["/nonexistent/floorplan.json"])
        self.assertEqual(rc, 2)


if __name__ == "__main__":
    unittest.main()
