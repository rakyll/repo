"""Compact readiness report formatting and exit code evaluation."""

from __future__ import annotations

import json
from typing import Any

from .probes import ProbeResult


def summarize_results(results: list[ProbeResult], strict: bool = False) -> dict[str, Any]:
    counts = {"pass": 0, "warn": 0, "fail": 0}
    for res in results:
        counts[res.status] = counts.get(res.status, 0) + 1

    ready = counts["fail"] == 0 and (not strict or counts["warn"] == 0)
    return {
        "ready": ready,
        "strict": strict,
        "counts": counts,
        "total": len(results),
    }


def format_json_report(profile_name: str, results: list[ProbeResult], strict: bool = False) -> str:
    summary = summarize_results(results, strict=strict)
    payload = {
        "profile": profile_name,
        **summary,
        "checks": [r.to_dict() for r in results],
    }
    return json.dumps(payload, indent=2)


def format_text_report(profile_name: str, results: list[ProbeResult], strict: bool = False) -> str:
    summary = summarize_results(results, strict=strict)
    status_label = "READY" if summary["ready"] else "NOT READY"
    counts = summary["counts"]
    lines = [
        f"EnvProbe [{profile_name}] -> {status_label}"
        f" (pass={counts['pass']}, warn={counts['warn']}, fail={counts['fail']})",
    ]
    for res in results:
        tag = res.status.upper().ljust(4)
        lines.append(f"  [{tag}] {res.category}:{res.name} - {res.detail}")
    return "\n".join(lines)
