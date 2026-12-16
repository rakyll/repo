import json
import unittest
from pathlib import Path

from planfurnish.catalog import Catalog
from planfurnish.clearance import check_clearance
from planfurnish.models import Layout
from planfurnish.placer import auto_place

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"


class TestCatalogAndPlacer(unittest.TestCase):
    def test_load_room_keyed_catalog(self) -> None:
        cat = Catalog.from_file(EXAMPLES_DIR / "sample_catalog.json")
        living_items = cat.for_room_type("living")
        self.assertEqual({i.id for i in living_items}, {"sofa_3seat", "tv_console"})
        self.assertIsNotNone(cat.get("queen_bed"))

    def test_load_list_catalog_format(self) -> None:
        cat = Catalog.from_dict(
            {
                "items": [
                    {
                        "id": "desk",
                        "name": "Desk",
                        "room_types": ["office", "bedroom"],
                        "width": 1.4,
                        "height": 0.7,
                    }
                ]
            }
        )
        self.assertEqual(len(cat.for_room_type("office")), 1)
        self.assertEqual(len(cat.for_room_type("bedroom")), 1)

    def test_auto_place_sample_layout_is_clearance_clean(self) -> None:
        with open(EXAMPLES_DIR / "sample_layout.json", "r", encoding="utf-8") as f:
            layout = Layout.from_dict(json.load(f))
        cat = Catalog.from_file(EXAMPLES_DIR / "sample_catalog.json")

        updated, unplaced = auto_place(layout, cat)
        self.assertEqual(unplaced, [])
        self.assertEqual(len(updated.furniture), 6)

        violations = check_clearance(updated, catalog=cat)
        self.assertEqual(violations, [])

    def test_auto_place_item_filter_and_unplaced(self) -> None:
        layout = Layout.from_dict(
            {
                "units": "m",
                "min_walkway": 0.9,
                "rooms": [
                    {"id": "tiny", "name": "Tiny", "type": "bedroom", "x": 0, "y": 0, "width": 1.0, "height": 1.0}
                ],
                "openings": [],
                "furniture": [],
            }
        )
        cat = Catalog.from_file(EXAMPLES_DIR / "sample_catalog.json")
        updated, unplaced = auto_place(layout, cat, item_ids=["queen_bed"])
        self.assertEqual(len(updated.furniture), 0)
        self.assertEqual(len(unplaced), 1)
        self.assertIn("queen_bed", unplaced[0])


if __name__ == "__main__":
    unittest.main()
