import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestCliIntegration(unittest.TestCase):
    def _run_cli(self, args: list[str], *, direct_script: bool = False) -> subprocess.CompletedProcess[str]:
        env = dict(os.environ)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        cmd = (
            [sys.executable, str(REPO_ROOT / "plandiff" / "cli.py"), *args]
            if direct_script
            else [sys.executable, "-m", "plandiff", *args]
        )
        return subprocess.run(
            cmd,
            cwd=str(REPO_ROOT),
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )

    def test_cli_outputs_and_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            rev_a = tmp_dir / "a.json"
            rev_b = tmp_dir / "b.json"
            rev_a.write_text(
                json.dumps(
                    {
                        "title": "Base",
                        "units": "m",
                        "rooms": [{"id": "r1", "name": "Main", "x": 0, "y": 0, "width": 5, "height": 4}],
                        "doors": [{"id": "d1", "x": 1, "y": 0, "width": 0.9}],
                    }
                ),
                encoding="utf-8",
            )
            rev_b.write_text(
                json.dumps(
                    {
                        "title": "Next",
                        "units": "cm",
                        "rooms": [{"id": "r1", "name": "Main", "x": 0, "y": 0, "width": 400, "height": 300}],
                        "doors": [{"id": "d1", "x": 100, "y": 0, "width": 70}],
                    }
                ),
                encoding="utf-8",
            )

            json_out = tmp_dir / "out.json"
            md_out = tmp_dir / "out.md"
            svg_out = tmp_dir / "out.svg"

            proc = self._run_cli(
                [
                    str(rev_a),
                    str(rev_b),
                    "--format",
                    "json",
                    "--json-out",
                    str(json_out),
                    "--md-out",
                    str(md_out),
                    "--svg-out",
                    str(svg_out),
                ]
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            self.assertTrue(json_out.exists())
            self.assertTrue(md_out.exists())
            self.assertTrue(svg_out.exists())
            data = json.loads(proc.stdout)
            self.assertAlmostEqual(data["summary"]["room_area_m2"]["delta"], -8.0)

            # Area-budget regression -> exit 1
            reg_area = self._run_cli(
                [str(rev_a), str(rev_b), "--max-area-loss", "5.0"],
                direct_script=True,
            )
            self.assertEqual(reg_area.returncode, 1)
            self.assertIn("max_area_loss", reg_area.stderr)

            # Clearance regression -> exit 1
            reg_clear = self._run_cli([str(rev_a), str(rev_b), "--min-clearance", "0.8"])
            self.assertEqual(reg_clear.returncode, 1)
            self.assertIn("min_clearance", reg_clear.stderr)

            # Invalid schema -> exit 2
            bad_file = tmp_dir / "bad.json"
            bad_file.write_text(json.dumps({"units": "invalid"}), encoding="utf-8")
            bad_proc = self._run_cli([str(bad_file), str(rev_b)])
            self.assertEqual(bad_proc.returncode, 2)
            self.assertIn("Schema error", bad_proc.stderr)


if __name__ == "__main__":
    unittest.main()
