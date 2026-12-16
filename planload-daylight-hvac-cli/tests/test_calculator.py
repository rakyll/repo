"""Unit tests for planload.calculator."""

import unittest

from planload.calculator import (
    analyze_floorplan,
    azimuth_to_cardinal,
    polygon_area,
    solar_orientation_factor,
)
from planload.models import Point
from planload.parser import parse_floorplan


class TestCalculator(unittest.TestCase):
    def test_polygon_area_shoelace(self) -> None:
        pts = (Point(0, 0), Point(5, 0), Point(5, 4), Point(0, 4))
        self.assertAlmostEqual(polygon_area(pts), 20.0, places=6)

    def test_azimuth_and_solar_factor_ordering(self) -> None:
        self.assertEqual(azimuth_to_cardinal(0.0), "N")
        self.assertEqual(azimuth_to_cardinal(90.0), "E")
        self.assertEqual(azimuth_to_cardinal(180.0), "S")
        self.assertEqual(azimuth_to_cardinal(270.0), "W")

        self.assertGreater(solar_orientation_factor(180.0), solar_orientation_factor(90.0))
        self.assertGreater(solar_orientation_factor(90.0), solar_orientation_factor(0.0))

    def test_wfr_under_lit_flagging_and_loads(self) -> None:
        spec = parse_floorplan(
            {
                "name": "Two-Room Apt",
                "units": "m",
                "north_angle": 0.0,
                "rooms": [
                    {"id": "living", "name": "Living Room", "x": 0, "y": 0, "width": 5, "height": 4},
                    {"id": "bath", "name": "Interior Bath", "x": 5, "y": 0, "width": 3, "height": 4},
                ],
                "walls": [
                    {"id": "w_south", "start": [0, 4], "end": [5, 4], "is_exterior": True, "room_id": "living"},
                    {"id": "w_east", "start": [8, 0], "end": [8, 4], "is_exterior": True, "room_id": "bath"},
                ],
                "windows": [
                    # 2.5m x 1.2m = 3.0 m2 -> WFR = 3.0 / 20.0 = 0.15 (PASS)
                    {"id": "win1", "x": 2.5, "y": 4.0, "width": 2.5, "height_m": 1.2, "wall_id": "w_south"},
                    # 0.5m x 1.0m = 0.5 m2 -> WFR = 0.5 / 12.0 = 0.0417 (UNDER-LIT)
                    {"id": "win2", "x": 8.0, "y": 2.0, "width": 0.5, "height_m": 1.0, "wall_id": "w_east"},
                ],
            }
        )
        report = analyze_floorplan(spec, min_wfr=0.10)
        self.assertEqual(len(report.rooms), 2)
        living, bath = report.rooms

        self.assertAlmostEqual(living.floor_area_m2, 20.0, places=4)
        self.assertAlmostEqual(living.window_area_m2, 3.0, places=4)
        self.assertAlmostEqual(living.wfr, 0.15, places=4)
        self.assertFalse(living.is_under_lit)
        self.assertEqual(living.daylight_status, "PASS")
        self.assertGreater(living.solar_exposure_btuh["S"], 0.0)

        self.assertAlmostEqual(bath.floor_area_m2, 12.0, places=4)
        self.assertAlmostEqual(bath.wfr, 0.5 / 12.0, places=4)
        self.assertTrue(bath.is_under_lit)
        self.assertEqual(bath.daylight_status, "UNDER-LIT")
        self.assertGreater(bath.solar_exposure_btuh["E"], 0.0)

        self.assertEqual(report.under_lit_room_ids, ("bath",))
        self.assertGreater(living.heating_load_btuh, 0.0)
        self.assertGreater(living.cooling_load_btuh, 0.0)

    def test_north_angle_rotates_inferred_window_orientation(self) -> None:
        spec = parse_floorplan(
            {
                "units": "m",
                "rooms": [{"id": "r1", "x": 0, "y": 0, "width": 4, "height": 4}],
                # Window at bottom edge (y=4): with north_angle=0 -> South (180 deg)
                # With north_angle=90 (North is right) -> bottom edge is East (90 deg)
                "windows": [{"id": "w1", "x": 2, "y": 4, "width": 2, "room_id": "r1"}],
            }
        )
        rep_0 = analyze_floorplan(spec, north_angle_override=0.0)
        rep_90 = analyze_floorplan(spec, north_angle_override=90.0)
        self.assertEqual(rep_0.rooms[0].windows[0].cardinal_orientation, "S")
        self.assertEqual(rep_90.rooms[0].windows[0].cardinal_orientation, "E")
        self.assertGreater(rep_0.rooms[0].solar_gain_btuh, rep_90.rooms[0].solar_gain_btuh)

    def test_unit_conversion_cm_and_scale(self) -> None:
        spec = parse_floorplan(
            {
                "units": "cm",
                "scale": 1.0,
                "rooms": [{"id": "r1", "x": 0, "y": 0, "width": 400, "height": 500}],
                "windows": [{"id": "w1", "x": 200, "y": 500, "width": 200, "height_m": 1.0, "room_id": "r1"}],
            }
        )
        report = analyze_floorplan(spec)
        self.assertAlmostEqual(report.total_floor_area_m2, 20.0, places=4)
        self.assertAlmostEqual(report.total_window_area_m2, 2.0, places=4)
        self.assertAlmostEqual(report.overall_wfr, 0.10, places=4)


if __name__ == "__main__":
    unittest.main()
