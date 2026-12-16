"""Unit tests for plancheck.cli and formatters."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from plancheck.cli import main


REPO_ROOT = Path(__file__).resolve().parent.parent
CLEAN_SAMPLE = REPO_ROOT / "examples" / "clean_layout.json"
DEFECTIVE_SAMPLE = REPO_ROOT / "examples" / "defective_layout.json"


class TestCLI(unittest.TestCase):
    def _run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        return subprocess.run(
            [sys.executable, "-m", "plancheck", *args],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_clean_layout_text_exits_zero(self) -> None:
        proc = self._run_cli(str(CLEAN_SAMPLE))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("OK:", proc.stdout)

    def test_clean_layout_json_exits_zero(self) -> None:
        proc = self._run_cli(str(CLEAN_SAMPLE), "--format", "json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["status"], "pass")
        self.assertEqual(payload["defect_count"], 0)
        self.assertEqual(payload["defects"], [])

    def test_defective_layout_text_and_json_exit_nonzero(self) -> None:
        proc_text = self._run_cli(str(DEFECTIVE_SAMPLE), "--format", "text")
        self.assertEqual(proc_text.returncode, 1)
        for rule_id in ("PC101", "PC202", "PC301", "PC401"):
            self.assertIn(rule_id, proc_text.stdout)

        proc_json = self._run_cli(str(DEFECTIVE_SAMPLE), "--format", "json")
        self.assertEqual(proc_json.returncode, 1)
        payload = json.loads(proc_json.stdout)
        self.assertEqual(payload["status"], "fail")
        self.assertGreaterEqual(payload["defect_count"], 4)
        found_rules = {d["rule_id"] for d in payload["defects"]}
        self.assertTrue({"PC101", "PC202", "PC301", "PC401"}.issubset(found_rules))
        for defect in payload["defects"]:
            self.assertIn("rule_id", defect)
            self.assertIn("element_ids", defect)
            self.assertIn("coordinates", defect)
            self.assertIn("x", defect["coordinates"])
            self.assertIn("y", defect["coordinates"])

    def test_invalid_json_exits_nonzero(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            bad_file = Path(tmpdir) / "bad.json"
            bad_file.write_text("{not valid json", encoding="utf-8")

            proc_json = self._run_cli(str(bad_file), "--format", "json")
            self.assertEqual(proc_json.returncode, 2)
            payload = json.loads(proc_json.stdout)
            self.assertEqual(payload["status"], "error")
            self.assertIn("Invalid JSON", payload["error"])

            proc_text = self._run_cli(str(bad_file), "--format", "text")
            self.assertEqual(proc_text.returncode, 2)
            self.assertIn("Error:", proc_text.stderr)

    def test_min_walkway_override(self) -> None:
        # In clean_layout.json, sofa (y=100..190) and coffee_table (y=270..330) have 80 cm gap.
        # With --min-walkway 90, it should fail with PC401.
        rc = main([str(CLEAN_SAMPLE), "--min-walkway", "90", "--format", "json"])
        self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()
