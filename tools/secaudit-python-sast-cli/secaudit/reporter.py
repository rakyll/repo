"""Report formatters (text and JSON) for secaudit findings."""

from __future__ import annotations

import json
from collections import Counter
from typing import Sequence

from secaudit.scanner import Finding


def format_text(
    findings: Sequence[Finding],
    errors: Sequence[tuple[str, str]] = (),
    scanned_files: int = 0,
) -> str:
    """Format findings as a human-readable text report."""
    lines: list[str] = []
    for f in findings:
        sev = str(f.severity).upper()
        lines.append(f"{f.file_path}:{f.line}: [{sev}] {f.rule_id} {f.message}")

    for file_path, err in errors:
        lines.append(f"{file_path}: [ERROR] {err}")

    if not findings and not errors:
        lines.append("No security findings.")

    counts = Counter(str(f.severity) for f in findings)
    breakdown = ", ".join(f"{k}={counts[k]}" for k in sorted(counts))
    summary = f"Scanned {scanned_files} file(s): {len(findings)} finding(s)"
    if breakdown:
        summary += f" ({breakdown})"
    if errors:
        summary += f", {len(errors)} error(s)"
    lines.append(summary)
    return "\n".join(lines)


def format_json(
    findings: Sequence[Finding],
    errors: Sequence[tuple[str, str]] = (),
    scanned_files: int = 0,
    version: str = "0.1.0",
) -> str:
    """Format findings as a structured JSON report."""
    counts = Counter(str(f.severity) for f in findings)
    payload = {
        "tool": "secaudit",
        "version": version,
        "summary": {
            "scanned_files": scanned_files,
            "total_findings": len(findings),
            "by_severity": dict(sorted(counts.items())),
            "error_count": len(errors),
        },
        "findings": [f.to_dict() for f in findings],
        "errors": [{"file_path": p, "error": e} for p, e in errors],
    }
    return json.dumps(payload, indent=2)
