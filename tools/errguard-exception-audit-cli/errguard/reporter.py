"""Output formatters for errguard findings."""

from __future__ import annotations

import json
from typing import Sequence

from errguard.scanner import Finding


def format_text(findings: Sequence[Finding], files_scanned: int) -> str:
    """Format findings as human-readable text."""
    lines = [
        f"{f.path}:{f.line}:{f.col}: {f.rule} {f.message}"
        for f in findings
    ]
    summary = (
        f"Scanned {files_scanned} file(s); found {len(findings)} issue(s)."
    )
    lines.append(summary)
    return "\n".join(lines)


def format_json(findings: Sequence[Finding], files_scanned: int) -> str:
    """Format findings as JSON."""
    payload = {
        "files_scanned": files_scanned,
        "findings_count": len(findings),
        "findings": [f.to_dict() for f in findings],
    }
    return json.dumps(payload, indent=2)


def format_report(
    findings: Sequence[Finding],
    files_scanned: int,
    output_format: str = "text",
) -> str:
    """Dispatch formatting based on output_format ('text' or 'json')."""
    if output_format == "json":
        return format_json(findings, files_scanned)
    if output_format == "text":
        return format_text(findings, files_scanned)
    raise ValueError(f"Unsupported format: {output_format}")
