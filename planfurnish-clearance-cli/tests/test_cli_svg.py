import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from planfurnish.cli import main

REPO_ROOT = Path(__file__).resolve().parent.parent
EXAMPLES_DIR = REPO_ROOT / "examples"


class TestCliAndSvg(unittest.TestCase):
    def test_cli_auto_place_outputs_json_and_svg_clean(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            out_json = Path(tmpdir) / "placed.json"
            out_svg = Path(tmpdir) / "placed.svg"
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = main(
                    [
                        str(EXAMPLES_DIR / "sample_layout.json"),
                        "--catalog",
                        str(EXAMPLES_DIR / "sample_catalog.json"),
                        "--auto-place",
                        "--out-json",
                        str(out_json),
                        "--out-svg",
                        str(out_svg),
                    ]
                )
            self.assertEqual(code, 0)
            self.assertIn("PASS:", buf.getvalue())
            self.assertTrue(out_json.exists())
            self.assertTrue(out_svg.exists())

            data = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(len(data["furniture"]), 6)

            svg_text = out_svg.read_text(encoding="utf-8")
            self.assertIn("<svg", svg_text)
            self.assertIn("Living Room", svg_text)
            self.assertIn("3-Seat Sofa", svg_text)

    def test_cli_violation_exit_code_1_and_json_report_and_svg_callouts(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            bad_layout = Path(tmpdir) / "bad.json"
            bad_svg = Path(tmpdir) / "bad.svg"
            bad_layout.write_text(
                json.dumps(
                    {
                        "units": "m",
                        "min_walkway": 0.9,
                        "bounds": {"x": 0, "y": 0, "width": 5, "height": 5},
                        "rooms": [
                            {"id": "r1", "name": "Room", "type": "living", "x": 0, "y": 0, "width": 5, "height": 5}
                        ],
                        "openings": [
                            {
                                "id": "d1",
                                "type": "door",
                                "room_id": "r1",
                                "x": 0.0,
                                "y": 0.0,
                                "width": 1.0,
                                "orientation": "horizontal",
                                "swing": "south",
                            }
                        ],
                        "furniture": [
                            {
                                "id": "sofa1",
                                "catalog_id": "sofa",
                                "name": "Sofa",
                                "room_id": "r1",
                                "x": 0.1,
                                "y": 0.1,
                                "width": 2.0,
                                "height": 0.9,
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )

            buf = io.StringIO()
            with redirect_stdout(buf):
                code = main(
                    [
                        str(bad_layout),
                        "--format",
                        "json",
                        "--out-svg",
                        str(bad_svg),
                    ]
                )
            self.assertEqual(code, 1)
            report = json.loads(buf.getvalue())
            self.assertEqual(report["status"], "fail")
            self.assertGreater(report["violation_count"], 0)
            codes = {v["code"] for v in report["violations"]}
            self.assertIn("DOOR_SWING_COLLISION", codes)

            svg_text = bad_svg.read_text(encoding="utf-8")
            self.assertIn("Clearance Violations", svg_text)

    def test_module_entrypoint_subprocess(self) -> None:
        env = dict(os.environ)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "planfurnish",
                str(EXAMPLES_DIR / "sample_layout.json"),
                "--catalog",
                str(EXAMPLES_DIR / "sample_catalog.json"),
                "--auto-place",
            ],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertIn("PASS:", proc.stdout)


if __name__ == "__main__":
    unittest.main()
