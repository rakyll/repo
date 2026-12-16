"""SVG heat-overlay renderer for PlanLoad reports."""

from __future__ import annotations

from html import escape

from planload.calculator import polygon_centroid
from planload.models import FloorplanSpec, PlanLoadReport, RoomResult


def _lerp_color(c1: tuple[int, int, int], c2: tuple[int, int, int], t: float) -> str:
    t = max(0.0, min(1.0, t))
    r = int(round(c1[0] + (c2[0] - c1[0]) * t))
    g = int(round(c1[1] + (c2[1] - c1[1]) * t))
    b = int(round(c1[2] + (c2[2] - c1[2]) * t))
    return f"#{r:02x}{g:02x}{b:02x}"


def _heat_color(t: float, metric: str) -> str:
    t = max(0.0, min(1.0, t))
    if metric == "wfr":
        low = (239, 68, 68)     # red
        mid = (245, 158, 11)    # amber
        high = (34, 197, 94)    # green
    else:
        low = (59, 130, 246)    # blue
        mid = (245, 158, 11)    # amber
        high = (239, 68, 68)    # red
    if t < 0.5:
        return _lerp_color(low, mid, t * 2.0)
    return _lerp_color(mid, high, (t - 0.5) * 2.0)


def _metric_value(room: RoomResult, metric: str) -> float:
    if metric == "heating":
        return room.heating_load_btuh
    if metric == "peak":
        return room.peak_load_btuh
    if metric == "wfr":
        return room.wfr * 100.0
    return room.cooling_load_btuh


def _metric_label(metric: str) -> tuple[str, str]:
    if metric == "heating":
        return "Heating Load", "BTU/h"
    if metric == "peak":
        return "Peak HVAC Load", "BTU/h"
    if metric == "wfr":
        return "Window-to-Floor Ratio", "%"
    return "Cooling Load", "BTU/h"


