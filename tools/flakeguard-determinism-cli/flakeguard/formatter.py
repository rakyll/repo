"""Output formatters for FlakeGuard scan results."""

import json

from flakeguard.models import ScanResult


def format_text(result: ScanResult) -> str:
    """Format scan results as human-readable text."""
    lines = []
    for finding in result.findings:
        lines.append(
            f"{finding.file}:{finding.line}:{finding.col}: "
            f"[{finding.severity.upper()}] {finding.rule_id} {finding.message}"
        )

    for err in result.errors:
        lines.append(f"ERROR: {err}")

    summary = (
        f"Scanned {result.files_scanned} file(s): "
        f"{len(result.findings)} hazard(s) found."
    )
    lines.append(summary)
    return "\n".join(lines)


def format_json(result: ScanResult) -> str:
    """Format scan results as indented JSON."""
    return json.dumps(result.to_dict(), indent=2)
