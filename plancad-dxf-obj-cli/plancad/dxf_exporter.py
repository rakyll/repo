"""CAD-ready ASCII DXF exporter for PlanCAD."""

from __future__ import annotations

import math
from typing import Union

from .models import Door, Floorplan, Point2D, Wall, Window

_UNITS_TO_INSUNITS = {
    "in": 1,
    "inch": 1,
    "inches": 1,
    "ft": 2,
    "foot": 2,
    "feet": 2,
    "mm": 4,
    "cm": 5,
    "m": 6,
    "meter": 6,
    "meters": 6,
}

_LAYERS = [
    ("ROOMS", 3),    # Green
    ("WALLS", 7),    # White / Black
    ("DOORS", 1),    # Red
    ("WINDOWS", 5),  # Blue
    ("LABELS", 2),   # Yellow
]


def _fmt(val: float) -> str:
    return f"{val:.6f}"


def _dxf_pair(code: int, value: Union[str, int, float]) -> list[str]:
    if isinstance(value, float):
        return [str(code), _fmt(value)]
    return [str(code), str(value)]


def _lwpolyline(layer: str, points: list[Point2D], closed: bool = True) -> list[str]:
    lines: list[str] = []
    lines.extend(_dxf_pair(0, "LWPOLYLINE"))
    lines.extend(_dxf_pair(8, layer))
    lines.extend(_dxf_pair(90, len(points)))
    lines.extend(_dxf_pair(70, 1 if closed else 0))
    for pt in points:
        lines.extend(_dxf_pair(10, pt.x))
        lines.extend(_dxf_pair(20, pt.y))
    return lines


def _line(layer: str, p1: Point2D, p2: Point2D) -> list[str]:
    lines: list[str] = []
    lines.extend(_dxf_pair(0, "LINE"))
    lines.extend(_dxf_pair(8, layer))
    lines.extend(_dxf_pair(10, p1.x))
    lines.extend(_dxf_pair(20, p1.y))
    lines.extend(_dxf_pair(30, 0.0))
    lines.extend(_dxf_pair(11, p2.x))
    lines.extend(_dxf_pair(21, p2.y))
    lines.extend(_dxf_pair(31, 0.0))
    return lines


def _arc(layer: str, center: Point2D, radius: float, start_deg: float, end_deg: float) -> list[str]:
    lines: list[str] = []
    lines.extend(_dxf_pair(0, "ARC"))
    lines.extend(_dxf_pair(8, layer))
    lines.extend(_dxf_pair(10, center.x))
    lines.extend(_dxf_pair(20, center.y))
    lines.extend(_dxf_pair(30, 0.0))
    lines.extend(_dxf_pair(40, radius))
    lines.extend(_dxf_pair(50, start_deg % 360.0))
    lines.extend(_dxf_pair(51, end_deg % 360.0))
    return lines


def _text(layer: str, pos: Point2D, content: str, height: float = 0.25) -> list[str]:
    lines: list[str] = []
    lines.extend(_dxf_pair(0, "TEXT"))
    lines.extend(_dxf_pair(8, layer))
    lines.extend(_dxf_pair(10, pos.x))
    lines.extend(_dxf_pair(20, pos.y))
    lines.extend(_dxf_pair(30, 0.0))
    lines.extend(_dxf_pair(40, height))
    lines.extend(_dxf_pair(1, content))
    lines.extend(_dxf_pair(72, 1))
    lines.extend(_dxf_pair(73, 2))
    lines.extend(_dxf_pair(11, pos.x))
    lines.extend(_dxf_pair(21, pos.y))
    lines.extend(_dxf_pair(31, 0.0))
    return lines


def _wall_rect(wall: Wall, start_offset: float, end_offset: float) -> list[Point2D]:
    p_start = wall.point_at(start_offset)
    p_end = wall.point_at(end_offset)
    nx, ny = wall.normal
    half_t = wall.thickness * 0.5
    return [
        Point2D(p_start.x - nx * half_t, p_start.y - ny * half_t),
        Point2D(p_end.x - nx * half_t, p_end.y - ny * half_t),
        Point2D(p_end.x + nx * half_t, p_end.y + ny * half_t),
        Point2D(p_start.x + nx * half_t, p_start.y + ny * half_t),
    ]


