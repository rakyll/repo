"""Output formatters for AsyncGuard scan results."""

from __future__ import annotations

import json

from asyncguard.scanner import ScanResult


def format_report(result: ScanResult, fmt: str = "text") -> str:
    """Format a ScanResult as 'text' or 'json'."""
    if fmt == "json":
        payload = {
            "files_scanned": result.files_scanned,
            "issue_count": len(result.findings),
            "findings": [f.to_dict() for f in result.findings],
            "errors": list(result.errors),
        }
        return json.dumps(payload, indent=2)

    if fmt != "text":
        raise ValueError(f"Unsupported output format: {fmt!r}")

    lines: list[str] = []
    for f in result.findings:
        lines.append(f"{f.path}:{f.line}:{f.col}: [{f.rule}] {f.message}")

    for err in result.errors:
        lines.append(f"ERROR: {err}")

    if result.findings:
        lines.append(
            f"Found {len(result.findings)} issue(s) in {result.files_scanned} file(s)."
        )
    else:
        lines.append(
            f"No asyncio issues found ({result.files_scanned} file(s) scanned)."
        )
    return "\n".join(lines)
