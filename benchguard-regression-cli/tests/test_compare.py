"""Tests for benchguard.compare."""

from __future__ import annotations

import json
import unittest

from benchguard.compare import (
    compare_snapshots,
    format_comparison_json,
    format_comparison_text,
)


class CompareTests(unittest.TestCase):
    def test_pass_within_threshold_and_improvements(self) -> None:
        baseline = {"label": "b", "median_ms": 10.0, "p95_ms": 12.0, "peak_kb": 100.0}
        current = {"label": "c", "median_ms": 10.5, "p95_ms": 11.0, "peak_kb": 95.0}
        comp = compare_snapshots(baseline, current, threshold_pct=10.0)
        self.assertTrue(comp.passed)
        self.assertFalse(any(d.regressed for d in comp.diffs))

    def test_fail_on_duration_regression(self) -> None:
        baseline = {"label": "b", "median_ms": 10.0, "p95_ms": 12.0, "peak_kb": 100.0}
        current = {"label": "c", "median_ms": 12.0, "p95_ms": 12.5, "peak_kb": 100.0}
        comp = compare_snapshots(baseline, current, threshold_pct=10.0)
        self.assertFalse(comp.passed)
        by_metric = {d.metric: d for d in comp.diffs}
        self.assertTrue(by_metric["median_ms"].regressed)
        self.assertFalse(by_metric["p95_ms"].regressed)
        self.assertFalse(by_metric["peak_kb"].regressed)

    def test_fail_on_memory_regression(self) -> None:
        baseline = {"label": "b", "median_ms": 10.0, "p95_ms": 12.0, "peak_kb": 100.0}
        current = {"label": "c", "median_ms": 10.0, "p95_ms": 12.0, "peak_kb": 125.0}
        comp = compare_snapshots(baseline, current, threshold_pct=15.0)
        self.assertFalse(comp.passed)
        text = format_comparison_text(comp)
        self.assertIn("FAIL", text)
        self.assertIn("REGRESS", text)
        parsed = json.loads(format_comparison_json(comp))
        self.assertFalse(parsed["passed"])

    def test_zero_baseline_handling(self) -> None:
        baseline = {"median_ms": 0.0, "p95_ms": 0.0, "peak_kb": 0.0}
        same = {"median_ms": 0.0, "p95_ms": 0.0, "peak_kb": 0.0}
        worse = {"median_ms": 0.1, "p95_ms": 0.0, "peak_kb": 0.0}
        self.assertTrue(compare_snapshots(baseline, same, threshold_pct=5.0).passed)
        self.assertFalse(compare_snapshots(baseline, worse, threshold_pct=5.0).passed)


if __name__ == "__main__":
    unittest.main()