def _solid_wall_spans(wall: Wall, openings: list[Union[Door, Window]]) -> list[tuple[float, float]]:
    if not openings:
        return [(0.0, wall.length)]
    sorted_ops = sorted(openings, key=lambda o: o.offset or 0.0)
    spans: list[tuple[float, float]] = []
    cursor = 0.0
    for op in sorted_ops:
        op_start = op.offset or 0.0
        op_end = op_start + op.width
        if op_start - cursor > 1e-6:
            spans.append((cursor, op_start))
        cursor = max(cursor, op_end)
    if wall.length - cursor > 1e-6:
        spans.append((cursor, wall.length))
    return spans


def export_dxf_with_stats(floorplan: Floorplan) -> tuple[str, dict[str, int]]:
    """Export a Floorplan to ASCII DXF and return (dxf_content, entity_counts)."""
    out: list[str] = []
    counts = {
        "LWPOLYLINE": 0,
        "LINE": 0,
        "ARC": 0,
        "TEXT": 0,
        "total": 0,
    }

    insunits = _UNITS_TO_INSUNITS.get(floorplan.units.lower().strip(), 6)

    # HEADER section
    out.extend(_dxf_pair(0, "SECTION"))
    out.extend(_dxf_pair(2, "HEADER"))
    out.extend(_dxf_pair(9, "$ACADVER"))
    out.extend(_dxf_pair(1, "AC1015"))
    out.extend(_dxf_pair(9, "$INSUNITS"))
    out.extend(_dxf_pair(70, insunits))
    out.extend(_dxf_pair(0, "ENDSEC"))

    # TABLES section
    out.extend(_dxf_pair(0, "SECTION"))
    out.extend(_dxf_pair(2, "TABLES"))

    # LTYPE table
    out.extend(_dxf_pair(0, "TABLE"))
    out.extend(_dxf_pair(2, "LTYPE"))
    out.extend(_dxf_pair(70, 1))
    out.extend(_dxf_pair(0, "LTYPE"))
    out.extend(_dxf_pair(2, "CONTINUOUS"))
    out.extend(_dxf_pair(70, 0))
    out.extend(_dxf_pair(3, "Solid line"))
    out.extend(_dxf_pair(72, 65))
    out.extend(_dxf_pair(73, 0))
    out.extend(_dxf_pair(40, 0.0))
    out.extend(_dxf_pair(0, "ENDTAB"))

    # LAYER table
    out.extend(_dxf_pair(0, "TABLE"))
    out.extend(_dxf_pair(2, "LAYER"))
    out.extend(_dxf_pair(70, len(_LAYERS)))
    for layer_name, color in _LAYERS:
        out.extend(_dxf_pair(0, "LAYER"))
        out.extend(_dxf_pair(2, layer_name))
        out.extend(_dxf_pair(70, 0))
        out.extend(_dxf_pair(62, color))
        out.extend(_dxf_pair(6, "CONTINUOUS"))
    out.extend(_dxf_pair(0, "ENDTAB"))
    out.extend(_dxf_pair(0, "ENDSEC"))

    # ENTITIES section
    out.extend(_dxf_pair(0, "SECTION"))
    out.extend(_dxf_pair(2, "ENTITIES"))

    # Rooms & Labels
    for room in floorplan.rooms:
        out.extend(_lwpolyline("ROOMS", room.points, closed=True))
        counts["LWPOLYLINE"] += 1
        label = room.name or room.id
        out.extend(_text("LABELS", room.centroid, label))
        counts["TEXT"] += 1

    # Group openings by wall
    openings_by_wall: dict[str, list[Union[Door, Window]]] = {}
    for door in floorplan.doors:
        openings_by_wall.setdefault(door.wall_id, []).append(door)
    for window in floorplan.windows:
        openings_by_wall.setdefault(window.wall_id, []).append(window)

    wall_map = {w.id: w for w in floorplan.walls}

    # Walls (segmented around openings)
    for wall in floorplan.walls:
        spans = _solid_wall_spans(wall, openings_by_wall.get(wall.id, []))
        for s_off, e_off in spans:
            rect = _wall_rect(wall, s_off, e_off)
            out.extend(_lwpolyline("WALLS", rect, closed=True))
            counts["LWPOLYLINE"] += 1

    # Doors
    for door in floorplan.doors:
        wall = wall_map[door.wall_id]
        off = door.offset or 0.0
        nx, ny = wall.normal
        dx, dy = wall.direction
        half_t = wall.thickness * 0.5

        p0 = wall.point_at(off)
        p1 = wall.point_at(off + door.width)

        # Jamb lines
        out.extend(_line("DOORS", Point2D(p0.x - nx * half_t, p0.y - ny * half_t), Point2D(p0.x + nx * half_t, p0.y + ny * half_t)))
        out.extend(_line("DOORS", Point2D(p1.x - nx * half_t, p1.y - ny * half_t), Point2D(p1.x + nx * half_t, p1.y + ny * half_t)))
        counts["LINE"] += 2

        # Door leaf + swing arc
        hinge_at_end = door.hinge.lower() == "end"
        hinge_pt = p1 if hinge_at_end else p0
        closed_dir_angle = math.degrees(math.atan2(-dy if hinge_at_end else dy, -dx if hinge_at_end else dx))

        swing_right = door.swing.lower() == "right"
        if (not hinge_at_end and not swing_right) or (hinge_at_end and swing_right):
            # Swing toward +90 deg from closed direction
            open_angle = closed_dir_angle + 90.0
            arc_start, arc_end = closed_dir_angle, open_angle
        else:
            # Swing toward -90 deg from closed direction
            open_angle = closed_dir_angle - 90.0
            arc_start, arc_end = open_angle, closed_dir_angle

        open_rad = math.radians(open_angle)
        leaf_tip = Point2D(
            hinge_pt.x + math.cos(open_rad) * door.width,
            hinge_pt.y + math.sin(open_rad) * door.width,
        )
        out.extend(_line("DOORS", hinge_pt, leaf_tip))
        counts["LINE"] += 1
        out.extend(_arc("DOORS", hinge_pt, door.width, arc_start, arc_end))
        counts["ARC"] += 1

    # Windows
    for win in floorplan.windows:
        wall = wall_map[win.wall_id]
        off = win.offset or 0.0
        nx, ny = wall.normal
        half_t = wall.thickness * 0.5

        p0 = wall.point_at(off)
        p1 = wall.point_at(off + win.width)

        # Sill outer lines + center glazing line + jambs
        out.extend(_line("WINDOWS", Point2D(p0.x - nx * half_t, p0.y - ny * half_t), Point2D(p1.x - nx * half_t, p1.y - ny * half_t)))
        out.extend(_line("WINDOWS", Point2D(p0.x + nx * half_t, p0.y + ny * half_t), Point2D(p1.x + nx * half_t, p1.y + ny * half_t)))
        out.extend(_line("WINDOWS", p0, p1))
        out.extend(_line("WINDOWS", Point2D(p0.x - nx * half_t, p0.y - ny * half_t), Point2D(p0.x + nx * half_t, p0.y + ny * half_t)))
        out.extend(_line("WINDOWS", Point2D(p1.x - nx * half_t, p1.y - ny * half_t), Point2D(p1.x + nx * half_t, p1.y + ny * half_t)))
        counts["LINE"] += 5

    out.extend(_dxf_pair(0, "ENDSEC"))
    out.extend(_dxf_pair(0, "EOF"))

    counts["total"] = counts["LWPOLYLINE"] + counts["LINE"] + counts["ARC"] + counts["TEXT"]
    return "\n".join(out) + "\n", counts


def export_dxf(floorplan: Floorplan) -> str:
    """Export a Floorplan to CAD-ready ASCII DXF."""
    content, _ = export_dxf_with_stats(floorplan)
    return content
