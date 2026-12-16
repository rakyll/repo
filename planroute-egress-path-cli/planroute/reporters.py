"""JSON, human-readable text, and annotated SVG route overlay reporters."""

from __future__ import annotations

import json
from xml.sax.saxutils import escape

from .models import AnalysisReport, FloorPlan


def format_json_report(report: AnalysisReport, *, indent: int = 2) -> str:
    """Serialize an AnalysisReport as formatted JSON."""
    return json.dumps(report.to_dict(), indent=indent)


def format_text_report(report: AnalysisReport) -> str:
    """Render a human-readable text report for terminal output."""
    summary = report.summary()
    status = "PASS" if summary["passed"] else "FAIL"
    lines: list[str] = [
        f"PlanRoute Egress & ADA Report: {report.title}",
        f"Status: {status} | Source units: {report.source_units} (normalized to m)",
        (
            f"Rooms: {summary['room_count']} | Exits: {summary['exit_count']} | "
            f"Reachable: {summary['reachable_rooms']}/{summary['room_count']} | "
            f"Findings: {summary['finding_count']}"
        ),
    ]
    if summary["max_egress_distance_m"] is not None:
        lines.append(
            f"Max egress distance: {summary['max_egress_distance_m']:.2f} m "
            f"({summary['max_egress_distance_mm']:.0f} mm)"
        )
    lines.append("")
    lines.append("Egress Paths:")
    if not report.egress_paths:
        lines.append("  (none)")
    else:
        for ep in report.egress_paths:
            kind = "corridor" if ep.is_corridor else "room"
            if ep.reachable and ep.distance_m is not None:
                lines.append(
                    f"  - {ep.room_name} [{ep.room_id}, {kind}] -> exit '{ep.exit_id}': "
                    f"{ep.distance_m:.2f} m ({ep.distance_m * 1000:.0f} mm)"
                )
            else:
                lines.append(
                    f"  - {ep.room_name} [{ep.room_id}, {kind}] -> UNREACHABLE"
                )

    lines.append("")
    lines.append("Findings:")
    if not report.findings:
        lines.append("  No compliance issues found.")
    else:
        for f in report.findings:
            lines.append(
                f"  - [{f.severity.upper()}] {f.code} ({f.target_type}:{f.target_id}): {f.message}"
            )
    return "\n".join(lines)


