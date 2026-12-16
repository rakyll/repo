"""Tests for benchguard.runner."""

from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
import time
import unittest

from benchguard.runner import percentile, resolve_target, run_benchmark


class RunnerTests(unittest.TestCase):
    def test_percentile_single_and_interpolated(self) -> None:
        self.assertEqual(percentile([5.0], 95.0), 5.0)
        vals = [10.0, 20.0, 30.0, 40.0, 50.0]
        self.assertAlmostEqual(percentile(vals, 50.0), 30.0)
        self.assertAlmostEqual(percentile(vals, 95.0), 48.0)

    def test_percentile_validation(self) -> None:
        with self.assertRaises(ValueError):
            percentile([], 50.0)
        with self.assertRaises(ValueError):
            percentile([1.0], 101.0)

    def test_warmup_and_iteration_counts_and_tracemalloc(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            mod_path = Path(tmpdir) / "sample_target_mod.py"
            mod_path.write_text(
                "CALLS = 0\n"
                "def work():\n"
                "    global CALLS\n"
                "    CALLS += 1\n"
                "    data = [i for i in range(2000)]\n"
                "    return sum(data)\n",
                encoding="utf-8",
            )
            sys.path.insert(0, tmpdir)
            try:
                result = run_benchmark(
                    "sample_target_mod:work",
                    warmup=2,
                    iterations=5,
                    label="work-bench",
                )
                import sample_target_mod  # type: ignore

                # 2 warmup + 5 timed + 1 tracemalloc memory pass = 8 calls
                self.assertEqual(sample_target_mod.CALLS, 8)
                self.assertEqual(result.label, "work-bench")
                self.assertEqual(result.warmup, 2)
                self.assertEqual(result.iterations, 5)
                self.assertLessEqual(result.min_ms, result.median_ms)
                self.assertLessEqual(result.median_ms, result.p95_ms)
                self.assertLessEqual(result.p95_ms, result.max_ms)
                self.assertGreater(result.peak_kb, 0.0)
            finally:
                sys.path.remove(tmpdir)
                sys.modules.pop("sample_target_mod", None)

    def test_script_path_target_repeatability(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            script_path = Path(tmpdir) / "sleep_script.py"
            script_path.write_text(
                "import time\ntime.sleep(0.005)\n",
                encoding="utf-8",
            )
            r1 = run_benchmark(str(script_path), warmup=1, iterations=4)
            r2 = run_benchmark(str(script_path), warmup=1, iterations=4)
            self.assertGreaterEqual(r1.median_ms, 4.0)
            self.assertGreaterEqual(r2.median_ms, 4.0)
            self.assertAlmostEqual(r1.median_ms, r2.median_ms, delta=10.0)

    def test_invalid_targets_and_args(self) -> None:
        with self.assertRaises(FileNotFoundError):
            resolve_target("/nonexistent/path/to/script.py")
        with self.assertRaises(ValueError):
            resolve_target("not_a_module_spec")
        with self.assertRaises(ValueError):
            run_benchmark("math:sqrt", warmup=-1, iterations=1)
        with self.assertRaises(ValueError):
            run_benchmark("math:sqrt", warmup=0, iterations=0)


if __name__ == "__main__":
    unittest.main()
