"""Text and JSON formatters for pymetrics complexity reports."""

from __future__ import annotations

import json
from typing import Any

from pymetrics.scanner import FunctionMetrics, MetricsReport


def _function_to_dict(fn: FunctionMetrics) -> dict[str, Any]:
    return {
        "file": fn.file,
        "name": fn.name,
        "kind": fn.kind,
        "lineno": fn.lineno,
        "end_lineno": fn.end_lineno,
        "cc": fn.cc,
        "max_depth": fn.max_depth,
        "params": fn.params,
        "loc": fn.loc,
        "exceeded": list(fn.exceeded),
    }


def build_json_payload(report: MetricsReport) -> dict[str, Any]:
    """Convert a MetricsReport into a JSON-serializable dictionary."""
    t = report.thresholds
    return {
        "summary": {
            "files_scanned": report.files_scanned,
            "total_functions": report.total_functions,
            "violations_count": report.violations_count,
            "passed": report.passed,
            "thresholds": {
                "max_cc": t.max_cc,
                "max_depth": t.max_depth,
                "max_params": t.max_params,
                "max_loc": t.max_loc,
            },
        },
        "findings": [_function_to_dict(fn) for fn in report.findings],
        "functions": [_function_to_dict(fn) for fn in report.functions],
        "warnings": list(report.warnings),
    }


def format_json(report: MetricsReport) -> str:
    """Format a MetricsReport as pretty-printed JSON."""
    return json.dumps(build_json_payload(report), indent=2)


def format_text(report: MetricsReport, verbose: bool = False) -> str:
    """Format a MetricsReport as a human-readable text report."""
    t = report.thresholds
    status = "PASS" if report.passed else "FAIL"
    lines: list[str] = [
        "PyMetrics Complexity Report",
        "===========================",
        (
            f"Summary: {status} | files={report.files_scanned} | "
            f"functions={report.total_functions} | "
            f"findings={report.violations_count}"
        ),
        (
            f"Thresholds: max_cc={t.max_cc}, max_depth={t.max_depth}, "
            f"max_params={t.max_params}, max_loc={t.max_loc}"
        ),
    ]

    findings = report.findings
    if findings:
        lines.append("")
        lines.append("Findings (exceeded thresholds):")
        for fn in findings:
            exceeded_str = ", ".join(fn.exceeded)
            lines.append(
                f"  - {fn.file}:{fn.lineno} {fn.name} "
                f"[cc={fn.cc}, depth={fn.max_depth}, params={fn.params}, loc={fn.loc}] "
                f"(exceeded: {exceeded_str})"
            )
    else:
        lines.append("")
        lines.append("All analyzed functions are within configured thresholds.")

    if verbose and report.functions:
        lines.append("")
        lines.append("All Functions:")
        for fn in report.functions:
            flag = "FAIL" if fn.exceeded else "OK"
            lines.append(
                f"  - [{flag}] {fn.file}:{fn.lineno} {fn.name} "
                f"(cc={fn.cc}, depth={fn.max_depth}, params={fn.params}, loc={fn.loc})"
            )

    if report.warnings:
        lines.append("")
        lines.append("Warnings:")
        for w in report.warnings:
            lines.append(f"  ! {w}")

    return "\n".join(lines)
