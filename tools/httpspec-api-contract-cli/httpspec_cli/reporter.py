"""Text and JSON output formatters for contract suite results."""

from __future__ import annotations

import json

from .runner import SuiteResult


def format_report(result: SuiteResult, fmt: str = "text") -> str:
    """Render a SuiteResult as human-readable text or JSON."""
    if fmt == "json":
        return json.dumps(result.to_dict(), indent=2)

    lines: list[str] = []
    header = f"Suite: {result.suite_name}"
    if result.base_url:
        header += f" ({result.base_url})"
    lines.append(header)
    lines.append("-" * len(header))

    if result.error:
        lines.append(f"ERROR: {result.error}")

    for contract in result.contracts:
        badge = "PASS" if contract.passed else "FAIL"
        status_str = f" [{contract.status}]" if contract.status is not None else ""
        lines.append(
            f"[{badge}] {contract.name} — {contract.method} {contract.url}{status_str} ({contract.latency_ms:.2f}ms)"
        )
        if contract.error:
            lines.append(f"       error: {contract.error}")
        for assertion in contract.assertions:
            if not assertion.passed:
                lines.append(f"       fail ({assertion.kind}): {assertion.message}")
        if contract.captured:
            captured_keys = ", ".join(f"{k}={v!r}" for k, v in contract.captured.items())
            lines.append(f"       captured: {captured_keys}")

    lines.append("")
    summary_status = "PASSED" if result.passed else "FAILED"
    lines.append(
        f"Result: {summary_status} | {result.passed_count}/{result.total} passed, "
        f"{result.failed_count} failed in {result.duration_ms:.2f}ms"
    )
    return "\n".join(lines)
