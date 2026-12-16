import unittest

from plandiff.schema import SchemaError, parse_floorplan


class TestSchemaParser(unittest.TestCase):
    def test_valid_units_and_entities(self) -> None:
        plan = parse_floorplan(
            {
                "title": "Sample House",
                "units": "cm",
                "scale": 2.0,
                "width": 1000,
                "height": 800,
                "rooms": [
                    {"id": "r1", "name": "Living", "x": 0, "y": 0, "width": 500, "height": 400},
                    {"id": "r2", "name": "Bath", "points": [[500, 0], [800, 0], [800, 300], [500, 300]]},
                ],
                "walls": [
                    {"id": "w1", "x1": 0, "y1": 0, "x2": 1000, "y2": 0, "thickness": 20},
                    {"id": "w2", "start": [0, 0], "end": [0, 800]},
                ],
                "doors": [{"id": "d1", "x": 200, "y": 0, "width": 90, "swing": "inward"}],
                "windows": [{"id": "win1", "x": 600, "y": 0, "width": 120}],
                "furniture": [{"id": "f1", "name": "Sofa", "x": 100, "y": 100, "width": 200, "height": 90}],
            }
        )
        self.assertEqual(plan.title, "Sample House")
        self.assertEqual(plan.units, "cm")
        self.assertAlmostEqual(plan.width or 0.0, 10.0)
        self.assertAlmostEqual(plan.rooms["r1"].area, 20.0)
        self.assertAlmostEqual(plan.rooms["r2"].area, 9.0)
        self.assertAlmostEqual(plan.walls["w1"].length, 10.0)
        self.assertAlmostEqual(plan.walls["w1"].area, 2.0)
        self.assertAlmostEqual(plan.doors["d1"].width, 0.9)
        self.assertAlmostEqual(plan.windows["win1"].width, 1.2)
        self.assertAlmostEqual(plan.furniture["f1"].area, 1.8)

    def test_unit_conversions(self) -> None:
        ft_plan = parse_floorplan(
            {"units": "ft", "rooms": [{"id": "r1", "x": 0, "y": 0, "width": 10, "height": 10}]}
        )
        self.assertAlmostEqual(ft_plan.rooms["r1"].width, 3.048)

        in_plan = parse_floorplan(
            {"units": "in", "doors": [{"id": "d1", "x": 0, "y": 0, "width": 36}]}
        )
        self.assertAlmostEqual(in_plan.doors["d1"].width, 0.9144)

        mm_plan = parse_floorplan(
            {"units": "mm", "walls": [{"id": "w1", "x1": 0, "y1": 0, "x2": 2500, "y2": 0}]}
        )
        self.assertAlmostEqual(mm_plan.walls["w1"].length, 2.5)

    def test_invalid_schemas_raise(self) -> None:
        invalid_cases = [
            [],  # not a dict
            {},  # missing units
            {"units": "yards"},  # unsupported unit
            {"units": "m", "scale": 0},  # non-positive scale
            {"units": "m", "width": True},  # bool as number
            {"units": "m", "rooms": [{"id": "", "x": 0, "y": 0, "width": 1, "height": 1}]},
            {
                "units": "m",
                "rooms": [
                    {"id": "dup", "x": 0, "y": 0, "width": 2, "height": 2},
                    {"id": "dup", "x": 2, "y": 0, "width": 2, "height": 2},
                ],
            },
            {"units": "m", "rooms": [{"id": "r1", "x": 0, "y": 0, "width": -1, "height": 2}]},
            {"units": "m", "rooms": [{"id": "r1", "points": [[0, 0], [1, 0]]}]},  # <3 pts
            {"units": "m", "rooms": [{"id": "r1", "points": [[0, 0], [2, 0], [4, 0]]}]},  # collinear
            {"units": "m", "walls": [{"id": "w1", "x1": 0, "y1": 0, "x2": 0, "y2": 0}]},  # 0 length
            {"units": "m", "furniture": [{"id": "f1", "x": 0, "y": 0, "width": 1}]},  # missing height
        ]
        for case in invalid_cases:
            with self.subTest(case=case):
                with self.assertRaises(SchemaError):
                    parse_floorplan(case)


if __name__ == "__main__":
    unittest.main()
