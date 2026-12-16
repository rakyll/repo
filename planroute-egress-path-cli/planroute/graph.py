"""Navigation graph construction from normalized 2D floorplans."""

from __future__ import annotations

import math

from .models import Door, ExitMarker, FloorPlan, NavGraph, NavNode, Room, Wall


def _dist(x1: float, y1: float, x2: float, y2: float) -> float:
    return math.hypot(x2 - x1, y2 - y1)


def _point_to_rect_distance(px: float, py: float, room: Room) -> float:
    dx = max(room.x - px, 0.0, px - room.x2)
    dy = max(room.y - py, 0.0, py - room.y2)
    return math.hypot(dx, dy)


def _door_touches_room(door: Door, room: Room, tol: float) -> bool:
    """Return True if the door segment lies within `tol` of the room rectangle."""
    x1, y1, x2, y2 = door.segment
    cx, cy = door.center
    # Check center and endpoints so doors spanning a wall boundary are caught accurately.
    for px, py in ((cx, cy), (x1, y1), (x2, y2)):
        if _point_to_rect_distance(px, py, room) <= tol:
            return True
    return False


def _point_on_wall(px: float, py: float, wall: Wall, tol: float) -> bool:
    wx1, wy1, wx2, wy2 = wall.x1, wall.y1, wall.x2, wall.y2
    dx = wx2 - wx1
    dy = wy2 - wy1
    seg_len_sq = dx * dx + dy * dy
    if seg_len_sq <= 1e-12:
        return _dist(px, py, wx1, wy1) <= tol
    t = max(0.0, min(1.0, ((px - wx1) * dx + (py - wy1) * dy) / seg_len_sq))
    proj_x = wx1 + t * dx
    proj_y = wy1 + t * dy
    return _dist(px, py, proj_x, proj_y) <= tol


def _is_exterior_door(
    door: Door,
    walls_by_id: dict[str, Wall],
    exterior_walls: list[Wall],
    tol: float,
) -> bool:
    if door.is_exit:
        return True
    if door.wall_id and door.wall_id in walls_by_id:
        if walls_by_id[door.wall_id].kind == "exterior":
            return True
    cx, cy = door.center
    for wall in exterior_walls:
        if _point_on_wall(cx, cy, wall, max(tol, wall.thickness)):
            return True
    return False


def _corridors_adjacent(r1: Room, r2: Room, tol: float) -> bool:
    """Return True if two corridors touch or overlap along a shared edge."""
    # Horizontal overlap and vertical touch, or vertical overlap and horizontal touch
    overlap_x = min(r1.x2, r2.x2) - max(r1.x, r2.x)
    overlap_y = min(r1.y2, r2.y2) - max(r1.y, r2.y)
    touch_x = abs(r1.x2 - r2.x) <= tol or abs(r2.x2 - r1.x) <= tol
    touch_y = abs(r1.y2 - r2.y) <= tol or abs(r2.y2 - r1.y) <= tol
    if overlap_x > tol and touch_y:
        return True
    if overlap_y > tol and touch_x:
        return True
    return False


def build_navigation_graph(plan: FloorPlan, tolerance_m: float = 0.25) -> NavGraph:
    """Build a room/corridor/door/exit navigation graph from a FloorPlan."""
    graph = NavGraph()
    rooms_by_id = {r.id: r for r in plan.rooms}
    walls_by_id = {w.id: w for w in plan.walls}
    exterior_walls = [w for w in plan.walls if w.kind == "exterior"]

    # 1. Add room & corridor nodes
    for room in plan.rooms:
        cx, cy = room.center
        node_kind = "corridor" if room.is_corridor else "room"
        graph.add_node(
            NavNode(
                id=f"room:{room.id}",
                kind=node_kind,
                x=cx,
                y=cy,
                ref_id=room.id,
                label=room.name,
                is_exit=False,
            )
        )

    # 2. Add door nodes and link them to adjacent/connected rooms
    door_is_exit: dict[str, bool] = {}
    for door in plan.doors:
        cx, cy = door.center
        is_exit = _is_exterior_door(door, walls_by_id, exterior_walls, tolerance_m)
        door_is_exit[door.id] = is_exit
        d_node_id = f"door:{door.id}"
        graph.add_node(
            NavNode(
                id=d_node_id,
                kind="exit" if is_exit else "door",
                x=cx,
                y=cy,
                ref_id=door.id,
                label=door.id,
                is_exit=is_exit,
            )
        )

        # Determine connected rooms: explicit `connects` + `room_id` + geometric touch
        connected_room_ids: list[str] = []
        for rid in door.connects:
            if rid in rooms_by_id and rid not in connected_room_ids:
                connected_room_ids.append(rid)
        if door.room_id and door.room_id in rooms_by_id and door.room_id not in connected_room_ids:
            connected_room_ids.append(door.room_id)
        for room in plan.rooms:
            if room.id not in connected_room_ids and _door_touches_room(door, room, tolerance_m):
                connected_room_ids.append(room.id)

        for rid in connected_room_ids:
            room = rooms_by_id[rid]
            rx, ry = room.center
            weight = _dist(rx, ry, cx, cy)
            edge_kind = "exit_link" if is_exit else "door_link"
            graph.add_edge(f"room:{rid}", d_node_id, weight, kind=edge_kind)

    # 3. Add explicit ExitMarker nodes
    for ex in plan.exits:
        ex_node_id = f"exit:{ex.id}"
        graph.add_node(
            NavNode(
                id=ex_node_id,
                kind="exit",
                x=ex.x,
                y=ex.y,
                ref_id=ex.id,
                label=ex.label,
                is_exit=True,
            )
        )
        if ex.door_id and f"door:{ex.door_id}" in graph.nodes:
            dn = graph.nodes[f"door:{ex.door_id}"]
            graph.add_edge(ex_node_id, dn.id, _dist(ex.x, ex.y, dn.x, dn.y), kind="exit_link")
        if ex.room_id and ex.room_id in rooms_by_id:
            room = rooms_by_id[ex.room_id]
            rx, ry = room.center
            graph.add_edge(f"room:{room.id}", ex_node_id, _dist(rx, ry, ex.x, ex.y), kind="exit_link")
        elif not ex.door_id:
            # Snap to nearest touching room
            for room in plan.rooms:
                if _point_to_rect_distance(ex.x, ex.y, room) <= tolerance_m:
                    rx, ry = room.center
                    graph.add_edge(f"room:{room.id}", ex_node_id, _dist(rx, ry, ex.x, ex.y), kind="exit_link")

    # 4. Open connections between rooms/corridors (`open_to` or touching corridors)
    for room in plan.rooms:
        for target_id in room.open_to:
            if target_id in rooms_by_id:
                other = rooms_by_id[target_id]
                w = _dist(room.center[0], room.center[1], other.center[0], other.center[1])
                graph.add_edge(f"room:{room.id}", f"room:{other.id}", w, kind="corridor_link")

    corridors = [r for r in plan.rooms if r.is_corridor]
    for i, c1 in enumerate(corridors):
        for c2 in corridors[i + 1 :]:
            if _corridors_adjacent(c1, c2, tolerance_m):
                w = _dist(c1.center[0], c1.center[1], c2.center[0], c2.center[1])
                graph.add_edge(f"room:{c1.id}", f"room:{c2.id}", w, kind="corridor_link")

    return graph
