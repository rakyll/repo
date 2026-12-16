"""Clearance, collision, and walkway validation for 2D floorplan layouts."""

from __future__ import annotations

from typing import Optional

from .catalog import Catalog
from .models import FurnitureItem, Layout, Opening, Rect, Room, Violation


def _find_room_for_item(item: FurnitureItem, rooms: list[Room]) -> Optional[Room]:
    """Find the assigned room by room_id, or the room containing the item's center."""
    if item.room_id is not None:
        for r in rooms:
            if r.id == item.room_id:
                return r
        return None
    cx, cy = item.rect.cx, item.rect.cy
    for r in rooms:
        if r.rect.x <= cx <= r.rect.x2 and r.rect.y <= cy <= r.rect.y2:
            return r
    # Fallback: largest intersection area
    best_room: Optional[Room] = None
    best_area = 0.0
    for r in rooms:
        inter = r.rect.intersection(item.rect)
        if inter is not None and inter.area > best_area:
            best_area = inter.area
            best_room = r
    return best_room


def doorway_access_rect(opening: Opening, clearance: float) -> Optional[Rect]:
    """Compute the doorway approach/egress zone that must remain clear."""
    if opening.kind.lower() != "door":
        return None
    swing = opening.swing_rect()
    if swing is not None:
        return swing
    # Sliding / non-swinging door: project clearance on both sides of the opening
    if opening.orientation == "horizontal":
        return Rect(opening.x, opening.y - clearance, opening.width, 2.0 * clearance)
    return Rect(opening.x - clearance, opening.y, 2.0 * clearance, opening.width)


