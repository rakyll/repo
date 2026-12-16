"""Output formatters (text and JSON) for PlanCheck."""

from __future__ import annotations

import json
from typing import Any

from plancheck.models import Defect


def format_coordinates(coords: dict[str, float]) -> str:
    """Format a coordinates dictionary into a compact human-readable string."""
    parts = [f"x={coords.get('x', 0):.2f}", f"y={coords.get('y', 0):.2f}"]
    if "width" in coords and "height" in coords:
        parts.append(f"w={coords['width']:.2f}")
        parts.append(f"h={coords['height']:.2f}")
    if "clearance" in coords:
        parts.append(f"clearance={coords['clearance']:.2f}")
    return ", ".join(parts)


def format_text(defects: list[Defect], source: str) -> str:
    """Format lint results as human-readable text."""
    if not defects:
        return f"OK: {source} — 0 spatial defects found."

    lines = [f"FAIL: {source} — {len(defects)} spatial defect(s) found:"]
    for defect in defects:
        elements = ", ".join(defect.element_ids)
        coords = format_coordinates(defect.coordinates)
        lines.append(
            f"  [{defect.rule_id}] ({defect.severity}) elements=[{elements}] "
            f"coords=({coords}): {defect.message}"
        )
    return "\n".join(lines)


def format_json(defects: list[Defect], source: str, *, error: str | None = None) -> str:
    """Format lint results (or input error) as JSON."""
    payload: dict[str, Any] = {
        "source": source,
        "status": "error" if error else ("fail" if defects else "pass"),
        "defect_count": len(defects),
        "defects": [d.to_dict() for d in defects],
    }
    if error is not None:
        payload["error"] = error
    return json.dumps(payload, indent=2)
