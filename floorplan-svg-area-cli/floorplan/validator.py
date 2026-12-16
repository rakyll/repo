"""Geometric and semantic validation for floorplan specifications."""

from __future__ import annotations

from .errors import Issue, ValidationError
from .geometry import (
    fixture_segment,
    rect_contains_rect,
    rects_overlap,
    segment_on_room_boundary,
    segment_on_segment,
    wall_length,
)
from .models import SUPPORTED_UNITS, FloorPlan, Room, Wall


def _check_unique_ids(items: tuple, kind: str, issues: list[Issue]) -> dict[str, object]:
    seen: dict[str, object] = {}
    for idx, item in enumerate(items):
        if item.id in seen:
            issues.append(
                Issue(
                    code="duplicate_id",
                    message=f"duplicate {kind} id '{item.id}'",
                    path=f"{kind}[{idx}].id",
                )
            )
        else:
            seen[item.id] = item
    return seen


def validate_floorplan(plan: FloorPlan) -> None:
    """Validate a FloorPlan, raising ValidationError if any issues are found."""
    issues: list[Issue] = []

    if plan.units not in SUPPORTED_UNITS:
        issues.append(Issue(code="invalid_units", message=f"unsupported units '{plan.units}'", path="units"))
    if plan.scale <= 0:
        issues.append(Issue(code="invalid_dimension", message="scale must be positive", path="scale"))
    if plan.width is not None and plan.width <= 0:
        issues.append(Issue(code="invalid_dimension", message="plan width must be positive", path="width"))
    if plan.height is not None and plan.height <= 0:
        issues.append(Issue(code="invalid_dimension", message="plan height must be positive", path="height"))

    rooms_by_id: dict[str, Room] = _check_unique_ids(plan.rooms, "rooms", issues)  # type: ignore[assignment]
    walls_by_id: dict[str, Wall] = _check_unique_ids(plan.walls, "walls", issues)  # type: ignore[assignment]
    _check_unique_ids(plan.doors, "doors", issues)
    _check_unique_ids(plan.windows, "windows", issues)
    _check_unique_ids(plan.furniture, "furniture", issues)

    has_plan_bounds = plan.width is not None and plan.height is not None and plan.width > 0 and plan.height > 0

    # 1. Room dimensions and plan bounds
    for idx, room in enumerate(plan.rooms):
        path = f"rooms[{idx}]"
        if room.width <= 0 or room.height <= 0:
            issues.append(
                Issue(
                    code="invalid_dimension",
                    message=f"room '{room.id}' must have positive width and height ({room.width}x{room.height})",
                    path=path,
                )
            )
        if has_plan_bounds and not rect_contains_rect(
            0.0, 0.0, plan.width or 0.0, plan.height or 0.0, room.x, room.y, room.x2, room.y2
        ):
            issues.append(
                Issue(
                    code="out_of_bounds",
                    message=f"room '{room.id}' exceeds floorplan bounds (0..{plan.width}, 0..{plan.height})",
                    path=path,
                )
            )

    # 2. Overlapping rooms
    for i in range(len(plan.rooms)):
        a = plan.rooms[i]
        if a.width <= 0 or a.height <= 0:
            continue
        for j in range(i + 1, len(plan.rooms)):
            b = plan.rooms[j]
            if b.width <= 0 or b.height <= 0:
                continue
            if rects_overlap(a.x, a.y, a.x2, a.y2, b.x, b.y, b.x2, b.y2):
                issues.append(
                    Issue(
                        code="overlapping_rooms",
                        message=f"room '{a.id}' overlaps with room '{b.id}'",
                        path=f"rooms[{j}]",
                    )
                )

    # 3. Wall dimensions and plan bounds
    for idx, wall in enumerate(plan.walls):
        path = f"walls[{idx}]"
        if wall_length(wall) <= 1e-9:
            issues.append(
                Issue(
                    code="invalid_dimension",
                    message=f"wall '{wall.id}' has zero length",
                    path=path,
                )
            )
        if wall.thickness <= 0:
            issues.append(
                Issue(
                    code="invalid_dimension",
                    message=f"wall '{wall.id}' thickness must be positive",
                    path=path,
                )
            )
        if has_plan_bounds:
            wx1, wx2 = min(wall.x1, wall.x2), max(wall.x1, wall.x2)
            wy1, wy2 = min(wall.y1, wall.y2), max(wall.y1, wall.y2)
            if not rect_contains_rect(0.0, 0.0, plan.width or 0.0, plan.height or 0.0, wx1, wy1, wx2, wy2):
                issues.append(
                    Issue(
                        code="out_of_bounds",
                        message=f"wall '{wall.id}' exceeds floorplan bounds",
                        path=path,
                    )
                )

    # 4. Doors & Windows
    for kind, items in (("doors", plan.doors), ("windows", plan.windows)):
        for idx, item in enumerate(items):
            path = f"{kind}[{idx}]"
            if item.width <= 0:
                issues.append(
                    Issue(
                        code="invalid_dimension",
                        message=f"{kind[:-1]} '{item.id}' width must be positive",
                        path=path,
                    )
                )
                continue
            if item.orientation not in ("horizontal", "vertical"):
                issues.append(
                    Issue(
                        code="invalid_orientation",
                        message=f"{kind[:-1]} '{item.id}' orientation must be 'horizontal' or 'vertical'",
                        path=f"{path}.orientation",
                    )
                )
                continue

            sx1, sy1, sx2, sy2 = fixture_segment(item)

            if has_plan_bounds and not rect_contains_rect(
                0.0, 0.0, plan.width or 0.0, plan.height or 0.0, sx1, sy1, sx2, sy2
            ):
                issues.append(
                    Issue(
                        code="out_of_bounds",
                        message=f"{kind[:-1]} '{item.id}' exceeds floorplan bounds",
                        path=path,
                    )
                )

            if item.wall_id is not None:
                wall = walls_by_id.get(item.wall_id)
                if wall is None:
                    issues.append(
                        Issue(
                            code="unknown_reference",
                            message=f"{kind[:-1]} '{item.id}' references unknown wall '{item.wall_id}'",
                            path=f"{path}.wall_id",
                        )
                    )
                elif not segment_on_segment(sx1, sy1, sx2, sy2, wall.x1, wall.y1, wall.x2, wall.y2):
                    issues.append(
                        Issue(
                            code="out_of_bounds",
                            message=f"{kind[:-1]} '{item.id}' lies outside wall '{item.wall_id}'",
                            path=path,
                        )
                    )
            elif item.room_id is not None:
                room = rooms_by_id.get(item.room_id)
                if room is None:
                    issues.append(
                        Issue(
                            code="unknown_reference",
                            message=f"{kind[:-1]} '{item.id}' references unknown room '{item.room_id}'",
                            path=f"{path}.room_id",
                        )
                    )
                elif not (
                    segment_on_room_boundary(sx1, sy1, sx2, sy2, room)
                    or rect_contains_rect(room.x, room.y, room.x2, room.y2, sx1, sy1, sx2, sy2)
                ):
                    issues.append(
                        Issue(
                            code="out_of_bounds",
                            message=f"{kind[:-1]} '{item.id}' lies outside room '{item.room_id}'",
                            path=path,
                        )
                    )
            else:
                on_any_wall = any(
                    segment_on_segment(sx1, sy1, sx2, sy2, w.x1, w.y1, w.x2, w.y2) for w in plan.walls
                )
                in_any_room = any(
                    segment_on_room_boundary(sx1, sy1, sx2, sy2, r)
                    or rect_contains_rect(r.x, r.y, r.x2, r.y2, sx1, sy1, sx2, sy2)
                    for r in plan.rooms
                )
                if (plan.walls or plan.rooms) and not (on_any_wall or in_any_room):
                    issues.append(
                        Issue(
                            code="out_of_bounds",
                            message=f"{kind[:-1]} '{item.id}' is not placed on any wall or room",
                            path=path,
                        )
                    )

    # 5. Furniture
    for idx, furn in enumerate(plan.furniture):
        path = f"furniture[{idx}]"
        if furn.width <= 0 or furn.height <= 0:
            issues.append(
                Issue(
                    code="invalid_dimension",
                    message=f"furniture '{furn.id}' must have positive width and height",
                    path=path,
                )
            )
            continue

        if has_plan_bounds and not rect_contains_rect(
            0.0, 0.0, plan.width or 0.0, plan.height or 0.0, furn.x, furn.y, furn.x2, furn.y2
        ):
            issues.append(
                Issue(
                    code="out_of_bounds",
                    message=f"furniture '{furn.id}' exceeds floorplan bounds",
                    path=path,
                )
            )

        if furn.room_id is not None:
            room = rooms_by_id.get(furn.room_id)
            if room is None:
                issues.append(
                    Issue(
                        code="unknown_reference",
                        message=f"furniture '{furn.id}' references unknown room '{furn.room_id}'",
                        path=f"{path}.room_id",
                    )
                )
            elif not rect_contains_rect(room.x, room.y, room.x2, room.y2, furn.x, furn.y, furn.x2, furn.y2):
                issues.append(
                    Issue(
                        code="out_of_bounds",
                        message=f"furniture '{furn.id}' extends outside room '{furn.room_id}'",
                        path=path,
                    )
                )
        elif plan.rooms:
            in_any_room = any(
                rect_contains_rect(r.x, r.y, r.x2, r.y2, furn.x, furn.y, furn.x2, furn.y2) for r in plan.rooms
            )
            if not in_any_room:
                issues.append(
                    Issue(
                        code="out_of_bounds",
                        message=f"furniture '{furn.id}' is outside all rooms",
                        path=path,
                    )
                )

    if issues:
        raise ValidationError(issues)
