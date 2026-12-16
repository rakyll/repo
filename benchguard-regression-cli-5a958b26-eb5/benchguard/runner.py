"""Benchmark runner for Python callables and scripts."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import importlib
import math
import os
from pathlib import Path
import statistics
import sys
import time
import tracemalloc
from typing import Any, Callable


@dataclass(frozen=True)
class BenchmarkResult:
    """Measured timing and memory statistics for a single benchmark target."""

    label: str
    target: str
    timestamp: str
    warmup: int
    iterations: int
    median_ms: float
    p95_ms: float
    peak_kb: float
    min_ms: float
    max_ms: float


def percentile(sorted_values: list[float], pct: float) -> float:
    """Compute a linear-interpolated percentile from a non-empty sorted list."""
    if not sorted_values:
        raise ValueError("sorted_values must not be empty")
    if not 0.0 <= pct <= 100.0:
        raise ValueError(f"pct must be between 0 and 100, got {pct}")
    if len(sorted_values) == 1:
        return sorted_values[0]
    rank = (pct / 100.0) * (len(sorted_values) - 1)
    low = int(math.floor(rank))
    high = int(math.ceil(rank))
    if low == high:
        return sorted_values[low]
    frac = rank - low
    return sorted_values[low] + frac * (sorted_values[high] - sorted_values[low])


def resolve_target(target: str) -> Callable[[], Any]:
    """Resolve a 'module:callable' spec or a Python script path into a zero-arg callable."""
    target = target.strip()
    if not target:
        raise ValueError("Target must not be empty")

    path = Path(target)
    if path.is_file() or (target.endswith(".py") and ":" not in target):
        if not path.is_file():
            raise FileNotFoundError(f"Script not found: {target}")
        abs_path = str(path.resolve())
        source = path.read_text(encoding="utf-8")
        code = compile(source, abs_path, "exec")

        def _run_script() -> None:
            ns: dict[str, Any] = {
                "__name__": "__main__",
                "__file__": abs_path,
            }
            exec(code, ns)

        return _run_script

    if ":" in target:
        module_name, attr_path = target.split(":", 1)
        if not module_name or not attr_path:
            raise ValueError(
                f"Invalid callable target '{target}': expected 'module:callable'"
            )
        cwd = os.getcwd()
        if cwd not in sys.path:
            sys.path.insert(0, cwd)
        obj: Any = importlib.import_module(module_name)
        for part in attr_path.split("."):
            if not part:
                raise ValueError(
                    f"Invalid attribute path in target '{target}'"
                )
            obj = getattr(obj, part)
        if not callable(obj):
            raise TypeError(f"Target '{target}' resolved to non-callable {type(obj).__name__}")
        return obj

    raise ValueError(
        f"Invalid target '{target}': expected an existing script path or 'module:callable'"
    )


def run_benchmark(
    target: str,
    warmup: int = 1,
    iterations: int = 10,
    label: str | None = None,
) -> BenchmarkResult:
    """Execute warmup + timed iterations and measure peak tracemalloc memory."""
    if warmup < 0:
        raise ValueError(f"warmup must be >= 0, got {warmup}")
    if iterations < 1:
        raise ValueError(f"iterations must be >= 1, got {iterations}")

    fn = resolve_target(target)
    resolved_label = label.strip() if label and label.strip() else target

    for _ in range(warmup):
        fn()

    durations_ms: list[float] = []
    for _ in range(iterations):
        start = time.perf_counter()
        fn()
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        durations_ms.append(elapsed_ms)

    sorted_durations = sorted(durations_ms)
    median_ms = statistics.median(sorted_durations)
    p95_ms = percentile(sorted_durations, 95.0)
    min_ms = sorted_durations[0]
    max_ms = sorted_durations[-1]

    was_tracing = tracemalloc.is_tracing()
    if not was_tracing:
        tracemalloc.start()
    else:
        tracemalloc.reset_peak()

    try:
        fn()
        _, peak_bytes = tracemalloc.get_traced_memory()
    finally:
        if not was_tracing:
            tracemalloc.stop()

    peak_kb = peak_bytes / 1024.0
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    return BenchmarkResult(
        label=resolved_label,
        target=target,
        timestamp=timestamp,
        warmup=warmup,
        iterations=iterations,
        median_ms=round(median_ms, 4),
        p95_ms=round(p95_ms, 4),
        peak_kb=round(peak_kb, 4),
        min_ms=round(min_ms, 4),
        max_ms=round(max_ms, 4),
    )
