"""Snapshot comparison and regression detection."""

from __future__ import annotations

from dataclasses import dataclass
import json
import math
from typing import Any, Sequence

DEFAULT_METRICS: tuple[str, ...] = ("median_ms", "p95_ms", "peak_kb")


@dataclass(frozen=True)
class MetricDiff:
    """Comparison outcome for a single numeric metric."""

    metric: str
    baseline: float
    current: float
    delta: float
    pct_change: float
    regressed: bool


@dataclass(frozen=True)
class ComparisonResult:
    """Overall comparison outcome between baseline and current snapshots."""

    baseline_label: str
    current_label: str
    threshold_pct: float
    passed: bool
    diffs: list[MetricDiff]


def compare_snapshots(
    baseline: dict[str, Any],
    current: dict[str, Any],
    threshold_pct: float = 10.0,
    metrics: Sequence[str] = DEFAULT_METRICS,
) -> ComparisonResult:
    """Compare two snapshot dicts and flag metrics whose increase exceeds threshold_pct."""
    if threshold_pct < 0:
        raise ValueError(f"threshold_pct must be >= 0, got {threshold_pct}")

    diffs: list[MetricDiff] = []
    for metric in metrics:
        if metric not in baseline:
            raise KeyError(f"Metric '{metric}' missing from baseline snapshot")
        if metric not in current:
            raise KeyError(f"Metric '{metric}' missing from current snapshot")

        b_val = float(baseline[metric])
        c_val = float(current[metric])
        delta = c_val - b_val

        if b_val == 0.0:
            pct_change = 0.0 if c_val <= 0.0 else math.inf
        else:
            pct_change = (delta / b_val) * 100.0

        regressed = pct_change > threshold_pct
        diffs.append(
            MetricDiff(
                metric=metric,
                baseline=b_val,
                current=c_val,
                delta=round(delta, 4),
                pct_change=round(pct_change, 2) if math.isfinite(pct_change) else pct_change,
                regressed=regressed,
            )
        )

    passed = not any(d.regressed for d in diffs)
    return ComparisonResult(
        baseline_label=str(baseline.get("label", "baseline")),
        current_label=str(current.get("label", "current")),
        threshold_pct=threshold_pct,
        passed=passed,
        diffs=diffs,
    )


def format_comparison_text(comp: ComparisonResult) -> str:
    """Render a human-readable comparison table."""
    status = "PASS" if comp.passed else "FAIL (regression detected)"
    lines = [
        f"BenchGuard Compare: {comp.baseline_label} -> {comp.current_label} "
        f"(threshold: +{comp.threshold_pct:.2f}%)",
        f"Status: {status}",
        "",
        f"{'Metric':<12} {'Baseline':>12} {'Current':>12} {'Delta':>12} {'Change %':>10} {'Result':>8}",
        "-" * 70,
    ]
    for d in comp.diffs:
        pct_str = "+inf%" if math.isinf(d.pct_change) else f"{d.pct_change:+.2f}%"
        res_str = "REGRESS" if d.regressed else "OK"
        lines.append(
            f"{d.metric:<12} {d.baseline:>12.4f} {d.current:>12.4f} "
            f"{d.delta:>+12.4f} {pct_str:>10} {res_str:>8}"
        )
    return "\n".join(lines)


def format_comparison_json(comp: ComparisonResult, indent: int = 2) -> str:
    """Render comparison result as JSON."""
    payload = {
        "baseline_label": comp.baseline_label,
        "current_label": comp.current_label,
        "threshold_pct": comp.threshold_pct,
        "passed": comp.passed,
        "metrics": [
            {
                "metric": d.metric,
                "baseline": d.baseline,
                "current": d.current,
                "delta": d.delta,
                "pct_change": d.pct_change if math.isfinite(d.pct_change) else "inf",
                "regressed": d.regressed,
            }
            for d in comp.diffs
        ],
    }
    return json.dumps(payload, indent=indent)
