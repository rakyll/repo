"""Output formatters (text, json, markdown) for DiffReport."""

from __future__ import annotations

import json
from typing import Any, Dict

from apidiff.model import ApiChange, DiffReport


def _change_to_dict(change: ApiChange) -> Dict[str, Any]:
    return {
        "severity": change.severity,
        "change_type": change.change_type,
        "module": change.module,
        "symbol": change.symbol,
        "detail": change.detail,
        "old_value": change.old_value,
        "new_value": change.new_value,
    }


def format_json(report: DiffReport) -> str:
    payload = {
        "old": report.old_label,
        "new": report.new_label,
        "semver_bump": report.semver_bump,
        "has_breaking_changes": report.has_breaking_changes,
        "summary": {
            "modules_compared": report.modules_compared,
            "breaking_count": len(report.breaking_changes),
            "non_breaking_count": len(report.non_breaking_changes),
            "total_changes": len(report.changes),
        },
        "breaking_changes": [_change_to_dict(c) for c in report.breaking_changes],
        "non_breaking_changes": [_change_to_dict(c) for c in report.non_breaking_changes],
    }
    return json.dumps(payload, indent=2)


def format_text(report: DiffReport) -> str:
    lines = [
        f"API Diff: {report.old_label} -> {report.new_label}",
        f"Modules compared: {report.modules_compared}",
        f"Recommended semver bump: {report.semver_bump}",
        "",
    ]

    breaking = report.breaking_changes
    non_breaking = report.non_breaking_changes

    if breaking:
        lines.append(f"Breaking changes ({len(breaking)}):")
        for c in breaking:
            lines.append(f"  [BREAKING] {c.module}.{c.symbol}: {c.detail}")
        lines.append("")

    if non_breaking:
        lines.append(f"Non-breaking changes ({len(non_breaking)}):")
        for c in non_breaking:
            lines.append(f"  [ADDITION] {c.module}.{c.symbol}: {c.detail}")
        lines.append("")

    if not breaking and not non_breaking:
        lines.append("No public API changes detected.")

    return "\n".join(lines).rstrip()


def format_markdown(report: DiffReport) -> str:
    lines = [
        "# API Compatibility Report",
        "",
        f"- **Old:** `{report.old_label}`",
        f"- **New:** `{report.new_label}`",
        f"- **Modules compared:** {report.modules_compared}",
        f"- **Recommended semver bump:** `{report.semver_bump}`",
        f"- **Breaking changes:** {len(report.breaking_changes)}",
        f"- **Non-breaking changes:** {len(report.non_breaking_changes)}",
        "",
    ]

    if report.breaking_changes:
        lines.append("## Breaking Changes")
        lines.append("")
        lines.append("| Module | Symbol | Type | Detail |")
        lines.append("| --- | --- | --- | --- |")
        for c in report.breaking_changes:
            lines.append(f"| `{c.module}` | `{c.symbol}` | `{c.change_type}` | {c.detail} |")
        lines.append("")

    if report.non_breaking_changes:
        lines.append("## Non-Breaking Changes")
        lines.append("")
        lines.append("| Module | Symbol | Type | Detail |")
        lines.append("| --- | --- | --- | --- |")
        for c in report.non_breaking_changes:
            lines.append(f"| `{c.module}` | `{c.symbol}` | `{c.change_type}` | {c.detail} |")
        lines.append("")

    if not report.changes:
        lines.append("_No public API changes detected._")

    return "\n".join(lines).rstrip()


def format_report(report: DiffReport, fmt: str) -> str:
    if fmt == "text":
        return format_text(report)
    if fmt == "json":
        return format_json(report)
    if fmt == "markdown":
        return format_markdown(report)
    raise ValueError(f"Unsupported format: {fmt}")
