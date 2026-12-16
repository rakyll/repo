"""Spatial lint rules for PlanCheck."""

from __future__ import annotations

from typing import Optional

from plancheck.geometry import contains, intersection, pinch_point, rect_distance
from plancheck.models import Defect, Floorplan


RULE_CATALOG: dict[str, str] = {
    "PC101": "Overlapping rooms",
    "PC102": "Overlapping furniture",
    "PC201": "Room out of floorplan bounds",
    "PC202": "Furniture out of floorplan bounds",
    "PC203": "Opening out of floorplan bounds",
    "PC204": "Furniture outside assigned room bounds",
    "PC301": "Blocked door or door clearance zone",
    "PC302": "Blocked window or window clearance zone",
    "PC401": "Insufficient walkway clearance between furniture",
}


def check_overlaps(floorplan: Floorplan) -> list[Defect]:
    """Detect overlapping rooms (PC101) and overlapping furniture (PC102)."""
    defects: list[Defect] = []

    rooms = floorplan.rooms
    for i in range(len(rooms)):
        for j in range(i + 1, len(rooms)):
            overlap = intersection(rooms[i].rect, rooms[j].rect)
            if overlap is not None:
                defects.append(
                    Defect(
                        rule_id="PC101",
                        category="overlap",
                        severity="error",
                        element_ids=(rooms[i].id, rooms[j].id),
                        coordinates=overlap.to_dict(),
                        message=(
                            f"Rooms '{rooms[i].id}' and '{rooms[j].id}' overlap "
                            f"at ({overlap.x:.2f}, {overlap.y:.2f}) "
                            f"[{overlap.width:.2f}x{overlap.height:.2f}]."
                        ),
                    )
                )

    furniture = floorplan.furniture
    for i in range(len(furniture)):
        for j in range(i + 1, len(furniture)):
            overlap = intersection(furniture[i].rect, furniture[j].rect)
            if overlap is not None:
                defects.append(
                    Defect(
                        rule_id="PC102",
                        category="overlap",
                        severity="error",
                        element_ids=(furniture[i].id, furniture[j].id),
                        coordinates=overlap.to_dict(),
                        message=(
                            f"Furniture '{furniture[i].id}' and '{furniture[j].id}' overlap "
                            f"at ({overlap.x:.2f}, {overlap.y:.2f}) "
                            f"[{overlap.width:.2f}x{overlap.height:.2f}]."
                        ),
                    )
                )

    return defects


def check_out_of_bounds(floorplan: Floorplan) -> list[Defect]:
    """Detect elements outside floorplan bounds (PC201-PC203) or assigned room (PC204)."""
    defects: list[Defect] = []
    bounds = floorplan.bounds
    room_map = {r.id: r for r in floorplan.rooms}

    for room in floorplan.rooms:
        if not contains(bounds, room.rect):
            defects.append(
                Defect(
                    rule_id="PC201",
                    category="out_of_bounds",
                    severity="error",
                    element_ids=(room.id,),
                    coordinates=room.rect.to_dict(),
                    message=(
                        f"Room '{room.id}' at ({room.rect.x:.2f}, {room.rect.y:.2f}) "
                        f"[{room.rect.width:.2f}x{room.rect.height:.2f}] "
                        f"exceeds floorplan bounds ({bounds.x:.2f}, {bounds.y:.2f}) "
                        f"[{bounds.width:.2f}x{bounds.height:.2f}]."
                    ),
                )
            )

    for item in floorplan.furniture:
        if not contains(bounds, item.rect):
            defects.append(
                Defect(
                    rule_id="PC202",
                    category="out_of_bounds",
                    severity="error",
                    element_ids=(item.id,),
                    coordinates=item.rect.to_dict(),
                    message=(
                        f"Furniture '{item.id}' at ({item.rect.x:.2f}, {item.rect.y:.2f}) "
                        f"[{item.rect.width:.2f}x{item.rect.height:.2f}] "
                        f"exceeds floorplan bounds ({bounds.x:.2f}, {bounds.y:.2f}) "
                        f"[{bounds.width:.2f}x{bounds.height:.2f}]."
                    ),
                )
            )
        if item.room_id and item.room_id in room_map:
            assigned_room = room_map[item.room_id]
            if not contains(assigned_room.rect, item.rect):
                defects.append(
                    Defect(
                        rule_id="PC204",
                        category="out_of_bounds",
                        severity="error",
                        element_ids=(item.id, assigned_room.id),
                        coordinates=item.rect.to_dict(),
                        message=(
                            f"Furniture '{item.id}' at ({item.rect.x:.2f}, {item.rect.y:.2f}) "
                            f"extends outside assigned room '{assigned_room.id}'."
                        ),
                    )
                )

    for opening in floorplan.openings:
        if not contains(bounds, opening.rect):
            defects.append(
                Defect(
                    rule_id="PC203",
                    category="out_of_bounds",
                    severity="error",
                    element_ids=(opening.id,),
                    coordinates=opening.rect.to_dict(),
                    message=(
                        f"Opening '{opening.id}' ({opening.kind}) at "
                        f"({opening.rect.x:.2f}, {opening.rect.y:.2f}) "
                        f"exceeds floorplan bounds."
                    ),
                )
            )

    return defects


