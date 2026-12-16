"""Geometry, area, and wall length calculations for floorplans."""

from __future__ import annotations

import math
from typing import Any

from .models import SUPPORTED_UNITS, Door, FloorPlan, Room, Wall, Window


def wall_length(wall: Wall) -> float:
    """Return Euclidean length of a wall segment."""
    return math.hypot(wall.x2 - wall.x1, wall.y2 - wall.y1)


def total_wall_length(plan: FloorPlan) -> float:
    """Return sum of all wall lengths in the floorplan."""
    return sum(wall_length(w) for w in plan.walls)


def wall_lengths_by_kind(plan: FloorPlan) -> dict[str, float]:
    """Return total wall length grouped by wall kind."""
    totals: dict[str, float] = {}
    for wall in plan.walls:
        totals[wall.kind] = totals.get(wall.kind, 0.0) + wall_length(wall)
    return {k: round(v, 6) for k, v in sorted(totals.items())}


def room_area(room: Room) -> float:
    """Return area of a single room."""
    return room.width * room.height


def total_room_area(plan: FloorPlan) -> float:
    """Return total area of all rooms in the floorplan."""
    return sum(room_area(r) for r in plan.rooms)


def rects_overlap(
    ax1: float,
    ay1: float,
    ax2: float,
    ay2: float,
    bx1: float,
    by1: float,
    bx2: float,
    by2: float,
    eps: float = 1e-9,
) -> bool:
    """Return True if two axis-aligned rectangles have positive-area interior overlap."""
    return min(ax2, bx2) - max(ax1, bx1) > eps and min(ay2, by2) - max(ay1, by1) > eps


def rect_contains_rect(
    outer_x1: float,
    outer_y1: float,
    outer_x2: float,
    outer_y2: float,
    inner_x1: float,
    inner_y1: float,
    inner_x2: float,
    inner_y2: float,
    tol: float = 1e-6,
) -> bool:
    """Return True if inner rectangle is contained within outer rectangle."""
    return (
        inner_x1 >= outer_x1 - tol
        and inner_y1 >= outer_y1 - tol
        and inner_x2 <= outer_x2 + tol
        and inner_y2 <= outer_y2 + tol
    )


def fixture_segment(fixture: Door | Window) -> tuple[float, float, float, float]:
    """Return (x1, y1, x2, y2) endpoints of a door or window."""
    if fixture.orientation == "vertical":
        return (fixture.x, fixture.y, fixture.x, fixture.y + fixture.width)
    return (fixture.x, fixture.y, fixture.x + fixture.width, fixture.y)


def point_on_segment(
    px: float,
    py: float,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    tol: float = 1e-6,
) -> bool:
    """Return True if point (px, py) lies on segment (x1, y1)-(x2, y2) within tolerance."""
    dx = x2 - x1
    dy = y2 - y1
    seg_len = math.hypot(dx, dy)
    if seg_len <= tol:
        return math.hypot(px - x1, py - y1) <= tol
    # Cross product distance to line
    dist = abs(dx * (y1 - py) - (x1 - px) * dy) / seg_len
    if dist > tol:
        return False
    dot = (px - x1) * dx + (py - y1) * dy
    return -tol * seg_len <= dot <= seg_len * seg_len + tol * seg_len


def segment_on_segment(
    sx1: float,
    sy1: float,
    sx2: float,
    sy2: float,
    wx1: float,
    wy1: float,
    wx2: float,
    wy2: float,
    tol: float = 1e-6,
) -> bool:
    """Return True if segment s lies completely on segment w."""
    return point_on_segment(sx1, sy1, wx1, wy1, wx2, wy2, tol=tol) and point_on_segment(
        sx2, sy2, wx1, wy1, wx2, wy2, tol=tol
    )


def segment_on_room_boundary(
    sx1: float,
    sy1: float,
    sx2: float,
    sy2: float,
    room: Room,
    tol: float = 1e-6,
) -> bool:
    """Return True if segment lies on one of the four edges of a room."""
    edges = (
        (room.x, room.y, room.x2, room.y),
        (room.x2, room.y, room.x2, room.y2),
        (room.x, room.y2, room.x2, room.y2),
        (room.x, room.y, room.x, room.y2),
    )
    return any(segment_on_segment(sx1, sy1, sx2, sy2, ex1, ey1, ex2, ey2, tol=tol) for ex1, ey1, ex2, ey2 in edges)


def bounding_box(plan: FloorPlan) -> tuple[float, float, float, float]:
    """Return overall (min_x, min_y, max_x, max_y) across all elements."""
    xs: list[float] = []
    ys: list[float] = []

    for r in plan.rooms:
        xs.extend((r.x, r.x2))
        ys.extend((r.y, r.y2))
    for w in plan.walls:
        xs.extend((w.x1, w.x2))
        ys.extend((w.y1, w.y2))
    for d in plan.doors:
        dx1, dy1, dx2, dy2 = fixture_segment(d)
        xs.extend((dx1, dx2))
        ys.extend((dy1, dy2))
    for win in plan.windows:
        wx1, wy1, wx2, wy2 = fixture_segment(win)
        xs.extend((wx1, wx2))
        ys.extend((wy1, wy2))
    for f in plan.furniture:
        xs.extend((f.x, f.x2))
        ys.extend((f.y, f.y2))

    if plan.width is not None and plan.height is not None:
        xs.extend((0.0, plan.width))
        ys.extend((0.0, plan.height))

    if not xs or not ys:
        return (0.0, 0.0, 0.0, 0.0)

    return (min(xs), min(ys), max(xs), max(ys))


def compute_area_report(plan: FloorPlan) -> dict[str, Any]:
    """Compute a structured area and wall-length report for a floorplan."""
    unit_to_m = SUPPORTED_UNITS[plan.units]
    area_to_sqm = unit_to_m * unit_to_m

    rooms_report = [
        {
            "id": r.id,
            "name": r.name,
            "width": round(r.width, 6),
            "height": round(r.height, 6),
            "area": round(r.area, 6),
            "area_sqm": round(r.area * area_to_sqm, 6),
        }
        for r in plan.rooms
    ]

    walls_report = [
        {
            "id": w.id,
            "kind": w.kind,
            "length": round(wall_length(w), 6),
            "length_m": round(wall_length(w) * unit_to_m, 6),
        }
        for w in plan.walls
    ]

    total_area = total_room_area(plan)
    total_walls = total_wall_length(plan)
    min_x, min_y, max_x, max_y = bounding_box(plan)

    return {
        "title": plan.title,
        "units": plan.units,
        "area_unit": f"{plan.units}^2",
        "room_count": len(plan.rooms),
        "wall_count": len(plan.walls),
        "door_count": len(plan.doors),
        "window_count": len(plan.windows),
        "furniture_count": len(plan.furniture),
        "total_area": round(total_area, 6),
        "total_area_sqm": round(total_area * area_to_sqm, 6),
        "total_wall_length": round(total_walls, 6),
        "total_wall_length_m": round(total_walls * unit_to_m, 6),
        "wall_lengths_by_kind": wall_lengths_by_kind(plan),
        "bounding_box": {
            "min_x": round(min_x, 6),
            "min_y": round(min_y, 6),
            "max_x": round(max_x, 6),
            "max_y": round(max_y, 6),
            "width": round(max_x - min_x, 6),
            "height": round(max_y - min_y, 6),
        },
        "rooms": rooms_report,
        "walls": walls_report,
    }
