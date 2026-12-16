"""Egress pathfinding (Dijkstra) and ADA / fire-code compliance checks."""

from __future__ import annotations

import heapq
import math

from .graph import build_navigation_graph
from .models import (
    AnalysisConfig,
    AnalysisReport,
    EgressPath,
    Finding,
    FloorPlan,
    Furniture,
    NavGraph,
    Room,
    TurningCircleResult,
)

_EPS = 1e-6


def _circle_clear_of_furniture(cx: float, cy: float, radius: float, items: list[Furniture]) -> bool:
    r_eff = max(0.0, radius - _EPS)
    r_sq = r_eff * r_eff
    for item in items:
        closest_x = min(max(cx, item.x), item.x2)
        closest_y = min(max(cy, item.y), item.y2)
        dx = cx - closest_x
        dy = cy - closest_y
        if dx * dx + dy * dy < r_sq:
            return False
    return True


def _room_furniture(room: Room, furniture: tuple[Furniture, ...]) -> list[Furniture]:
    items: list[Furniture] = []
    for f in furniture:
        if f.room_id == room.id:
            items.append(f)
        elif f.room_id is None:
            # Check bounding-box overlap
            if f.x < room.x2 and f.x2 > room.x and f.y < room.y2 and f.y2 > room.y:
                items.append(f)
    return items


def check_turning_circle(
    room: Room,
    furniture: tuple[Furniture, ...],
    diameter_m: float,
) -> TurningCircleResult:
    """Check whether a wheelchair turning circle of `diameter_m` fits in `room`."""
    radius = diameter_m / 2.0
    if room.width + _EPS < diameter_m or room.height + _EPS < diameter_m:
        return TurningCircleResult(
            room_id=room.id,
            room_name=room.name,
            is_corridor=room.is_corridor,
            passes=False,
            center=None,
            diameter_m=diameter_m,
        )

    items = _room_furniture(room, furniture)
    cx_mid, cy_mid = room.center
    if not items or _circle_clear_of_furniture(cx_mid, cy_mid, radius, items):
        return TurningCircleResult(
            room_id=room.id,
            room_name=room.name,
            is_corridor=room.is_corridor,
            passes=True,
            center=(cx_mid, cy_mid),
            diameter_m=diameter_m,
        )

    min_x = room.x + radius
    max_x = room.x2 - radius
    min_y = room.y + radius
    max_y = room.y2 - radius

    xs: list[float] = [min_x, max_x, cx_mid]
    ys: list[float] = [min_y, max_y, cy_mid]
    step = 0.1
    x = min_x
    while x < max_x:
        xs.append(x)
        x += step
    y = min_y
    while y < max_y:
        ys.append(y)
        y += step
    for f in items:
        for cand_x in (f.x - radius, f.x2 + radius):
            if min_x - _EPS <= cand_x <= max_x + _EPS:
                xs.append(min(max(cand_x, min_x), max_x))
        for cand_y in (f.y - radius, f.y2 + radius):
            if min_y - _EPS <= cand_y <= max_y + _EPS:
                ys.append(min(max(cand_y, min_y), max_y))

    best_center: tuple[float, float] | None = None
    best_dist_sq = float("inf")
    for px in xs:
        for py in ys:
            if _circle_clear_of_furniture(px, py, radius, items):
                d_sq = (px - cx_mid) ** 2 + (py - cy_mid) ** 2
                if d_sq < best_dist_sq:
                    best_dist_sq = d_sq
                    best_center = (px, py)

    return TurningCircleResult(
        room_id=room.id,
        room_name=room.name,
        is_corridor=room.is_corridor,
        passes=best_center is not None,
        center=best_center,
        diameter_m=diameter_m,
    )


