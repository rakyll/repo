"""Deterministic room-typed furniture auto-placer."""

from __future__ import annotations

import copy
from typing import Optional

from .catalog import Catalog
from .clearance import doorway_access_rect
from .models import CatalogItem, FurnitureItem, Layout, Rect, Room


def _candidate_rotations(item: CatalogItem) -> list[int]:
    if abs(item.width - item.height) < 1e-6:
        return [0]
    return [0, 90]


def _candidate_positions(room: Room, w: float, h: float, step: float) -> list[tuple[float, float, bool]]:
    """Generate (x, y, is_wall_flush) candidate positions inside room."""
    max_x = room.rect.x2 - w
    max_y = room.rect.y2 - h
    if max_x < room.rect.x - 1e-6 or max_y < room.rect.y - 1e-6:
        return []

    xs: list[float] = [room.rect.x, max_x]
    ys: list[float] = [room.rect.y, max_y]

    cur_x = room.rect.x + step
    while cur_x < max_x - 1e-6:
        xs.append(round(cur_x, 4))
        cur_x += step

    cur_y = room.rect.y + step
    while cur_y < max_y - 1e-6:
        ys.append(round(cur_y, 4))
        cur_y += step

    # Deduplicate while preserving order
    xs = list(dict.fromkeys(round(v, 4) for v in xs if room.rect.x - 1e-6 <= v <= max_x + 1e-6))
    ys = list(dict.fromkeys(round(v, 4) for v in ys if room.rect.y - 1e-6 <= v <= max_y + 1e-6))

    positions: list[tuple[float, float, bool]] = []
    for x in xs:
        for y in ys:
            on_wall = (
                abs(x - room.rect.x) < 1e-4
                or abs(x - max_x) < 1e-4
                or abs(y - room.rect.y) < 1e-4
                or abs(y - max_y) < 1e-4
            )
            positions.append((x, y, on_wall))
    return positions


def _is_valid_placement(
    rect: Rect,
    room: Room,
    layout: Layout,
    placed_in_room: list[FurnitureItem],
    effective_min: float,
    item_clearance: float,
) -> tuple[bool, float]:
    """Check if rect is valid and return (is_valid, score)."""
    if not layout.bounds.contains_rect(rect) or not room.rect.contains_rect(rect):
        return (False, -1e9)

    # Check wall clearances (either flush <= 1e-3 or >= effective_min)
    wall_gaps = [
        rect.x - room.rect.x,
        room.rect.x2 - rect.x2,
        rect.y - room.rect.y,
        room.rect.y2 - rect.y2,
    ]
    flush_count = 0
    for g in wall_gaps:
        if g <= 1e-3:
            flush_count += 1
        elif g < effective_min - 1e-6:
            return (False, -1e9)

    # Check door swings & doorway access zones
    for opening in layout.openings:
        swing = opening.swing_rect()
        if swing is not None and rect.intersects(swing):
            return (False, -1e9)
        access = doorway_access_rect(opening, effective_min)
        if access is not None and rect.intersects(access):
            return (False, -1e9)

    # Check other placed furniture
    min_other_dist = 1e6
    for other in placed_in_room:
        if rect.intersects(other.rect):
            return (False, -1e9)
        req = max(effective_min, item_clearance, other.clearance)
        dist = rect.distance_to(other.rect)
        if dist < req - 1e-6:
            return (False, -1e9)
        if dist < min_other_dist:
            min_other_dist = dist

    score = flush_count * 10.0 + min(min_other_dist, 5.0)
    return (True, score)


def auto_place(
    layout: Layout,
    catalog: Catalog,
    item_ids: Optional[list[str]] = None,
    min_clearance: Optional[float] = None,
    replace_existing: bool = False,
) -> tuple[Layout, list[str]]:
    """Auto-place matching catalog furniture into rooms without violating clearances."""
    updated = copy.deepcopy(layout)
    effective_min = updated.min_walkway if min_clearance is None else float(min_clearance)
    if replace_existing:
        updated.furniture = []

    unplaced: list[str] = []
    existing_ids = {f.id for f in updated.furniture}

    requested_set = set(item_ids) if item_ids else None

    for room in updated.rooms:
        candidates = catalog.for_room_type(room.room_type)
        if requested_set is not None:
            candidates = [
                c
                for c in catalog.all_items()
                if c.id in requested_set
                and (
                    room.room_type in c.room_types
                    or "any" in c.room_types
                    or "generic" in c.room_types
                )
            ]

        # Sort largest items first for better packing
        candidates = sorted(candidates, key=lambda c: c.width * c.height, reverse=True)

        placed_in_room = [f for f in updated.furniture if f.room_id == room.id]
        already_catalog_ids = {f.catalog_id for f in placed_in_room}

        for cat_item in candidates:
            if cat_item.id in already_catalog_ids and requested_set is None:
                continue

            best_choice: Optional[tuple[float, float, int, float]] = None
            step = max(0.25, min(cat_item.width, cat_item.height) / 2.0)

            for rot in _candidate_rotations(cat_item):
                w = cat_item.height if rot % 180 == 90 else cat_item.width
                h = cat_item.width if rot % 180 == 90 else cat_item.height
                for x, y, on_wall in _candidate_positions(room, w, h, step):
                    rect = Rect(x, y, w, h)
                    ok, score = _is_valid_placement(
                        rect, room, updated, placed_in_room, effective_min, cat_item.clearance
                    )
                    if not ok:
                        continue
                    if cat_item.wall_preferred and on_wall:
                        score += 20.0
                    elif not cat_item.wall_preferred and not on_wall:
                        score += 5.0
                    if best_choice is None or score > best_choice[3]:
                        best_choice = (x, y, rot, score)

            if best_choice is None:
                unplaced.append(f"{cat_item.id} (room '{room.id}')")
                continue

            bx, by, brot, _ = best_choice
            idx = 1
            new_id = f"{room.id}_{cat_item.id}"
            while new_id in existing_ids:
                idx += 1
                new_id = f"{room.id}_{cat_item.id}_{idx}"
            existing_ids.add(new_id)

            new_item = FurnitureItem(
                id=new_id,
                catalog_id=cat_item.id,
                name=cat_item.name,
                room_id=room.id,
                x=bx,
                y=by,
                width=cat_item.width,
                height=cat_item.height,
                rotation=brot,
                clearance=cat_item.clearance,
                color=cat_item.color,
            )
            updated.furniture.append(new_item)
            placed_in_room.append(new_item)

    return updated, unplaced
