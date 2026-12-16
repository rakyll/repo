"""Clean dimensioned 2D SVG renderer for FloorPlan models."""

from __future__ import annotations

from xml.sax.saxutils import escape

from .geometry import bounding_box, compute_area_report, fixture_segment
from .models import Door, FloorPlan, Furniture, Room, Wall, Window


def _fmt(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".") if "." in f"{value:.2f}" else f"{value:.2f}"


def _fmt_dim(value: float, units: str) -> str:
    return f"{value:.2f} {units}"


def render_svg(
    plan: FloorPlan,
    *,
    pixels_per_unit: float = 60.0,
    padding: float = 64.0,
    show_dimensions: bool = True,
) -> str:
    """Render a FloorPlan as a dimensioned 2D SVG document."""
    if pixels_per_unit <= 0:
        raise ValueError("pixels_per_unit must be positive")

    min_x, min_y, max_x, max_y = bounding_box(plan)
    span_x = max(max_x - min_x, 1.0)
    span_y = max(max_y - min_y, 1.0)

    header_h = 44.0
    svg_w = span_x * pixels_per_unit + padding * 2
    svg_h = span_y * pixels_per_unit + padding * 2 + header_h

    def tx(x: float) -> float:
        return padding + (x - min_x) * pixels_per_unit

    def ty(y: float) -> float:
        return padding + header_h + (y - min_y) * pixels_per_unit

    report = compute_area_report(plan)
    lines: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{svg_w:.1f}" height="{svg_h:.1f}" '
            f'viewBox="0 0 {svg_w:.1f} {svg_h:.1f}">'
        ),
        "  <defs>",
        "    <style>",
        "      .title { font: 700 18px system-ui, -apple-system, sans-serif; fill: #0f172a; }",
        "      .subtitle { font: 400 12px system-ui, -apple-system, sans-serif; fill: #475569; }",
        "      .room-label { font: 600 13px system-ui, -apple-system, sans-serif; fill: #0f172a; text-anchor: middle; }",
        "      .room-area { font: 400 11px system-ui, -apple-system, sans-serif; fill: #334155; text-anchor: middle; }",
        "      .furn-label { font: 500 10px system-ui, -apple-system, sans-serif; fill: #1e293b; text-anchor: middle; }",
        "      .dim-text { font: 500 11px monospace; fill: #0369a1; text-anchor: middle; }",
        "      .dim-line { stroke: #0284c7; stroke-width: 1; }",
        "    </style>",
        "  </defs>",
        f'  <rect x="0" y="0" width="{svg_w:.1f}" height="{svg_h:.1f}" fill="#ffffff" />',
        f'  <text x="{padding:.1f}" y="28" class="title">{escape(plan.title)}</text>',
        (
            f'  <text x="{padding:.1f}" y="46" class="subtitle">'
            f'Total Area: {report["total_area"]:.2f} {escape(plan.units)}² | '
            f'Total Wall Length: {report["total_wall_length"]:.2f} {escape(plan.units)}'
            f"</text>"
        ),
    ]

    # Rooms layer
    lines.append('  <g id="rooms">')
    for room in plan.rooms:
        lines.extend(_render_room(room, tx, ty, pixels_per_unit, plan.units))
    lines.append("  </g>")

    # Furniture layer
    lines.append('  <g id="furniture">')
    for item in plan.furniture:
        lines.extend(_render_furniture(item, tx, ty, pixels_per_unit))
    lines.append("  </g>")

    # Walls layer
    lines.append('  <g id="walls">')
    for wall in plan.walls:
        lines.extend(_render_wall(wall, tx, ty, pixels_per_unit))
    lines.append("  </g>")

    # Windows layer
    lines.append('  <g id="windows">')
    for win in plan.windows:
        lines.extend(_render_window(win, tx, ty, pixels_per_unit))
    lines.append("  </g>")

    # Doors layer
    lines.append('  <g id="doors">')
    for door in plan.doors:
        lines.extend(_render_door(door, tx, ty, pixels_per_unit))
    lines.append("  </g>")

    # Dimensions layer
    if show_dimensions and (plan.rooms or plan.walls):
        lines.append('  <g id="dimensions">')
        x0 = tx(min_x)
        x1 = tx(max_x)
        y0 = ty(min_y)
        y1 = ty(max_y)
        top_y = y0 - 18.0
        left_x = x0 - 18.0
        # Top overall width dimension
        lines.append(f'    <line x1="{x0:.1f}" y1="{top_y:.1f}" x2="{x1:.1f}" y2="{top_y:.1f}" class="dim-line" />')
        lines.append(f'    <line x1="{x0:.1f}" y1="{top_y - 4:.1f}" x2="{x0:.1f}" y2="{top_y + 4:.1f}" class="dim-line" />')
        lines.append(f'    <line x1="{x1:.1f}" y1="{top_y - 4:.1f}" x2="{x1:.1f}" y2="{top_y + 4:.1f}" class="dim-line" />')
        lines.append(
            f'    <text x="{(x0 + x1) / 2:.1f}" y="{top_y - 5:.1f}" class="dim-text">'
            f"{escape(_fmt_dim(max_x - min_x, plan.units))}</text>"
        )
        # Left overall height dimension
        lines.append(f'    <line x1="{left_x:.1f}" y1="{y0:.1f}" x2="{left_x:.1f}" y2="{y1:.1f}" class="dim-line" />')
        lines.append(f'    <line x1="{left_x - 4:.1f}" y1="{y0:.1f}" x2="{left_x + 4:.1f}" y2="{y0:.1f}" class="dim-line" />')
        lines.append(f'    <line x1="{left_x - 4:.1f}" y1="{y1:.1f}" x2="{left_x + 4:.1f}" y2="{y1:.1f}" class="dim-line" />')
        mid_y = (y0 + y1) / 2
        lines.append(
            f'    <text x="{left_x - 6:.1f}" y="{mid_y:.1f}" class="dim-text" '
            f'transform="rotate(-90 {left_x - 6:.1f} {mid_y:.1f})">'
            f"{escape(_fmt_dim(max_y - min_y, plan.units))}</text>"
        )
        lines.append("  </g>")

    lines.append("</svg>")
    return "\n".join(lines) + "\n"


