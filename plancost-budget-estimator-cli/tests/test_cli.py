import csv
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from plancost import (
    EXIT_BUDGET_OVERRUN,
    EXIT_ERROR,
    EXIT_MISSING_SKU,
    EXIT_MISSING_SKU_AND_OVERRUN,
    EXIT_OK,
)
from plancost.cli import main


class TestCLI(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmpdir.name)
        self.catalog_path = self.root / "catalog.json"
        self.catalog_path.write_text(
            json.dumps(
                {
                    "currency": "USD",
                    "tax_rate": 0.08,
                    "contingency_rate": 0.10,
                    "default_waste_factor": 0.05,
                    "items": {
                        "FLOOR-OAK": {
                            "name": "Oak Flooring",
                            "unit": "sqft",
                            "material_cost": 5.0,
                            "labor_cost": 3.0,
                        },
                        "PAINT-GAL": {
                            "name": "Interior Paint",
                            "unit": "gal",
                            "material_cost": 35.0,
                            "labor_cost": 25.0,
                            "waste_factor": 0.0,
                        },
                    },
                }
            ),
            encoding="utf-8",
        )
        self.takeoff_a = self.root / "takeoff_a.json"
        self.takeoff_a.write_text(
            json.dumps(
                {
                    "rooms": [{"name": "Living", "area_sqft": 100, "sku": "FLOOR-OAK"}],
                    "bom": [{"sku": "PAINT-GAL", "qty": 2, "unit": "gal", "room": "Living"}],
                }
            ),
            encoding="utf-8",
        )
        self.takeoff_b = self.root / "takeoff_b.json"
        self.takeoff_b.write_text(
            json.dumps(
                {
                    "rooms": [{"name": "Living", "area_sqft": 150, "sku": "FLOOR-OAK"}],
                    "bom": [{"sku": "PAINT-GAL", "qty": 3, "unit": "gal", "room": "Living"}],
                }
            ),
            encoding="utf-8",
        )

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_estimate_json_csv_markdown_and_exit_codes(self):
        out_json = self.root / "quote.json"
        code = main(
            [
                "estimate",
                str(self.takeoff_a),
                "--catalog",
                str(self.catalog_path),
                "--budget",
                "5000",
                "--format",
                "json",
                "--output",
                str(out_json),
            ]
        )
        self.assertEqual(code, EXIT_OK)
        data = json.loads(out_json.read_text(encoding="utf-8"))
        self.assertEqual(data["summary"]["line_item_count"], 2)
        self.assertFalse(data["summary"]["budget_overrun"])

        # CSV output
        out_csv = self.root / "quote.csv"
        code = main(
            [
                "estimate",
                str(self.takeoff_a),
                "-c",
                str(self.catalog_path),
                "-f",
                "csv",
                "--csv-view",
                "rooms",
                "-o",
                str(out_csv),
            ]
        )
        self.assertEqual(code, EXIT_OK)
        rows = list(csv.reader(io.StringIO(out_csv.read_text(encoding="utf-8"))))
        self.assertEqual(rows[0][0], "room")
        self.assertEqual(rows[1][0], "Living")

        # Markdown output
        out_md = self.root / "quote.md"
        code = main(
            [
                "estimate",
                str(self.takeoff_a),
                "-c",
                str(self.catalog_path),
                "-f",
                "markdown",
                "-o",
                str(out_md),
            ]
        )
        self.assertEqual(code, EXIT_OK)
        md_text = out_md.read_text(encoding="utf-8")
        self.assertIn("# PlanCost Budget Estimate", md_text)
        self.assertIn("## Per-Room Breakdown", md_text)
        self.assertIn("## Itemized Breakdown", md_text)

    def test_overrun_and_missing_sku_exit_codes(self):
        # Budget overrun -> exit code 2
        code = main(
            [
                "estimate",
                str(self.takeoff_a),
                "-c",
                str(self.catalog_path),
                "--budget",
                "100",
                "-o",
                str(self.root / "overrun.json"),
            ]
        )
        self.assertEqual(code, EXIT_BUDGET_OVERRUN)

        # Missing SKU -> exit code 3
        missing_takeoff = self.root / "missing.json"
        missing_takeoff.write_text(
            json.dumps({"items": [{"sku": "NO-SUCH-SKU", "quantity": 5, "room": "Garage"}]}),
            encoding="utf-8",
        )
        code = main(
            [
                "estimate",
                str(missing_takeoff),
                "-c",
                str(self.catalog_path),
                "-o",
                str(self.root / "missing_out.json"),
            ]
        )
        self.assertEqual(code, EXIT_MISSING_SKU)

        # Allow missing SKUs -> exit code 0
        code = main(
            [
                "estimate",
                str(missing_takeoff),
                "-c",
                str(self.catalog_path),
                "--allow-missing-skus",
                "-o",
                str(self.root / "missing_allowed.json"),
            ]
        )
        self.assertEqual(code, EXIT_OK)

        # Both missing SKU and budget overrun -> exit code 4
        both_takeoff = self.root / "both.json"
        both_takeoff.write_text(
            json.dumps(
                {
                    "items": [
                        {"sku": "FLOOR-OAK", "quantity": 100, "room": "Living"},
                        {"sku": "MISSING-1", "quantity": 2, "room": "Living"},
                    ]
                }
            ),
            encoding="utf-8",
        )
        code = main(
            [
                "estimate",
                str(both_takeoff),
                "-c",
                str(self.catalog_path),
                "--budget",
                "100",
                "-o",
                str(self.root / "both_out.json"),
            ]
        )
        self.assertEqual(code, EXIT_MISSING_SKU_AND_OVERRUN)

    def test_compare_and_diff_subcommands(self):
        # Compare two raw takeoffs with --catalog
        cmp_json = self.root / "cmp.json"
        code = main(
            [
                "compare",
                str(self.takeoff_a),
                str(self.takeoff_b),
                "-c",
                str(self.catalog_path),
                "-f",
                "json",
                "-o",
                str(cmp_json),
            ]
        )
        self.assertEqual(code, EXIT_OK)
        cmp_data = json.loads(cmp_json.read_text(encoding="utf-8"))
        self.assertGreater(cmp_data["summary_deltas"]["grand_total"]["delta"], 0)

        # Generate two quote JSONs and diff them in Markdown & CSV
        qa = self.root / "qa.json"
        qb = self.root / "qb.json"
        main(["estimate", str(self.takeoff_a), "-c", str(self.catalog_path), "-o", str(qa)])
        main(["estimate", str(self.takeoff_b), "-c", str(self.catalog_path), "-o", str(qb)])

        diff_md = self.root / "diff.md"
        code = main(["diff", str(qa), str(qb), "-f", "markdown", "-o", str(diff_md)])
        self.assertEqual(code, EXIT_OK)
        self.assertIn("PlanCost Quote Comparison", diff_md.read_text(encoding="utf-8"))

        diff_csv = self.root / "diff.csv"
        code = main(["diff", str(qa), str(qb), "-f", "csv", "-o", str(diff_csv)])
        self.assertEqual(code, EXIT_OK)
        self.assertIn("grand_total", diff_csv.read_text(encoding="utf-8"))

    def test_module_entrypoint_and_error_exit(self):
        proc = subprocess.run(
            [sys.executable, "-m", "plancost", "--version"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertIn("plancost", proc.stdout)

        code = main(["estimate", "-c", str(self.catalog_path)])
        self.assertEqual(code, EXIT_ERROR)


if __name__ == "__main__":
    unittest.main()
