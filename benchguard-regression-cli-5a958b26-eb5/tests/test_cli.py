"""End-to-end CLI tests for benchguard."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent


def _run_cli(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    existing_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = (
        f"{REPO_ROOT}{os.pathsep}{existing_pp}" if existing_pp else str(REPO_ROOT)
    )
    return subprocess.run(
        [sys.executable, "-m", "benchguard", *args],
        cwd=str(cwd or REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


class CliEndToEndTests(unittest.TestCase):
    def test_run_emits_jsonl_and_saves_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            script = tmp / "work.py"
            script.write_text("x = sum(range(1000))\n", encoding="utf-8")
            out_jsonl = tmp / "run.jsonl"

            proc = _run_cli(
                "run",
                str(script),
                "--warmup",
                "1",
                "--iterations",
                "3",
                "--label",
                "e2e",
                "--output",
                str(out_jsonl),
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            stdout_record = json.loads(proc.stdout.strip())
            self.assertEqual(stdout_record["label"], "e2e")
            self.assertIn("median_ms", stdout_record)
            self.assertIn("p95_ms", stdout_record)
            self.assertIn("peak_kb", stdout_record)

            file_record = json.loads(out_jsonl.read_text(encoding="utf-8").strip())
            self.assertEqual(file_record, stdout_record)

    def test_compare_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            baseline = tmp / "baseline.json"
            ok_curr = tmp / "ok.json"
            bad_curr = tmp / "bad.json"

            baseline.write_text(
                json.dumps(
                    {
                        "label": "base",
                        "median_ms": 10.0,
                        "p95_ms": 12.0,
                        "peak_kb": 100.0,
                    }
                ),
                encoding="utf-8",
            )
            ok_curr.write_text(
                json.dumps(
                    {
                        "label": "ok",
                        "median_ms": 10.5,
                        "p95_ms": 12.4,
                        "peak_kb": 102.0,
                    }
                ),
                encoding="utf-8",
            )
            bad_curr.write_text(
                json.dumps(
                    {
                        "label": "bad",
                        "median_ms": 15.0,
                        "p95_ms": 12.0,
                        "peak_kb": 100.0,
                    }
                ),
                encoding="utf-8",
            )

            pass_proc = _run_cli(
                "compare", str(baseline), str(ok_curr), "--threshold-pct", "10"
            )
            self.assertEqual(pass_proc.returncode, 0, msg=pass_proc.stderr)
            self.assertIn("PASS", pass_proc.stdout)

            fail_proc = _run_cli(
                "compare", str(baseline), str(bad_curr), "--threshold-pct", "10"
            )
            self.assertEqual(fail_proc.returncode, 1, msg=fail_proc.stderr)
            self.assertIn("FAIL", fail_proc.stdout)

            err_proc = _run_cli("compare", str(tmp / "missing.json"), str(ok_curr))
            self.assertEqual(err_proc.returncode, 2)


if __name__ == "__main__":
    unittest.main()