def render_svg_overlay(plan: FloorPlan, report: AnalysisReport) -> str:
    """Render an annotated SVG floorplan with egress routes, exits, and flagged issues."""
    min_x, min_y, max_x, max_y = plan.bounds()
    span_x = max(max_x - min_x, 1.0)
    span_y = max(max_y - min_y, 1.0)

    target_width = 860.0
    px_per_m = min(max(target_width / span_x, 25.0), 120.0)
    pad_left = 40.0
    pad_top = 64.0
    pad_right = 40.0
    pad_bottom = 90.0

    svg_w = span_x * px_per_m + pad_left + pad_right
    svg_h = span_y * px_per_m + pad_top + pad_bottom

    def tx(x: float) -> float:
        return pad_left + (x - min_x) * px_per_m

    def ty(y: float) -> float:
        return pad_top + (y - min_y) * px_per_m

    unreachable_ids = {ep.room_id for ep in report.egress_paths if not ep.reachable}
    narrow_door_ids = {f.target_id for f in report.findings if f.code == "NARROW_DOOR"}
    dead_end_ids = {f.target_id for f in report.findings if f.code == "DEAD_END_CORRIDOR"}
    narrow_corridor_ids = {f.target_id for f in report.findings if f.code == "NARROW_CORRIDOR"}
    tc_by_room = {tc.room_id: tc for tc in report.turning_circles}
    exit_set = set(report.exits)

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{svg_w:.1f}" height="{svg_h:.1f}" '
        f'viewBox="0 0 {svg_w:.1f} {svg_h:.1f}" font-family="system-ui, -apple-system, sans-serif">',
        "<defs>",
        '<marker id="egress-arrow" viewBox="0 0 10 10" refX="8" refY="5" '
        'markerWidth="6" markerHeight="6" orient="auto-start-reverse">',
        '<path d="M 0 1 L 10 5 L 0 9 z" fill="#0284c7" />',
        "</marker>",
        "</defs>",
        f'<rect x="0" y="0" width="{svg_w:.1f}" height="{svg_h:.1f}" fill="#ffffff" />',
    ]

    summary = report.summary()
    status_text = "PASS" if summary["passed"] else f"FAIL ({summary['finding_count']} issues)"
    status_color = "#15803d" if summary["passed"] else "#b91c1c"
    parts.append(
        f'<text x="{pad_left:.1f}" y="28" font-size="16" font-weight="700" fill="#0f172a">'
        f"{escape(plan.title)} — Egress &amp; ADA Overlay</text>"
    )
    parts.append(
        f'<text x="{pad_left:.1f}" y="46" font-size="12" font-weight="600" fill="{status_color}">'
        f"Status: {escape(status_text)} | Rooms: {summary['room_count']} | Exits: {summary['exit_count']}</text>"
    )

    # Rooms & corridors
    for room in plan.rooms:
        rx, ry = tx(room.x), ty(room.y)
        rw, rh = room.width * px_per_m, room.height * px_per_m
        fill = room.color
        stroke = "#64748b"
        stroke_w = 1.2
        if room.id in unreachable_ids:
            fill = "#fee2e2"
            stroke = "#dc2626"
            stroke_w = 2.0
        elif room.id in dead_end_ids or room.id in narrow_corridor_ids:
            fill = "#ffedd5"
            stroke = "#ea580c"
            stroke_w = 2.0
        elif room.is_corridor:
            fill = "#fef9c3"

        parts.append(
            f'<rect x="{rx:.2f}" y="{ry:.2f}" width="{rw:.2f}" height="{rh:.2f}" '
            f'fill="{escape(fill)}" stroke="{stroke}" stroke-width="{stroke_w}" />'
        )
        cx, cy = tx(room.center[0]), ty(room.center[1])
        parts.append(
            f'<text x="{cx:.2f}" y="{cy - 4:.2f}" text-anchor="middle" '
            f'font-size="11" font-weight="600" fill="#1e293b">{escape(room.name)}</text>'
        )

    # Furniture
    for furn in plan.furniture:
        fx, fy = tx(furn.x), ty(furn.y)
        fw, fh = furn.width * px_per_m, furn.height * px_per_m
        parts.append(
            f'<rect x="{fx:.2f}" y="{fy:.2f}" width="{fw:.2f}" height="{fh:.2f}" '
            f'fill="{escape(furn.color)}" stroke="#475569" stroke-width="1" opacity="0.85" />'
        )

    # Wheelchair turning circles
    for room in plan.rooms:
        tc = tc_by_room.get(room.id)
        if tc is None:
            continue
        r_px = (tc.diameter_m / 2.0) * px_per_m
        if tc.passes and tc.center is not None:
            cx, cy = tx(tc.center[0]), ty(tc.center[1])
            parts.append(
                f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{r_px:.2f}" '
                f'fill="none" stroke="#16a34a" stroke-width="1.2" stroke-dasharray="4,3" opacity="0.7" />'
            )
        else:
            cx, cy = tx(room.center[0]), ty(room.center[1])
            parts.append(
                f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{min(r_px, 14.0):.2f}" '
                f'fill="none" stroke="#dc2626" stroke-width="1.5" stroke-dasharray="3,2" />'
            )

    # Walls
    for wall in plan.walls:
        wx1, wy1 = tx(wall.x1), ty(wall.y1)
        wx2, wy2 = tx(wall.x2), ty(wall.y2)
        sw = max(wall.thickness * px_per_m, 2.0)
        color = "#0f172a" if wall.kind == "exterior" else "#334155"
        parts.append(
            f'<line x1="{wx1:.2f}" y1="{wy1:.2f}" x2="{wx2:.2f}" y2="{wy2:.2f}" '
            f'stroke="{color}" stroke-width="{sw:.2f}" stroke-linecap="square" />'
        )

    # Doors
    for door in plan.doors:
        dx1, dy1, dx2, dy2 = door.segment
        sx1, sy1 = tx(dx1), ty(dy1)
        sx2, sy2 = tx(dx2), ty(dy2)
        if door.id in narrow_door_ids:
            d_color = "#dc2626"
        elif door.is_exit or door.id in exit_set:
            d_color = "#16a34a"
        else:
            d_color = "#0284c7"
        parts.append(
            f'<line x1="{sx1:.2f}" y1="{sy1:.2f}" x2="{sx2:.2f}" y2="{sy2:.2f}" '
            f'stroke="{d_color}" stroke-width="4.5" stroke-linecap="round" />'
        )

    # Egress routes
    for ep in report.egress_paths:
        if not ep.reachable or len(ep.waypoints) < 2:
            continue
        pts = " ".join(f"{tx(x):.2f},{ty(y):.2f}" for x, y in ep.waypoints)
        parts.append(
            f'<polyline points="{pts}" fill="none" stroke="#0284c7" stroke-width="2.2" '
            f'stroke-dasharray="6,3" marker-end="url(#egress-arrow)" />'
        )
        if ep.distance_m is not None:
            mx, my = tx(ep.waypoints[0][0]), ty(ep.waypoints[0][1])
            parts.append(
                f'<text x="{mx:.2f}" y="{my + 11:.2f}" text-anchor="middle" '
                f'font-size="10" fill="#0369a1">{ep.distance_m:.2f}m</text>'
            )

    # Exit badges
    for nid, node in report.graph.nodes.items():
        if not node.is_exit:
            continue
        ex_x, ex_y = tx(node.x), ty(node.y)
        parts.append(
            f'<rect x="{ex_x - 16:.2f}" y="{ex_y - 9:.2f}" width="32" height="18" rx="4" '
            f'fill="#16a34a" stroke="#ffffff" stroke-width="1" />'
        )
        parts.append(
            f'<text x="{ex_x:.2f}" y="{ex_y + 4:.2f}" text-anchor="middle" '
            f'font-size="9" font-weight="700" fill="#ffffff">EXIT</text>'
        )

    # Issue markers
    for finding in report.findings:
        if finding.x is None or finding.y is None:
            continue
        fx, fy = tx(finding.x), ty(finding.y)
        parts.append(
            f'<circle cx="{fx + 10:.2f}" cy="{fy - 10:.2f}" r="7" fill="#dc2626" stroke="#ffffff" stroke-width="1" />'
        )
        parts.append(
            f'<text x="{fx + 10:.2f}" y="{fy - 6:.2f}" text-anchor="middle" '
            f'font-size="10" font-weight="700" fill="#ffffff">!</text>'
        )

    # Legend
    ly = svg_h - 46.0
    parts.append(
        f'<text x="{pad_left:.1f}" y="{ly:.1f}" font-size="11" fill="#334155">'
        "Legend: Blue dashed = shortest egress route | Green = EXIT / valid 1500mm circle | "
        "Red/Orange = flagged issue</text>"
    )
    parts.append("</svg>")
    return "\n".join(parts)
