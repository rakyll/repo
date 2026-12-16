"""Summary report formatters (text and JSON) for clispec."""

from __future__ import annotations

import json

from clispec.runner import SuiteResult


def format_text(result: SuiteResult) -> str:
    """Format a SuiteResult as a human-readable text report."""
    lines: list[str] = [f"Suite: {result.suite_name}"]
    for case in result.cases:
        status = "PASS" if case.passed else "FAIL"
        lines.append(f"[{status}] {case.name} ({case.duration_ms:.1f} ms)")
        if not case.passed:
            for failure in case.failures:
                lines.append(f"  - {failure.field}: {failure.message}")

    lines.append(
        f"Summary: {result.passed_count} passed, {result.failed_count} failed, "
        f"{result.total_count} total ({result.duration_ms:.1f} ms)"
    )
    return "\n".join(lines)


def format_json(result: SuiteResult) -> str:
    """Format a SuiteResult as deterministic JSON."""
    return json.dumps(result.to_dict(), indent=2, sort_keys=False)
