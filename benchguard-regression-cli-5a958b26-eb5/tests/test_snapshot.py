"""Tests for benchguard.snapshot."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from benchguard.runner import BenchmarkResult
from benchguard.snapshot import (
    format_json,
    format_jsonl,
    load_snapshot,
    save_snapshot,
    snapshot_to_dict,
)


def _make_result(label: str = "fn", median_ms: float = 1.5, peak_kb: float = 12.0) -> BenchmarkResult:
    return BenchmarkResult(
        label=label,
        target="mod:fn",
        timestamp="2026-12-16T06:55:32Z",
        warmup=1,
        iterations=10,
        median_ms=median_ms,
        p95_ms=median_ms + 0.5,
        peak_kb=peak_kb,
        min_ms=median_ms - 0.2,
        max_ms=median_ms + 0.7,
    )


class SnapshotTests(unittest.TestCase):
    def test_termchart_compatible_flat_jsonl(self) -> None:
        res = _make_result(label="chart-run", median_ms=2.34, peak_kb=45.6)
        line = format_jsonl(res)
        self.assertNotIn("\n", line)
        parsed = json.loads(line)
        self.assertIsInstance(parsed, dict)
        # Flat schema: only str, int, float values
        for key, val in parsed.items():
            self.assertIsInstance(key, str)
            self.assertIsInstance(val, (str, int, float))
        self.assertEqual(parsed["label"], "chart-run")
        self.assertIn("timestamp", parsed)
        self.assertEqual(parsed["median_ms"], 2.34)
        self.assertEqual(parsed["peak_kb"], 45.6)

    def test_save_and_load_json(self) -> None:
        res = _make_result(label="baseline")
        with tempfile.TemporaryDirectory() as tmpdir:
            out = Path(tmpdir) / "nested" / "baseline.json"
            save_snapshot(res, out)
            loaded = load_snapshot(out)
            self.assertEqual(loaded, snapshot_to_dict(res))
            self.assertEqual(json.loads(format_json(res)), loaded)

    def test_save_append_and_load_jsonl_with_label(self) -> None:
        r1 = _make_result(label="v1", median_ms=1.0)
        r2 = _make_result(label="v2", median_ms=2.0)
        r3 = _make_result(label="v1", median_ms=1.1)
        with tempfile.TemporaryDirectory() as tmpdir:
            out = Path(tmpdir) / "history.jsonl"
            save_snapshot(r1, out, append=True)
            save_snapshot(r2, out, append=True)
            save_snapshot(r3, out, append=True)

            lines = out.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(lines), 3)

            latest = load_snapshot(out)
            self.assertEqual(latest["label"], "v1")
            self.assertEqual(latest["median_ms"], 1.1)

            v2 = load_snapshot(out, label="v2")
            self.assertEqual(v2["median_ms"], 2.0)

            with self.assertRaises(ValueError):
                load_snapshot(out, label="missing")


if __name__ == "__main__":
    unittest.main()
