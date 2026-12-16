import unittest

from planfurnish.catalog import Catalog
from planfurnish.clearance import check_clearance
from planfurnish.models import Layout


class TestClearance(unittest.TestCase):
    def _base_layout(self, furniture: list[dict], openings: list[dict] | None = None) -> Layout:
        return Layout.from_dict(
            {
                "units": "m",
                "min_walkway": 0.9,
                "bounds": {"x": 0.0, "y": 0.0, "width": 6.0, "height": 5.0},
                "rooms": [
                    {
                        "id": "r1",
                        "name": "Living",
                        "type": "living",
                        "x": 0.0,
                        "y": 0.0,
                        "width": 6.0,
                        "height": 5.0,
                    }
                ],
                "openings": openings or [],
                "furniture": furniture,
            }
        )

    def test_wall_and_bounds_collision(self) -> None:
        layout = self._base_layout(
            [{"id": "f1", "catalog_id": "sofa", "room_id": "r1", "x": 5.0, "y": 0.0, "width": 2.0, "height": 1.0}]
        )
        codes = {v.code for v in check_clearance(layout)}
        self.assertIn("WALL_COLLISION", codes)
        self.assertIn("OUT_OF_BOUNDS", codes)

    def test_furniture_to_furniture_collision(self) -> None:
        layout = self._base_layout(
            [
                {"id": "f1", "catalog_id": "a", "room_id": "r1", "x": 0.0, "y": 0.0, "width": 2.0, "height": 1.0},
                {"id": "f2", "catalog_id": "b", "room_id": "r1", "x": 1.5, "y": 0.0, "width": 1.0, "height": 1.0},
            ]
        )
        codes = {v.code for v in check_clearance(layout)}
        self.assertIn("FURNITURE_COLLISION", codes)

    def test_door_swing_collision(self) -> None:
        layout = self._base_layout(
            [{"id": "f1", "catalog_id": "sofa", "room_id": "r1", "x": 0.2, "y": 0.2, "width": 1.5, "height": 0.8}],
            openings=[
                {
                    "id": "d1",
                    "type": "door",
                    "room_id": "r1",
                    "x": 0.5,
                    "y": 0.0,
                    "width": 0.9,
                    "orientation": "horizontal",
                    "swing": "south",
                }
            ],
        )
        codes = {v.code for v in check_clearance(layout)}
        self.assertIn("DOOR_SWING_COLLISION", codes)

    def test_blocked_walkway_and_min_clearance_override(self) -> None:
        # Two items 0.5m apart: fails at default 0.9m, passes at override 0.4m
        layout = self._base_layout(
            [
                {"id": "f1", "catalog_id": "a", "room_id": "r1", "x": 0.0, "y": 0.0, "width": 1.5, "height": 1.0},
                {"id": "f2", "catalog_id": "b", "room_id": "r1", "x": 2.0, "y": 0.0, "width": 1.5, "height": 1.0},
            ]
        )
        codes_default = {v.code for v in check_clearance(layout)}
        self.assertIn("BLOCKED_WALKWAY", codes_default)

        violations_relaxed = check_clearance(layout, min_clearance=0.4)
        self.assertEqual(violations_relaxed, [])

    def test_room_type_mismatch(self) -> None:
        cat = Catalog.from_dict(
            {
                "bedroom": [
                    {"id": "queen_bed", "name": "Queen Bed", "width": 1.6, "height": 2.1}
                ]
            }
        )
        layout = self._base_layout(
            [{"id": "b1", "catalog_id": "queen_bed", "room_id": "r1", "x": 0.0, "y": 0.0, "width": 1.6, "height": 2.1}]
        )
        codes = {v.code for v in check_clearance(layout, catalog=cat)}
        self.assertIn("ROOM_TYPE_MISMATCH", codes)


if __name__ == "__main__":
    unittest.main()
