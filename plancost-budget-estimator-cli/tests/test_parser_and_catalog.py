import json
import tempfile
import unittest
from pathlib import Path

from plancost.catalog import CatalogError, load_catalog, parse_catalog_data
from plancost.parser import ParseError, load_takeoffs, parse_takeoff_data


class TestParserAndCatalog(unittest.TestCase):
    def test_parse_planbom_format(self):
        data = {
            "project": "Maple Cottage",
            "bom": [
                {"sku": "DRYWALL-4X8", "name": "Drywall Sheet", "qty": 20, "uom": "sheet", "room": "Living Room"},
                {"sku": "PAINT-GAL", "quantity": 3, "unit": "gal", "zone": "Kitchen"},
            ],
        }
        doc = parse_takeoff_data(data)
        self.assertEqual(doc.metadata["project"], "Maple Cottage")
        self.assertEqual(len(doc.items), 2)
        self.assertEqual(doc.items[0].sku, "DRYWALL-4X8")
        self.assertEqual(doc.items[0].quantity, 20.0)
        self.assertEqual(doc.items[0].unit, "sheet")
        self.assertEqual(doc.items[0].room, "Living Room")
        self.assertEqual(doc.items[0].source, "planbom")
        self.assertEqual(doc.items[1].room, "Kitchen")

    def test_parse_floorplan_rooms_with_sku_and_default(self):
        data = {
            "rooms": [
                {"id": "r1", "name": "Kitchen", "area_sqft": 180, "finish_sku": "TILE-CERAMIC"},
                {"id": "r2", "name": "Bedroom", "area_sqft": 150},
            ]
        }
        doc = parse_takeoff_data(data, default_room_sku="FLOOR-OAK")
        self.assertIn("Kitchen", doc.rooms)
        self.assertIn("Bedroom", doc.rooms)
        self.assertEqual(doc.rooms["Kitchen"].area, 180.0)
        self.assertEqual(doc.rooms["Kitchen"].unit, "sqft")
        self.assertEqual(len(doc.items), 2)
        self.assertEqual(doc.items[0].sku, "TILE-CERAMIC")
        self.assertEqual(doc.items[0].quantity, 180.0)
        self.assertEqual(doc.items[1].sku, "FLOOR-OAK")
        self.assertEqual(doc.items[1].quantity, 150.0)

    def test_parse_direct_list_and_merge_files(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p1 = Path(tmpdir) / "floorplan.json"
            p2 = Path(tmpdir) / "planbom.json"
            p1.write_text(
                json.dumps({"rooms": [{"name": "Bath", "area_sqm": 12.5}]}),
                encoding="utf-8",
            )
            p2.write_text(
                json.dumps([{"sku": "VANITY-36", "quantity": 1, "unit": "ea", "room": "Bath"}]),
                encoding="utf-8",
            )
            doc = load_takeoffs([p1, p2])
            self.assertEqual(doc.rooms["Bath"].area, 12.5)
            self.assertEqual(doc.rooms["Bath"].unit, "sqm")
            self.assertEqual(len(doc.items), 1)
            self.assertEqual(doc.items[0].sku, "VANITY-36")

    def test_parse_errors(self):
        with self.assertRaises(ParseError):
            parse_takeoff_data({"items": [{"quantity": 5}]})
        with self.assertRaises(ParseError):
            parse_takeoff_data({"items": [{"sku": "A", "quantity": -1}]})
        with self.assertRaises(ParseError):
            load_takeoffs(["/nonexistent/file.json"])

    def test_catalog_formats_and_validation(self):
        cat_dict = parse_catalog_data(
            {
                "currency": "USD",
                "tax_rate": 0.08,
                "contingency_rate": 0.10,
                "default_waste_factor": 0.05,
                "items": {
                    "SKU-1": {
                        "name": "Oak Flooring",
                        "unit": "sqft",
                        "material_cost": 6.50,
                        "labor_cost": 3.50,
                        "waste_factor": 0.10,
                    }
                },
            }
        )
        self.assertEqual(cat_dict.currency, "USD")
        self.assertEqual(cat_dict.tax_rate, 0.08)
        self.assertEqual(cat_dict.entries["SKU-1"].waste_factor, 0.10)

        cat_list = parse_catalog_data(
            {
                "skus": [
                    {
                        "sku": "SKU-2",
                        "description": "Paint",
                        "uom": "gal",
                        "material": 40.0,
                        "labor": 25.0,
                        "taxable": False,
                    }
                ]
            }
        )
        self.assertIn("SKU-2", cat_list.entries)
        self.assertFalse(cat_list.entries["SKU-2"].taxable)

        with self.assertRaises(CatalogError):
            parse_catalog_data({"items": {"BAD": {"material_cost": -5}}})
        with self.assertRaises(CatalogError):
            load_catalog("/nonexistent/catalog.json")


if __name__ == "__main__":
    unittest.main()
