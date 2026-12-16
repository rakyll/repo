"""End-to-end CLI tests for `python3 -m plancad`."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


_SAMPLE_PLAN = {
    "title": "CLI Cottage",
    "units": "m",
    "scale": 1.0,
    "rooms": [
        {"id": "main", "name": "Main Hall", "x": 0, "y": 0, "width": 5, "height": 4},
    ],
    "walls": [
        {"id": "w1", "start": [0, 0], "end": [5, 0], "thickness": 0.2},
        {"id": "w2", "start": [5, 0], "end": [5, 4], "thickness": 0.2},
    ],
    "doors": [
        {"id": "d1", "wall_id": "w1", "offset": 1.0, "width": 0.9, "height": 2.1},
    ],
    "windows": [
        {"id": "win1", "wall_id": "w2", "offset": 1.0, "width": 1.2, "height": 1.2, "sill_height": 0.9},
    ],
}


class TestCLI(unittest.TestCase):
    def _run_cli(self, args: list[str], stdin_data: str | None = None) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        return subprocess.run(
            [sys.executable, "-m", "plancad", *args],
            input=stdin_data,
            text=True,
            capture_output=True,
            env=env,
            check=False,
        )

    def test_cli_stdin_dxf_json_summary(self) -> None:
        proc = self._run_cli(
            ["-", "--format", "dxf", "--json"],
            stdin_data=json.dumps(_SAMPLE_PLAN),
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        summary = json.loads(proc.stdout)
        self.assertEqual(summary["format"], "dxf")
        self.assertEqual(summary["counts"], {"rooms": 1, "walls": 2, "doors": 1, "windows": 1})
        self.assertIn("dxf_entities", summary)
        self.assertGreater(summary["dxf_entities"]["total"], 0)
        self.assertAlmostEqual(summary["dimensions"]["total_room_area"], 20.0)
        self.assertAlmostEqual(summary["bounding_box"]["width"], 5.1)

    def test_cli_file_obj_output_and_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            in_path = tmp / "plan.json"
            out_path = tmp / "model.obj"
            in_path.write_text(json.dumps(_SAMPLE_PLAN), encoding="utf-8")

            proc = self._run_cli(
                [str(in_path), "--format", "obj", "--wall-height", "3.2", "-o", str(out_path), "--json"]
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            self.assertTrue(out_path.exists())
            obj_text = out_path.read_text(encoding="utf-8")
            self.assertIn("o room_main", obj_text)
            self.assertIn("o wall_w1", obj_text)
            self.assertIn(" 3.200000\n", obj_text)

            summary = json.loads(proc.stdout)
            self.assertEqual(summary["format"], "obj")
            self.assertEqual(summary["wall_height"], 3.2)
            self.assertIn("obj_mesh", summary)
            self.assertGreater(summary["obj_mesh"]["vertices"], 0)
            self.assertGreater(summary["obj_mesh"]["faces"], 0)

    def test_cli_stdout_dxf_and_obj(self) -> None:
        raw = json.dumps(_SAMPLE_PLAN)
        proc_dxf = self._run_cli(["-", "--format", "dxf"], stdin_data=raw)
        self.assertEqual(proc_dxf.returncode, 0, msg=proc_dxf.stderr)
        self.assertIn("SECTION", proc_dxf.stdout)
        self.assertIn("EOF", proc_dxf.stdout)

        proc_obj = self._run_cli(["-", "--format", "obj", "--wall-height", "2.6"], stdin_data=raw)
        self.assertEqual(proc_obj.returncode, 0, msg=proc_obj.stderr)
        self.assertIn("g walls", proc_obj.stdout)
        self.assertIn(" 2.600000\n", proc_obj.stdout)

    def test_cli_errors(self) -> None:
        proc_missing = self._run_cli(["/nonexistent/plan.json"])
        self.assertNotEqual(proc_missing.returncode, 0)
        self.assertIn("Error:", proc_missing.stderr)

        proc_bad_height = self._run_cli(["-", "--wall-height", "-1"], stdin_data=json.dumps(_SAMPLE_PLAN))
        self.assertNotEqual(proc_bad_height.returncode, 0)
        self.assertIn("Error:", proc_bad_height.stderr)


if __name__ == "__main__":
    unittest.main()