def _render_room(room: Room, tx, ty, ppu: float, units: str) -> list[str]:
    rx = tx(room.x)
    ry = ty(room.y)
    rw = room.width * ppu
    rh = room.height * ppu
    cx = rx + rw / 2
    cy = ry + rh / 2
    label = room.label if room.label is not None else room.name
    return [
        (
            f'    <rect id="room-{escape(room.id)}" x="{rx:.1f}" y="{ry:.1f}" '
            f'width="{rw:.1f}" height="{rh:.1f}" fill="{escape(room.color)}" '
            f'stroke="#94a3b8" stroke-width="1" />'
        ),
        f'    <text x="{cx:.1f}" y="{cy - 4:.1f}" class="room-label">{escape(label)}</text>',
        (
            f'    <text x="{cx:.1f}" y="{cy + 12:.1f}" class="room-area">'
            f"{room.area:.2f} {escape(units)}² ({_fmt(room.width)}×{_fmt(room.height)})</text>"
        ),
    ]


def _render_wall(wall: Wall, tx, ty, ppu: float) -> list[str]:
    x1, y1 = tx(wall.x1), ty(wall.y1)
    x2, y2 = tx(wall.x2), ty(wall.y2)
    stroke_w = max(2.0, wall.thickness * ppu)
    color = "#0f172a" if wall.kind == "exterior" else "#334155"
    return [
        (
            f'    <line id="wall-{escape(wall.id)}" x1="{x1:.1f}" y1="{y1:.1f}" '
            f'x2="{x2:.1f}" y2="{y2:.1f}" stroke="{color}" '
            f'stroke-width="{stroke_w:.1f}" stroke-linecap="square" />'
        )
    ]


def _render_door(door: Door, tx, ty, ppu: float) -> list[str]:
    dx1, dy1, dx2, dy2 = fixture_segment(door)
    x1, y1 = tx(dx1), ty(dy1)
    x2, y2 = tx(dx2), ty(dy2)
    w_px = door.width * ppu
    sign = 1.0 if door.swing == "inward" else -1.0

    if door.orientation == "vertical":
        leaf_x = x1 + sign * w_px
        leaf_y = y1
        sweep = 1 if sign > 0 else 0
        arc = f"M {x1:.1f} {y2:.1f} A {w_px:.1f} {w_px:.1f} 0 0 {sweep} {leaf_x:.1f} {leaf_y:.1f}"
    else:
        leaf_x = x1
        leaf_y = y1 + sign * w_px
        sweep = 0 if sign > 0 else 1
        arc = f"M {x2:.1f} {y1:.1f} A {w_px:.1f} {w_px:.1f} 0 0 {sweep} {leaf_x:.1f} {leaf_y:.1f}"

    return [
        f'    <g id="door-{escape(door.id)}">',
        f'      <line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="#ffffff" stroke-width="5" />',
        f'      <line x1="{x1:.1f}" y1="{y1:.1f}" x2="{leaf_x:.1f}" y2="{leaf_y:.1f}" stroke="#b45309" stroke-width="2" />',
        f'      <path d="{arc}" fill="none" stroke="#d97706" stroke-width="1" stroke-dasharray="4 3" />',
        "    </g>",
    ]


def _render_window(win: Window, tx, ty, ppu: float) -> list[str]:
    wx1, wy1, wx2, wy2 = fixture_segment(win)
    x1, y1 = tx(wx1), ty(wy1)
    x2, y2 = tx(wx2), ty(wy2)
    return [
        f'    <g id="window-{escape(win.id)}">',
        f'      <line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="#e0f2fe" stroke-width="6" />',
        f'      <line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="#0284c7" stroke-width="2" />',
        "    </g>",
    ]


def _render_furniture(item: Furniture, tx, ty, ppu: float) -> list[str]:
    fx = tx(item.x)
    fy = ty(item.y)
    fw = item.width * ppu
    fh = item.height * ppu
    cx = fx + fw / 2
    cy = fy + fh / 2
    transform = f' transform="rotate({item.rotation:.1f} {cx:.1f} {cy:.1f})"' if item.rotation else ""
    return [
        f'    <g id="furniture-{escape(item.id)}"{transform}>',
        (
            f'      <rect x="{fx:.1f}" y="{fy:.1f}" width="{fw:.1f}" height="{fh:.1f}" '
            f'rx="2" fill="{escape(item.color)}" stroke="#64748b" stroke-width="1" />'
        ),
        f'      <text x="{cx:.1f}" y="{cy + 3:.1f}" class="furn-label">{escape(item.name)}</text>',
        "    </g>",
    ]
