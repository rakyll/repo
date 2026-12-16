"""CLI integration tests for plangen."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


def _run_cli(args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        [sys.executable, "-m", "plangen", *args],
        cwd=str(cwd) if cwd else None,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


class TestCLI(unittest.TestCase):
    def test_cli_stdout_and_output_file(self) -> None:
        spec_data = {
            "footprint": {"width": 10, "height": 8, "units": "m"},
            "rooms": [
                {
                    "id": "living",
                    "name": "Living",
                    "type": "living",
                    "target_area": 48,
                    "min_area": 36,
                    "needs_exterior_wall": True,
                },
                {
                    "id": "kitchen",
                    "name": "Kitchen",
                    "type": "kitchen",
                    "target_area": 32,
                    "min_area": 24,
                    "needs_exterior_wall": True,
                },
            ],
            "adjacencies": [["living", "kitchen"]],
        }
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            spec_path = tmp_path / "spec.json"
            out_path = tmp_path / "layout.json"
            spec_path.write_text(json.dumps(spec_data), encoding="utf-8")

            # Stdout mode
            proc_stdout = _run_cli([str(spec_path), "--strict"])
            self.assertEqual(proc_stdout.returncode, 0, msg=proc_stdout.stderr)
            parsed = json.loads(proc_stdout.stdout)
            self.assertTrue(parsed["compliance_report"]["compliant"])
            self.assertEqual(len(parsed["doors"]), 1)
            self.assertEqual(len(parsed["windows"]), 2)

            # File output mode
            proc_file = _run_cli([str(spec_path), "-o", str(out_path), "--strict"])
            self.assertEqual(proc_file.returncode, 0, msg=proc_file.stderr)
            self.assertTrue(out_path.is_file())
            file_parsed = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertEqual(parsed, file_parsed)

    def test_cli_strict_failure_exit_code_2(self) -> None:
        ids = ["r1", "r2", "r3", "r4", "r5"]
        adjs = [[ids[i], ids[j]] for i in range(5) for j in range(i + 1, 5)]
        spec_data = {
            "footprint": {"width": 10, "height": 10, "units": "m"},
            "rooms": [{"id": rid, "target_area": 20, "min_area": 15} for rid in ids],
            "adjacencies": adjs,
        }
        with tempfile.TemporaryDirectory() as tmp:
            spec_path = Path(tmp) / "k5.json"
            spec_path.write_text(json.dumps(spec_data), encoding="utf-8")

            proc = _run_cli([str(spec_path), "--strict"])
            self.assertEqual(proc.returncode, 2)
            self.assertIn("Strict compliance check failed", proc.stderr)

    def test_cli_error_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            # Missing file
            proc_missing = _run_cli([str(tmp_path / "nope.json")])
            self.assertEqual(proc_missing.returncode, 1)

            # Invalid JSON
            bad_json = tmp_path / "bad.json"
            bad_json.write_text("{invalid", encoding="utf-8")
            proc_bad_json = _run_cli([str(bad_json)])
            self.assertEqual(proc_bad_json.returncode, 1)

            # Invalid spec
            bad_spec = tmp_path / "bad_spec.json"
            bad_spec.write_text(json.dumps({"footprint": {"width": 10, "height": 10}}), encoding="utf-8")
            proc_bad_spec = _run_cli([str(bad_spec)])
            self.assertEqual(proc_bad_spec.returncode, 1)


if __name__ == "__main__":
    unittest.main()