def _compute_shortest_egress_paths(
    plan: FloorPlan,
    graph: NavGraph,
) -> tuple[tuple[EgressPath, ...], tuple[str, ...]]:
    """Run multi-source Dijkstra from all exit nodes to compute shortest egress paths."""
    exit_ids = tuple(
        sorted(nid for nid, node in graph.nodes.items() if node.is_exit)
    )
    dist: dict[str, float] = {nid: float("inf") for nid in graph.nodes}
    next_hop: dict[str, str | None] = {nid: None for nid in graph.nodes}
    nearest_exit: dict[str, str | None] = {nid: None for nid in graph.nodes}

    heap: list[tuple[float, str]] = []
    for eid in exit_ids:
        dist[eid] = 0.0
        nearest_exit[eid] = graph.nodes[eid].ref_id
        heapq.heappush(heap, (0.0, eid))

    while heap:
        d, u = heapq.heappop(heap)
        if d > dist[u]:
            continue
        for v, w in graph.adjacency.get(u, []):
            nd = d + w
            if nd + 1e-12 < dist[v]:
                dist[v] = nd
                next_hop[v] = u
                nearest_exit[v] = nearest_exit[u]
                heapq.heappush(heap, (nd, v))

    paths: list[EgressPath] = []
    for room in plan.rooms:
        start_id = f"room:{room.id}"
        if start_id not in graph.nodes or not math.isfinite(dist.get(start_id, float("inf"))):
            paths.append(
                EgressPath(
                    room_id=room.id,
                    room_name=room.name,
                    is_corridor=room.is_corridor,
                    reachable=False,
                    exit_id=None,
                    distance_m=None,
                    node_path=(),
                    waypoints=(),
                )
            )
            continue

        chain: list[str] = []
        cur: str | None = start_id
        visited: set[str] = set()
        while cur is not None and cur not in visited:
            visited.add(cur)
            chain.append(cur)
            cur = next_hop.get(cur)

        waypoints = tuple((graph.nodes[nid].x, graph.nodes[nid].y) for nid in chain)
        paths.append(
            EgressPath(
                room_id=room.id,
                room_name=room.name,
                is_corridor=room.is_corridor,
                reachable=True,
                exit_id=nearest_exit[start_id],
                distance_m=dist[start_id],
                node_path=tuple(chain),
                waypoints=waypoints,
            )
        )

    return tuple(paths), tuple(graph.nodes[eid].ref_id for eid in exit_ids)


def _detect_dead_end_corridors(
    plan: FloorPlan,
    graph: NavGraph,
    max_dead_end_m: float,
) -> list[Finding]:
    """Flag corridors that form dead-end branches exceeding `max_dead_end_m`."""
    findings: list[Finding] = []
    for room in plan.rooms:
        if not room.is_corridor:
            continue
        node_id = f"room:{room.id}"
        neighbors = [nbr for nbr, _ in graph.adjacency.get(node_id, [])]

        # If a corridor has an exit directly attached, it is not a dead-end.
        if any(graph.nodes[nbr].is_exit for nbr in neighbors):
            continue

        # Check how many distinct non-leaf / exit-capable branches exist from this corridor.
        # A corridor with <= 1 neighbor in the navigation graph is a dead-end stub.
        if len(neighbors) <= 1:
            if not neighbors:
                dead_end_len = room.max_dimension
            else:
                nbr_node = graph.nodes[neighbors[0]]
                if room.width >= room.height:
                    dead_end_len = max(abs(nbr_node.x - room.x), abs(room.x2 - nbr_node.x))
                else:
                    dead_end_len = max(abs(nbr_node.y - room.y), abs(room.y2 - nbr_node.y))
                dead_end_len = min(dead_end_len, room.max_dimension)

            if dead_end_len > max_dead_end_m + _EPS:
                findings.append(
                    Finding(
                        code="DEAD_END_CORRIDOR",
                        severity="error",
                        target_type="corridor",
                        target_id=room.id,
                        message=(
                            f"Dead-end corridor '{room.name}' length {dead_end_len:.2f}m "
                            f"exceeds maximum {max_dead_end_m:.2f}m"
                        ),
                        measured_m=dead_end_len,
                        threshold_m=max_dead_end_m,
                        x=room.center[0],
                        y=room.center[1],
                    )
                )
    return findings