def render_svg_overlay(
    spec: FloorplanSpec,
    report: PlanLoadReport,
    *,
    heat_metric: str = "cooling",
    width: int = 900,
) -> str:
    """Render an SVG floorplan with heat-overlay colors, labels, legend, and under-lit markers."""
    all_x = [p.x for r in spec.rooms for p in r.points]
    all_y = [p.y for r in spec.rooms for p in r.points]
    for w in spec.walls:
        all_x.extend((w.start.x, w.end.x))
        all_y.extend((w.start.y, w.end.y))
    for win in spec.windows:
        all_x.append(win.x)
        all_y.append(win.y)

    min_x, max_x = min(all_x), max(all_x)
    min_y, max_y = min(all_y), max(all_y)
    span_x = max(max_x - min_x, 1e-6)
    span_y = max(max_y - min_y, 1e-6)

    margin_x = 50
    header_h = 70
    legend_h = 85
    draw_w = width - 2 * margin_x
    scale_px = draw_w / span_x
    draw_h = max(220, int(round(span_y * scale_px)))
    total_h = header_h + draw_h + legend_h

    def sx(x: float) -> float:
        return margin_x + (x - min_x) * scale_px

    def sy(y: float) -> float:
        return header_h + (y - min_y) * scale_px

    values = [_metric_value(r, heat_metric) for r in report.rooms]
    v_min = min(values)
    v_max = max(values)
    v_span = v_max - v_min

    metric_title, metric_unit = _metric_label(heat_metric)
    grad_start = _heat_color(0.0, heat_metric)
    grad_mid = _heat_color(0.5, heat_metric)
    grad_end = _heat_color(1.0, heat_metric)

    room_result_map = {r.room_id: r for r in report.rooms}

    lines: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{total_h}" '
        f'viewBox="0 0 {width} {total_h}" font-family="system-ui, -apple-system, sans-serif">',
        "  <defs>",
        '    <linearGradient id="heat-scale" x1="0%" y1="0%" x2="100%" y2="0%">',
        f'      <stop offset="0%" stop-color="{grad_start}" />',
        f'      <stop offset="50%" stop-color="{grad_mid}" />',
        f'      <stop offset="100%" stop-color="{grad_end}" />',
        "    </linearGradient>",
        "  </defs>",
        f'  <rect x="0" y="0" width="{width}" height="{total_h}" fill="#f8fafc" />',
        # Header
        f'  <text x="{margin_x}" y="30" font-size="20" font-weight="700" fill="#0f172a">'
        f"{escape(report.plan_name)} — {escape(metric_title)} Heat Overlay</text>",
        f'  <text x="{margin_x}" y="52" font-size="12" fill="#475569">'
        f"Area: {report.total_floor_area_m2:.1f} m² | Overall WFR: {report.overall_wfr * 100:.1f}% "
        f"(min {report.min_wfr * 100:.1f}%) | Under-lit rooms: {len(report.under_lit_room_ids)} | "
        f"Cooling: {report.total_cooling_load_btuh:,.0f} BTU/h | Heating: {report.total_heating_load_btuh:,.0f} BTU/h</text>",
    ]

    # North compass arrow in top-right
    cx_n, cy_n = width - 48, 38
    lines.append(
        f'  <g transform="translate({cx_n},{cy_n}) rotate({report.north_angle:.1f})">'
        '<circle cx="0" cy="0" r="18" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.5" />'
        '<polygon points="0,-13 5,4 0,0 -5,4" fill="#dc2626" />'
        '<text x="0" y="13" text-anchor="middle" font-size="9" font-weight="700" fill="#334155">N</text>'
        "</g>"
    )

    # Rooms
    for room in spec.rooms:
        res = room_result_map[room.id]
        val = _metric_value(res, heat_metric)
        norm = 0.5 if v_span <= 1e-9 else (val - v_min) / v_span
        fill_color = _heat_color(norm, heat_metric)
        pts_str = " ".join(f"{sx(p.x):.1f},{sy(p.y):.1f}" for p in room.points)

        stroke_color = "#b91c1c" if res.is_under_lit else "#1e293b"
        stroke_width = "3" if res.is_under_lit else "1.8"
        dash_attr = ' stroke-dasharray="7,4"' if res.is_under_lit else ""

        lines.append(
            f'  <polygon points="{pts_str}" fill="{fill_color}" fill-opacity="0.62" '
            f'stroke="{stroke_color}" stroke-width="{stroke_width}"{dash_attr} '
            f'data-room-id="{escape(res.room_id)}" data-under-lit="{str(res.is_under_lit).lower()}" />'
        )

    # Walls
    for wall in spec.walls:
        w_stroke = "#0f172a" if wall.is_exterior else "#64748b"
        w_width = "3.2" if wall.is_exterior else "1.8"
        lines.append(
            f'  <line x1="{sx(wall.start.x):.1f}" y1="{sy(wall.start.y):.1f}" '
            f'x2="{sx(wall.end.x):.1f}" y2="{sy(wall.end.y):.1f}" '
            f'stroke="{w_stroke}" stroke-width="{w_width}" stroke-linecap="round" />'
        )

    # Windows
    for win in spec.windows:
        wx = sx(win.x)
        wy = sy(win.y)
        r_px = max(5.0, min(14.0, (win.width * scale_px) * 0.25))
        lines.append(
            f'  <rect x="{wx - r_px:.1f}" y="{wy - r_px:.1f}" width="{2 * r_px:.1f}" height="{2 * r_px:.1f}" '
            f'rx="2" fill="#38bdf8" stroke="#0369a1" stroke-width="1.5" data-window-id="{escape(win.id)}" />'
        )

    # Room labels and under-lit markers
    for room in spec.rooms:
        res = room_result_map[room.id]
        c = polygon_centroid(room.points)
        lx, ly = sx(c.x), sy(c.y)
        lines.append(
            f'  <text x="{lx:.1f}" y="{ly - 12:.1f}" text-anchor="middle" '
            f'font-size="13" font-weight="700" fill="#0f172a">{escape(res.name)}</text>'
        )
        lines.append(
            f'  <text x="{lx:.1f}" y="{ly + 4:.1f}" text-anchor="middle" '
            f'font-size="11" fill="#1e293b">{res.floor_area_m2:.1f} m² | WFR {res.wfr * 100:.1f}%</text>'
        )
        lines.append(
            f'  <text x="{lx:.1f}" y="{ly + 19:.1f}" text-anchor="middle" '
            f'font-size="11" fill="#1e293b">Cool {res.cooling_load_btuh:,.0f} | Heat {res.heating_load_btuh:,.0f} BTU/h</text>'
        )
        if res.is_under_lit:
            lines.append(
                f'  <rect x="{lx - 42:.1f}" y="{ly + 25:.1f}" width="84" height="16" rx="3" fill="#b91c1c" />'
            )
            lines.append(
                f'  <text x="{lx:.1f}" y="{ly + 36:.1f}" text-anchor="middle" '
                f'font-size="10" font-weight="700" fill="#ffffff">! UNDER-LIT</text>'
            )

    # Legend
    leg_y = header_h + draw_h + 24
    bar_w = 240
    lines.extend(
        [
            f'  <text x="{margin_x}" y="{leg_y}" font-size="12" font-weight="600" fill="#334155">'
            f"Scale ({escape(metric_title)}):</text>",
            f'  <rect x="{margin_x}" y="{leg_y + 8}" width="{bar_w}" height="14" rx="3" '
            f'fill="url(#heat-scale)" stroke="#94a3b8" stroke-width="1" />',
            f'  <text x="{margin_x}" y="{leg_y + 36}" font-size="11" fill="#475569">'
            f"{v_min:,.1f} {escape(metric_unit)}</text>",
            f'  <text x="{margin_x + bar_w}" y="{leg_y + 36}" text-anchor="end" font-size="11" fill="#475569">'
            f"{v_max:,.1f} {escape(metric_unit)}</text>",
            # Under-lit legend item
            f'  <rect x="{margin_x + bar_w + 40}" y="{leg_y + 7}" width="20" height="16" rx="2" '
            f'fill="none" stroke="#b91c1c" stroke-width="2.5" stroke-dasharray="4,2" />',
            f'  <text x="{margin_x + bar_w + 68}" y="{leg_y + 19}" font-size="11" fill="#334155">'
            f"Under-lit room (WFR &lt; {report.min_wfr * 100:.1f}%)</text>",
            # Window legend item
            f'  <rect x="{margin_x + bar_w + 275}" y="{leg_y + 9}" width="12" height="12" rx="2" '
            f'fill="#38bdf8" stroke="#0369a1" stroke-width="1.5" />',
            f'  <text x="{margin_x + bar_w + 295}" y="{leg_y + 19}" font-size="11" fill="#334155">Window</text>',
            "</svg>",
        ]
    )
    return "\n".join(lines)