def check_blocked_openings(floorplan: Floorplan) -> list[Defect]:
    """Detect doors (PC301) or windows (PC302) blocked by furniture."""
    defects: list[Defect] = []

    for opening in floorplan.openings:
        rule_id = "PC301" if opening.kind == "door" else "PC302"
        for item in floorplan.furniture:
            overlap = intersection(opening.rect, item.rect)
            if overlap is None:
                overlap = intersection(opening.clearance_rect, item.rect)
            if overlap is not None:
                defects.append(
                    Defect(
                        rule_id=rule_id,
                        category="blocked_opening",
                        severity="error",
                        element_ids=(opening.id, item.id),
                        coordinates=overlap.to_dict(),
                        message=(
                            f"{opening.kind.capitalize()} '{opening.id}' is blocked by "
                            f"furniture '{item.id}' at ({overlap.x:.2f}, {overlap.y:.2f}) "
                            f"[{overlap.width:.2f}x{overlap.height:.2f}]."
                        ),
                    )
                )

    return defects


def check_walkway_clearances(
    floorplan: Floorplan,
    *,
    min_walkway: Optional[float] = None,
    eps: float = 1e-6,
) -> list[Defect]:
    """Detect insufficient walkway clearances (< min_walkway) between furniture (PC401)."""
    defects: list[Defect] = []
    threshold = floorplan.min_walkway if min_walkway is None else min_walkway
    furniture = floorplan.furniture

    for i in range(len(furniture)):
        for j in range(i + 1, len(furniture)):
            a = furniture[i]
            b = furniture[j]
            if a.room_id and b.room_id and a.room_id != b.room_id:
                continue
            dist = rect_distance(a.rect, b.rect)
            if eps < dist < threshold - eps:
                px, py = pinch_point(a.rect, b.rect)
                defects.append(
                    Defect(
                        rule_id="PC401",
                        category="walkway_clearance",
                        severity="error",
                        element_ids=(a.id, b.id),
                        coordinates={"x": px, "y": py, "clearance": round(dist, 4)},
                        message=(
                            f"Walkway clearance between '{a.id}' and '{b.id}' is "
                            f"{dist:.2f} {floorplan.units}, below minimum "
                            f"{threshold:.2f} {floorplan.units} at ({px:.2f}, {py:.2f})."
                        ),
                    )
                )

    return defects


def lint_floorplan(
    floorplan: Floorplan,
    *,
    min_walkway: Optional[float] = None,
) -> list[Defect]:
    """Run all spatial lint rules on *floorplan* and return sorted defects."""
    defects: list[Defect] = []
    defects.extend(check_overlaps(floorplan))
    defects.extend(check_out_of_bounds(floorplan))
    defects.extend(check_blocked_openings(floorplan))
    defects.extend(check_walkway_clearances(floorplan, min_walkway=min_walkway))
    defects.sort(key=lambda d: (d.rule_id, d.element_ids))
    return defects