def check_clearance(
    layout: Layout,
    min_clearance: Optional[float] = None,
    catalog: Optional[Catalog] = None,
) -> list[Violation]:
    """Validate furniture placements against walls, door swings, other items, and walkways."""
    effective_min = layout.min_walkway if min_clearance is None else float(min_clearance)
    violations: list[Violation] = []
    rooms_by_id = {r.id: r for r in layout.rooms}

    # 1. Room-type & boundary checks per furniture item
    item_rooms: dict[str, Optional[Room]] = {}
    for item in layout.furniture:
        if item.room_id is not None and item.room_id not in rooms_by_id:
            violations.append(
                Violation(
                    code="UNKNOWN_ROOM",
                    severity="error",
                    message=f"Furniture '{item.id}' references unknown room '{item.room_id}'.",
                    item_ids=[item.id],
                    room_id=item.room_id,
                    rect=item.rect,
                )
            )
            item_rooms[item.id] = None
            continue

        room = _find_room_for_item(item, layout.rooms)
        item_rooms[item.id] = room

        if not layout.bounds.contains_rect(item.rect):
            violations.append(
                Violation(
                    code="OUT_OF_BOUNDS",
                    severity="error",
                    message=f"Furniture '{item.id}' extends outside layout bounds.",
                    item_ids=[item.id],
                    room_id=room.id if room else item.room_id,
                    rect=item.rect,
                )
            )

        if room is None:
            violations.append(
                Violation(
                    code="OUT_OF_ROOM",
                    severity="error",
                    message=f"Furniture '{item.id}' is not inside any room.",
                    item_ids=[item.id],
                    rect=item.rect,
                )
            )
        else:
            if not room.rect.contains_rect(item.rect):
                violations.append(
                    Violation(
                        code="WALL_COLLISION",
                        severity="error",
                        message=(
                            f"Furniture '{item.id}' collides with boundary of room '{room.id}'."
                        ),
                        item_ids=[item.id],
                        room_id=room.id,
                        rect=item.rect,
                    )
                )

            if catalog is not None:
                cat_item = catalog.get(item.catalog_id)
                if cat_item is not None:
                    allowed = set(cat_item.room_types)
                    if (
                        "any" not in allowed
                        and "generic" not in allowed
                        and room.room_type not in allowed
                    ):
                        violations.append(
                            Violation(
                                code="ROOM_TYPE_MISMATCH",
                                severity="error",
                                message=(
                                    f"Furniture '{item.id}' ({cat_item.id}) is not allowed in "
                                    f"room '{room.id}' of type '{room.room_type}'."
                                ),
                                item_ids=[item.id],
                                room_id=room.id,
                                rect=item.rect,
                            )
                        )

            # Check pinched walkways against room walls (0 < gap < effective_min)
            wall_gaps = {
                "west": item.rect.x - room.rect.x,
                "east": room.rect.x2 - item.rect.x2,
                "north": item.rect.y - room.rect.y,
                "south": room.rect.y2 - item.rect.y2,
            }
            for side, gap in wall_gaps.items():
                if 1e-3 < gap < effective_min - 1e-6:
                    violations.append(
                        Violation(
                            code="BLOCKED_WALKWAY",
                            severity="error",
                            message=(
                                f"Walkway between '{item.id}' and {side} wall of '{room.id}' "
                                f"is {gap:.2f}{layout.units} (< {effective_min:.2f}{layout.units})."
                            ),
                            item_ids=[item.id],
                            room_id=room.id,
                            rect=item.rect,
                        )
                    )

    # 2. Door-swing & doorway access collisions
    for opening in layout.openings:
        swing = opening.swing_rect()
        access = doorway_access_rect(opening, effective_min)
        for item in layout.furniture:
            if swing is not None and item.rect.intersects(swing):
                inter = item.rect.intersection(swing)
                violations.append(
                    Violation(
                        code="DOOR_SWING_COLLISION",
                        severity="error",
                        message=(
                            f"Furniture '{item.id}' obstructs door swing of '{opening.id}'."
                        ),
                        item_ids=[item.id, opening.id],
                        room_id=item_rooms.get(item.id).id
                        if item_rooms.get(item.id)
                        else opening.room_id,
                        rect=inter or item.rect,
                    )
                )
            elif access is not None and item.rect.intersects(access):
                inter = item.rect.intersection(access)
                violations.append(
                    Violation(
                        code="BLOCKED_WALKWAY",
                        severity="error",
                        message=(
                            f"Furniture '{item.id}' blocks doorway access at '{opening.id}'."
                        ),
                        item_ids=[item.id, opening.id],
                        room_id=item_rooms.get(item.id).id
                        if item_rooms.get(item.id)
                        else opening.room_id,
                        rect=inter or item.rect,
                    )
                )

    # 3. Furniture-to-furniture collisions and narrow gaps
    n = len(layout.furniture)
    for i in range(n):
        a = layout.furniture[i]
        for j in range(i + 1, n):
            b = layout.furniture[j]
            if a.rect.intersects(b.rect):
                inter = a.rect.intersection(b.rect)
                violations.append(
                    Violation(
                        code="FURNITURE_COLLISION",
                        severity="error",
                        message=f"Furniture '{a.id}' collides with '{b.id}'.",
                        item_ids=[a.id, b.id],
                        room_id=item_rooms.get(a.id).id if item_rooms.get(a.id) else None,
                        rect=inter or a.rect,
                    )
                )
                continue

            room_a = item_rooms.get(a.id)
            room_b = item_rooms.get(b.id)
            if room_a is not None and room_b is not None and room_a.id == room_b.id:
                req = max(effective_min, a.clearance, b.clearance)
                dist = a.rect.distance_to(b.rect)
                if 1e-3 < dist < req - 1e-6:
                    violations.append(
                        Violation(
                            code="BLOCKED_WALKWAY",
                            severity="error",
                            message=(
                                f"Walkway between '{a.id}' and '{b.id}' in '{room_a.id}' "
                                f"is {dist:.2f}{layout.units} (< {req:.2f}{layout.units})."
                            ),
                            item_ids=[a.id, b.id],
                            room_id=room_a.id,
                            rect=Rect(
                                min(a.rect.x, b.rect.x),
                                min(a.rect.y, b.rect.y),
                                max(a.rect.x2, b.rect.x2) - min(a.rect.x, b.rect.x),
                                max(a.rect.y2, b.rect.y2) - min(a.rect.y, b.rect.y),
                            ),
                        )
                    )

    return violations
