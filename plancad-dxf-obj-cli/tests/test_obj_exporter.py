"""Unit tests for the 3D Wavefront OBJ exporter."""

import unittest

from plancad.errors import ExportError
from plancad.obj_exporter import export_obj, export_obj_with_stats
from plancad.parser import parse_floorplan_dict
from plancad.validator import validate_floorplan


class TestOBJExporter(unittest.TestCase):
    def _sample_floorplan(self):
        fp = parse_floorplan_dict({
            "title": "OBJ Test",
            "units": "m",
            "rooms": [
                {"id": "living", "name": "Living", "x": 0, "y": 0, "width": 6, "height": 4},
            ],
            "walls": [
                {"id": "south", "start": [0, 0], "end": [6, 0], "thickness": 0.2},
                {"id": "north", "start": [0, 4], "end": [6, 4], "thickness": 0.2},
            ],
            "doors": [
                # Sill = 0.0, height = 2.1 -> 2 solid segments + 1 lintel box = 3 boxes
                {"id": "d1", "wall_id": "south", "offset": 1.0, "width": 0.9, "height": 2.1, "sill_height": 0.0},
            ],
            "windows": [
                # Sill = 0.9, height = 1.2 -> 2 solid segments + 1 sill box + 1 lintel box = 4 boxes
                {"id": "win1", "wall_id": "north", "offset": 2.0, "width": 1.5, "height": 1.2, "sill_height": 0.9},
            ],
        })
        return validate_floorplan(fp)

    def test_obj_groups_objects_and_openings(self) -> None:
        fp = self._sample_floorplan()
        obj_text, stats = export_obj_with_stats(fp, wall_height=3.0)

        self.assertIn("g rooms", obj_text)
        self.assertIn("o room_living", obj_text)
        self.assertIn("g walls", obj_text)
        self.assertIn("o wall_south", obj_text)
        self.assertIn("o wall_north", obj_text)

        # 1 room (4 verts, 1 face) + 7 boxes (3 on south, 4 on north; each 8 verts, 6 faces)
        self.assertEqual(stats["vertices"], 4 + 7 * 8)
        self.assertEqual(stats["faces"], 1 + 7 * 6)
        self.assertEqual(stats["objects"], 3)

        # Verify custom wall height 3.0 appears in vertex Z coordinates
        self.assertIn(" 3.000000\n", obj_text)
        # Verify window sill (0.9) and lintel bottom (2.1) appear in vertex Z coordinates
        self.assertIn(" 0.900000\n", obj_text)
        self.assertIn(" 2.100000\n", obj_text)

    def test_obj_invalid_wall_height(self) -> None:
        fp = self._sample_floorplan()
        with self.assertRaises(ExportError):
            export_obj(fp, wall_height=0.0)
        with self.assertRaises(ExportError):
            export_obj(fp, wall_height=-2.5)


if __name__ == "__main__":
    unittest.main()