def analyze_floorplan(
    plan: FloorPlan,
    config: AnalysisConfig | None = None,
) -> AnalysisReport:
    """Analyze a normalized FloorPlan for egress paths, clearances, and ADA turning circles."""
    cfg = config or AnalysisConfig()
    graph = build_navigation_graph(plan, tolerance_m=cfg.adjacency_tolerance_m)
    egress_paths, exits = _compute_shortest_egress_paths(plan, graph)

    findings: list[Finding] = []

    # 1. Unreachable rooms & max egress distance
    for ep in egress_paths:
        if not ep.reachable:
            room_obj = next(r for r in plan.rooms if r.id == ep.room_id)
            findings.append(
                Finding(
                    code="UNREACHABLE_EXIT",
                    severity="error",
                    target_type="corridor" if ep.is_corridor else "room",
                    target_id=ep.room_id,
                    message=f"{'Corridor' if ep.is_corridor else 'Room'} '{ep.room_name}' has no walkable path to any exterior exit",
                    x=room_obj.center[0],
                    y=room_obj.center[1],
                )
            )
        elif (
            cfg.max_egress_distance_m is not None
            and ep.distance_m is not None
            and ep.distance_m > cfg.max_egress_distance_m + _EPS
        ):
            room_obj = next(r for r in plan.rooms if r.id == ep.room_id)
            findings.append(
                Finding(
                    code="EGRESS_DISTANCE_EXCEEDED",
                    severity="error",
                    target_type="corridor" if ep.is_corridor else "room",
                    target_id=ep.room_id,
                    message=(
                        f"Egress distance from '{ep.room_name}' ({ep.distance_m:.2f}m) "
                        f"exceeds maximum {cfg.max_egress_distance_m:.2f}m"
                    ),
                    measured_m=ep.distance_m,
                    threshold_m=cfg.max_egress_distance_m,
                    x=room_obj.center[0],
                    y=room_obj.center[1],
                )
            )

    # 2. Narrow doorways
    for door in plan.doors:
        if door.width + _EPS < cfg.min_door_width_m:
            cx, cy = door.center
            findings.append(
                Finding(
                    code="NARROW_DOOR",
                    severity="error",
                    target_type="door",
                    target_id=door.id,
                    message=(
                        f"Door '{door.id}' clear width {door.width * 1000:.0f}mm "
                        f"is below minimum {cfg.min_door_width_m * 1000:.0f}mm"
                    ),
                    measured_m=door.width,
                    threshold_m=cfg.min_door_width_m,
                    x=cx,
                    y=cy,
                )
            )

    # 3. Narrow corridors / hallways
    for room in plan.rooms:
        if room.is_corridor and room.min_dimension + _EPS < cfg.min_corridor_width_m:
            findings.append(
                Finding(
                    code="NARROW_CORRIDOR",
                    severity="error",
                    target_type="corridor",
                    target_id=room.id,
                    message=(
                        f"Corridor '{room.name}' width {room.min_dimension * 1000:.0f}mm "
                        f"is below minimum {cfg.min_corridor_width_m * 1000:.0f}mm"
                    ),
                    measured_m=room.min_dimension,
                    threshold_m=cfg.min_corridor_width_m,
                    x=room.center[0],
                    y=room.center[1],
                )
            )

    # 4. Dead-end corridors
    findings.extend(_detect_dead_end_corridors(plan, graph, cfg.max_dead_end_m))

    # 5. 1500mm wheelchair turning circles
    turning_circles: list[TurningCircleResult] = []
    for room in plan.rooms:
        tc = check_turning_circle(room, plan.furniture, cfg.turning_circle_diameter_m)
        turning_circles.append(tc)
        if not tc.passes:
            findings.append(
                Finding(
                    code="MISSING_TURNING_CIRCLE",
                    severity="error",
                    target_type="corridor" if room.is_corridor else "room",
                    target_id=room.id,
                    message=(
                        f"{'Corridor' if room.is_corridor else 'Room'} '{room.name}' "
                        f"lacks a {cfg.turning_circle_diameter_m * 1000:.0f}mm wheelchair turning circle"
                    ),
                    measured_m=room.min_dimension,
                    threshold_m=cfg.turning_circle_diameter_m,
                    x=room.center[0],
                    y=room.center[1],
                )
            )

    return AnalysisReport(
        title=plan.title,
        source_units=plan.units,
        config=cfg,
        graph=graph,
        egress_paths=egress_paths,
        turning_circles=tuple(turning_circles),
        findings=tuple(findings),
        exits=exits,
    )
