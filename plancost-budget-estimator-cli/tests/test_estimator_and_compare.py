import unittest

from plancost.catalog import parse_catalog_data
from plancost.estimator import compare_estimates, estimate_costs
from plancost.parser import parse_takeoff_data


class TestEstimatorAndCompare(unittest.TestCase):
    def setUp(self):
        self.catalog = parse_catalog_data(
            {
                "currency": "USD",
                "tax_rate": 0.10,
                "contingency_rate": 0.05,
                "default_waste_factor": 0.10,
                "items": {
                    "FLOOR-OAK": {
                        "name": "Oak Flooring",
                        "unit": "sqft",
                        "material_cost": 10.0,
                        "labor_cost": 5.0,
                        "taxable": True,
                    },
                    "TILE-CER": {
                        "name": "Ceramic Tile",
                        "unit": "sqft",
                        "material_cost": 8.0,
                        "labor_cost": 6.0,
                        "waste_factor": 0.15,
                        "taxable": True,
                    },
                    "PERMIT-FEE": {
                        "name": "Building Permit",
                        "unit": "ea",
                        "material_cost": 0.0,
                        "labor_cost": 500.0,
                        "waste_factor": 0.0,
                        "taxable": False,
                    },
                },
            }
        )

    def test_estimate_math_waste_tax_contingency_and_rooms(self):
        doc = parse_takeoff_data(
            {
                "rooms": [
                    {"name": "Living Room", "area_sqft": 100, "sku": "FLOOR-OAK"},
                    {"name": "Bath", "area_sqft": 50, "sku": "TILE-CER"},
                ],
                "items": [
                    {"sku": "PERMIT-FEE", "quantity": 1, "room": "General"},
                ],
            }
        )
        res = estimate_costs(doc, self.catalog, budget=3000.0)

        # Living Room: 100 * 1.10 = 110 eff sqft * $10 = $1100 mat, 100 * $5 = $500 labor -> $1600
        # Bath: 50 * 1.15 = 57.5 eff sqft * $8 = $460 mat, 50 * $6 = $300 labor -> $760
        # General: 1 * $0 mat, 1 * $500 labor -> $500 (non-taxable)
        self.assertEqual(res.material_total, 1560.0)
        self.assertEqual(res.labor_total, 1300.0)
        self.assertEqual(res.subtotal, 2860.0)
        # Taxable base = 1600 + 760 = 2360; tax = 10% -> 236.0
        self.assertEqual(res.tax_amount, 236.0)
        # Contingency = 5% of subtotal (2860) -> 143.0
        self.assertEqual(res.contingency_amount, 143.0)
        # Grand total = 2860 + 236 + 143 = 3239.0
        self.assertEqual(res.grand_total, 3239.0)
        self.assertTrue(res.budget_overrun)
        self.assertEqual(res.budget_variance, 239.0)

        rooms_by_name = {r.room: r for r in res.rooms}
        self.assertEqual(rooms_by_name["Living Room"].cost_per_area, 16.0)
        self.assertEqual(rooms_by_name["Bath"].cost_per_area, 15.2)
        self.assertIsNone(rooms_by_name["General"].cost_per_area)

    def test_missing_sku_detection(self):
        doc = parse_takeoff_data(
            {
                "items": [
                    {"sku": "FLOOR-OAK", "quantity": 10, "room": "Hall"},
                    {"sku": "UNKNOWN-SKU", "quantity": 4, "room": "Hall"},
                ]
            }
        )
        res = estimate_costs(doc, self.catalog)
        self.assertEqual(len(res.line_items), 1)
        self.assertEqual(len(res.missing_skus), 1)
        self.assertEqual(res.missing_skus[0]["sku"], "UNKNOWN-SKU")

    def test_compare_estimates_deltas(self):
        doc_a = parse_takeoff_data(
            {
                "rooms": [{"name": "Kitchen", "area_sqft": 100, "sku": "TILE-CER"}],
            }
        )
        doc_b = parse_takeoff_data(
            {
                "rooms": [
                    {"name": "Kitchen", "area_sqft": 120, "sku": "TILE-CER"},
                    {"name": "Living Room", "area_sqft": 100, "sku": "FLOOR-OAK"},
                ],
            }
        )
        quote_a = estimate_costs(doc_a, self.catalog)
        quote_b = estimate_costs(doc_b, self.catalog)
        comp = compare_estimates(quote_a, quote_b, label_a="Base", label_b="Expanded")

        self.assertEqual(comp.quote_a_label, "Base")
        self.assertEqual(comp.quote_b_label, "Expanded")
        gt = comp.summary_deltas["grand_total"]
        self.assertEqual(gt["quote_a"], quote_a.grand_total)
        self.assertEqual(gt["quote_b"], quote_b.grand_total)
        self.assertEqual(gt["delta"], round(quote_b.grand_total - quote_a.grand_total, 2))

        room_map = {r["room"]: r for r in comp.room_deltas}
        self.assertIn("Kitchen", room_map)
        self.assertIn("Living Room", room_map)
        self.assertEqual(room_map["Living Room"]["quote_a_subtotal"], 0.0)
        self.assertEqual(room_map["Living Room"]["quote_b_subtotal"], 1600.0)
        self.assertEqual(room_map["Living Room"]["delta"], 1600.0)


if __name__ == "__main__":
    unittest.main()
