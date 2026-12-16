"""Output formatters (text and JSON) for TypeCov reports."""

from __future__ import annotations

import json

from typecov.analyzer import PackageReport


def format_json(report: PackageReport) -> str:
    """Render a PackageReport as formatted JSON."""
    return json.dumps(report.to_dict(), indent=2)


def format_text(report: PackageReport) -> str:
    """Render a PackageReport as human-readable text."""
    lines: list[str] = []

    if not report.files:
        lines.append("No Python files found.")
        return "\n".join(lines)

    for f in report.files:
        lines.append(
            f"{f.path}: {f.coverage_percent:.2f}% "
            f"({f.typed_annotations}/{f.total_annotations} annotations; "
            f"params {f.typed_params}/{f.total_params}, "
            f"returns {f.typed_returns}/{f.total_returns}, "
            f"Any: {len(f.any_usages)}, "
            f"type:ignore: {len(f.type_ignores)})"
        )
        for mp in f.missing_params:
            lines.append(f"  L{mp.lineno}: missing parameter annotation '{mp.parameter}' in {mp.function}")
        for mr in f.missing_returns:
            lines.append(f"  L{mr.lineno}: missing return annotation in {mr.function}")
        for au in f.any_usages:
            lines.append(f"  L{au.lineno}:{au.col_offset}: Any usage ({au.detail})")
        for ti in f.type_ignores:
            lines.append(f"  L{ti.lineno}: type:ignore comment ({ti.comment})")

    lines.append("-" * 60)
    lines.append(
        f"Package coverage: {report.coverage_percent:.2f}% "
        f"({report.typed_annotations}/{report.total_annotations} across {len(report.files)} file(s))"
    )
    lines.append(
        f"Totals: params {report.typed_params}/{report.total_params}, "
        f"returns {report.typed_returns}/{report.total_returns}, "
        f"Any: {report.any_count}, "
        f"type:ignore: {report.type_ignore_count}"
    )
    return "\n".join(lines)
