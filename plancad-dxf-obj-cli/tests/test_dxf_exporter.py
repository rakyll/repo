"""Unit tests for the ASCII DXF exporter."""

import unittest

from plancad.dxf_exporter import export_dxf, export_dxf_with_stats
from plancad.parser import parse_floorplan_dict
from plancad.validator import validate_floorplan


class TestDXFExporter(unittest.TestCase):
    def _sample_floorplan(self):
        fp = parse_floorplan_dict({
            "title": "DXF Test",
            "units": "m",
            "rooms": [
                {"id": "r1", "name": "Studio", "x": 0, "y": 0, "width": 5, "height": 4},
            ],
            "walls": [
                {"id": "w1", "start": [0, 0], "end": [5, 0], "thickness": 0.2},
                {"id": "w2", "start": [0, 4], "end": [5, 4], "thickness": 0.2},
            ],
            "doors": [
                {"id": "d1", "wall_id": "w1", "offset": 1.0, "width": 0.9, "swing": "left"},
            ],
            "windows": [
                {"id": "win1", "wall_id": "w2", "offset": 1.5, "width": 1.2},
            ],
        })
        return validate_floorplan(fp)

    def test_dxf_sections_and_layers(self) -> None:
        fp = self._sample_floorplan()
        dxf_text = export_dxf(fp)

        for token in ("SECTION", "HEADER", "$ACADVER", "AC1015", "$INSUNITS", "TABLES", "LAYER", "ENTITIES", "EOF"):
            self.assertIn(token, dxf_text)

        for layer in ("ROOMS", "WALLS", "DOORS", "WINDOWS", "LABELS"):
            self.assertIn(layer, dxf_text)

        self.assertTrue(dxf_text.strip().endswith("EOF"))

    def test_dxf_entities_and_counts(self) -> None:
        fp = self._sample_floorplan()
        dxf_text, counts = export_dxf_with_stats(fp)

        # 1 room LWPOLYLINE + 2 solid segments on w1 + 2 solid segments on w2 = 5 LWPOLYLINEs
        self.assertEqual(counts["LWPOLYLINE"], 5)
        # 1 door (2 jambs + 1 leaf = 3 LINEs) + 1 window (5 LINEs) = 8 LINEs
        self.assertEqual(counts["LINE"], 8)
        # 1 door swing ARC
        self.assertEqual(counts["ARC"], 1)
        # 1 room label TEXT
        self.assertEqual(counts["TEXT"], 1)
        self.assertEqual(counts["total"], 15)

        self.assertIn("Studio", dxf_text)
        self.assertIn("LWPOLYLINE", dxf_text)
        self.assertIn("ARC", dxf_text)


if __name__ == "__main__":
    unittest.main()
