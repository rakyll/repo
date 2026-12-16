"""Semantic and geometric validation for Floorplan models."""

from __future__ import annotations

import math
from typing import Union

from .errors import ValidationError
from .models import Door, Floorplan, Point2D, Wall, Window

_EPS = 1e-6


def _point_to_segment_projection(pt: Point2D, wall: Wall) -> tuple[float, float]:
    """Return (distance_along_wall, perpendicular_distance) for a point relative to a wall."""
    length = wall.length
    if length <= _EPS:
        return (0.0, pt.distance_to(wall.start))
    dx, dy = wall.direction
    vx = pt.x - wall.start.x
    vy = pt.y - wall.start.y
    along = vx * dx + vy * dy
    clamped_along = max(0.0, min(length, along))
    proj_x = wall.start.x + dx * clamped_along
    proj_y = wall.start.y + dy * clamped_along
    perp = math.hypot(pt.x - proj_x, pt.y - proj_y)
    return (along, perp)


def _resolve_and_validate_opening(
    opening: Union[Door, Window],
    kind: str,
    wall_map: dict[str, Wall],
    walls: list[Wall],
) -> None:
    if opening.width <= 0:
        raise ValidationError(f"{kind} '{opening.id}' width must be positive, got {opening.width}")
    if opening.height <= 0:
        raise ValidationError(f"{kind} '{opening.id}' height must be positive, got {opening.height}")
    if opening.sill_height < 0:
        raise ValidationError(f"{kind} '{opening.id}' sill_height must be >= 0, got {opening.sill_height}")

    if opening.wall_id:
        if opening.wall_id not in wall_map:
            raise ValidationError(f"{kind} '{opening.id}' references unknown wall_id '{opening.wall_id}'")
        wall = wall_map[opening.wall_id]
    elif opening.position is not None and walls:
        best_wall = min(walls, key=lambda w: _point_to_segment_projection(opening.position, w)[1])
        opening.wall_id = best_wall.id
        wall = best_wall
    else:
        raise ValidationError(f"{kind} '{opening.id}' must specify a valid 'wall_id' or 'position' on a wall")

    if opening.offset is None:
        if opening.position is None:
            raise ValidationError(f"{kind} '{opening.id}' must specify 'offset' or 'position'")
        along, _ = _point_to_segment_projection(opening.position, wall)
        opening.offset = along - opening.width * 0.5

    if opening.offset < -_EPS or opening.offset + opening.width > wall.length + _EPS:
        raise ValidationError(
            f"{kind} '{opening.id}' [{opening.offset:.3f}, {opening.offset + opening.width:.3f}] "
            f"exceeds host wall '{wall.id}' length ({wall.length:.3f})"
        )

    # Clamp tiny floating point inaccuracies to [0, wall.length - width]
    opening.offset = max(0.0, min(opening.offset, wall.length - opening.width))

    if wall.height is not None and opening.sill_height + opening.height > wall.height + _EPS:
        raise ValidationError(
            f"{kind} '{opening.id}' top ({opening.sill_height + opening.height:.3f}) "
            f"exceeds host wall '{wall.id}' height ({wall.height:.3f})"
        )


def validate_floorplan(floorplan: Floorplan) -> Floorplan:
    """Validate a Floorplan model in-place (resolving opening offsets/host walls) and return it."""
    if floorplan.scale <= 0:
        raise ValidationError(f"Floorplan scale must be positive, got {floorplan.scale}")
    if floorplan.width is not None and floorplan.width <= 0:
        raise ValidationError(f"Floorplan width must be positive, got {floorplan.width}")
    if floorplan.height is not None and floorplan.height <= 0:
        raise ValidationError(f"Floorplan height must be positive, got {floorplan.height}")

    room_ids: set[str] = set()
    for room in floorplan.rooms:
        if room.id in room_ids:
            raise ValidationError(f"Duplicate room id '{room.id}'")
        room_ids.add(room.id)
        if len(room.points) < 3:
            raise ValidationError(f"Room '{room.id}' must have at least 3 vertices, got {len(room.points)}")
        if room.area <= _EPS:
            raise ValidationError(f"Room '{room.id}' has zero or degenerate area")

    wall_map: dict[str, Wall] = {}
    for wall in floorplan.walls:
        if wall.id in wall_map:
            raise ValidationError(f"Duplicate wall id '{wall.id}'")
        if wall.length <= _EPS:
            raise ValidationError(f"Wall '{wall.id}' has zero length")
        if wall.thickness <= 0:
            raise ValidationError(f"Wall '{wall.id}' thickness must be positive, got {wall.thickness}")
        if wall.height is not None and wall.height <= 0:
            raise ValidationError(f"Wall '{wall.id}' height must be positive, got {wall.height}")
        wall_map[wall.id] = wall

    door_ids: set[str] = set()
    for door in floorplan.doors:
        if door.id in door_ids:
            raise ValidationError(f"Duplicate door id '{door.id}'")
        door_ids.add(door.id)
        _resolve_and_validate_opening(door, "Door", wall_map, floorplan.walls)

    window_ids: set[str] = set()
    for window in floorplan.windows:
        if window.id in window_ids:
            raise ValidationError(f"Duplicate window id '{window.id}'")
        window_ids.add(window.id)
        _resolve_and_validate_opening(window, "Window", wall_map, floorplan.walls)

    # Check for overlapping openings on the same wall
    openings_by_wall: dict[str, list[tuple[float, float, str]]] = {}
    for door in floorplan.doors:
        assert door.offset is not None
        openings_by_wall.setdefault(door.wall_id, []).append(
            (door.offset, door.offset + door.width, f"door '{door.id}'")
        )
    for window in floorplan.windows:
        assert window.offset is not None
        openings_by_wall.setdefault(window.wall_id, []).append(
            (window.offset, window.offset + window.width, f"window '{window.id}'")
        )

    for wall_id, intervals in openings_by_wall.items():
        intervals.sort(key=lambda item: item[0])
        for i in range(len(intervals) - 1):
            _, end_a, label_a = intervals[i]
            start_b, _, label_b = intervals[i + 1]
            if end_a - start_b > _EPS:
                raise ValidationError(
                    f"Overlapping openings on wall '{wall_id}': {label_a} and {label_b}"
                )

    return floorplan
