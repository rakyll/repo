"""Deterministic 2D floorplan layout solver using BSP partitioning and local search."""

from __future__ import annotations

from dataclasses import dataclass
import math
import random
from typing import Any

from .errors import InfeasibleLayoutError
from .models import (
    Door,
    LayoutResult,
    LayoutSpec,
    PlacedRoom,
    RoomSpec,
    WallSegment,
    Window,
)

EPS = 1e-6


@dataclass
class _Leaf:
    room_idx: int


@dataclass
class _Split:
    axis: str  # "V" (left/right) or "H" (top/bottom)
    left: _Node
    right: _Node


_Node = _Leaf | _Split


def _clone_tree(node: _Node) -> _Node:
    if isinstance(node, _Leaf):
        return _Leaf(node.room_idx)
    return _Split(node.axis, _clone_tree(node.left), _clone_tree(node.right))


def _collect_leaves(node: _Node, out: list[_Leaf]) -> None:
    if isinstance(node, _Leaf):
        out.append(node)
    else:
        _collect_leaves(node.left, out)
        _collect_leaves(node.right, out)


def _collect_splits(node: _Node, out: list[_Split]) -> None:
    if isinstance(node, _Split):
        out.append(node)
        _collect_splits(node.left, out)
        _collect_splits(node.right, out)


def _subtree_area(node: _Node, areas: list[float]) -> float:
    if isinstance(node, _Leaf):
        return areas[node.room_idx]
    return _subtree_area(node.left, areas) + _subtree_area(node.right, areas)


def _build_balanced_tree(
    indices: list[int],
    areas: list[float],
    w: float,
    h: float,
) -> _Node:
    if len(indices) == 1:
        return _Leaf(indices[0])

    total = sum(areas[i] for i in indices)
    half = total * 0.5
    acc = 0.0
    split_pos = 1
    best_diff = float("inf")
    for k in range(1, len(indices)):
        acc += areas[indices[k - 1]]
        diff = abs(acc - half)
        if diff < best_diff:
            best_diff = diff
            split_pos = k

    left_idx = indices[:split_pos]
    right_idx = indices[split_pos:]
    left_area = sum(areas[i] for i in left_idx)
    ratio = left_area / total if total > 0 else 0.5

    axis = "V" if w >= h else "H"
    if axis == "V":
        lw, lh = w * ratio, h
        rw, rh = w - lw, h
    else:
        lw, lh = w, h * ratio
        rw, rh = w, h - lh

    return _Split(
        axis=axis,
        left=_build_balanced_tree(left_idx, areas, lw, lh),
        right=_build_balanced_tree(right_idx, areas, rw, rh),
    )


def _build_strip_tree(
    indices: list[int],
    areas: list[float],
    primary_axis: str,
) -> _Node:
    """Build a 2-row or 2-column strip BSP tree."""
    if len(indices) == 1:
        return _Leaf(indices[0])
    if len(indices) == 2:
        return _Split(primary_axis, _Leaf(indices[0]), _Leaf(indices[1]))

    total = sum(areas[i] for i in indices)
    half = total * 0.5
    acc = 0.0
    split_pos = 1
    best_diff = float("inf")
    for k in range(1, len(indices)):
        acc += areas[indices[k - 1]]
        diff = abs(acc - half)
        if diff < best_diff:
            best_diff = diff
            split_pos = k

    sub_axis = "V" if primary_axis == "H" else "H"

    def _chain(sub: list[int]) -> _Node:
        if len(sub) == 1:
            return _Leaf(sub[0])
        return _Split(sub_axis, _Leaf(sub[0]), _chain(sub[1:]))

    return _Split(
        axis=primary_axis,
        left=_chain(indices[:split_pos]),
        right=_chain(indices[split_pos:]),
    )


def _layout_rects(
    node: _Node,
    x: float,
    y: float,
    w: float,
    h: float,
    areas: list[float],
    out: list[tuple[float, float, float, float]],
) -> None:
    if isinstance(node, _Leaf):
        out[node.room_idx] = (x, y, w, h)
        return

    a_left = _subtree_area(node.left, areas)
    a_right = _subtree_area(node.right, areas)
    a_total = a_left + a_right
    ratio = (a_left / a_total) if a_total > 0 else 0.5

    if node.axis == "V":
        w_left = w * ratio
        w_right = w - w_left
        _layout_rects(node.left, x, y, w_left, h, areas, out)
        _layout_rects(node.right, x + w_left, y, w_right, h, areas, out)
    else:
        h_left = h * ratio
        h_right = h - h_left
        _layout_rects(node.left, x, y, w, h_left, areas, out)
        _layout_rects(node.right, x, y + h_left, w, h_right, areas, out)


def _shared_wall_length(
    r1: tuple[float, float, float, float],
    r2: tuple[float, float, float, float],
) -> float:
    x1, y1, w1, h1 = r1
    x2, y2, w2, h2 = r2
    rx1, ry1 = x1 + w1, y1 + h1
    rx2, ry2 = x2 + w2, y2 + h2

    if abs(rx1 - x2) < EPS or abs(rx2 - x1) < EPS:
        return max(0.0, min(ry1, ry2) - max(y1, y2))
    if abs(ry1 - y2) < EPS or abs(ry2 - y1) < EPS:
        return max(0.0, min(rx1, rx2) - max(x1, x2))
    return 0.0


def _exterior_wall_length(
    r: tuple[float, float, float, float],
    fp_w: float,
    fp_h: float,
) -> float:
    x, y, w, h = r
    total = 0.0
    if abs(x) < EPS:
        total += h
    if abs((x + w) - fp_w) < EPS:
        total += h
    if abs(y) < EPS:
        total += w
    if abs((y + h) - fp_h) < EPS:
        total += w
    return total


def _score_layout(
    rects: list[tuple[float, float, float, float]],
    rooms: list[RoomSpec],
    adj_indices: list[tuple[int, int]],
    fp_w: float,
    fp_h: float,
    min_door_len: float,
    min_window_len: float,
) -> float:
    cost = 0.0

    # Adjacency satisfaction
    for i, j in adj_indices:
        shared = _shared_wall_length(rects[i], rects[j])
        if shared + EPS < min_door_len:
            cost += 1000.0 + (min_door_len - shared) * 50.0
        else:
            cost -= min(shared, 4.0) * 0.5

    # Exterior wall satisfaction
    for idx, room in enumerate(rooms):
        if room.needs_exterior_wall or room.min_windows > 0:
            ext_len = _exterior_wall_length(rects[idx], fp_w, fp_h)
            needed = max(1, room.min_windows) * min_window_len
            if ext_len + EPS < min_window_len:
                cost += 1000.0 + (min_window_len - ext_len) * 50.0
            elif ext_len + EPS < needed:
                cost += 200.0 + (needed - ext_len) * 10.0

    # Aspect ratio penalty
    for _, _, w, h in rects:
        if w <= EPS or h <= EPS:
            cost += 5000.0
        else:
            ar = max(w / h, h / w)
            if ar > 2.5:
                cost += (ar - 2.5) ** 2 * 10.0
            else:
                cost += (ar - 1.0) * 0.2

    return cost


def _allocate_areas(spec: LayoutSpec) -> tuple[list[float], float, float]:
    fp_w = spec.footprint.width
    fp_h = spec.footprint.height
    fp_area = spec.footprint.area

    total_min = sum(r.min_area for r in spec.rooms)
    total_target = sum(r.target_area for r in spec.rooms)

    if total_min > fp_area + EPS:
        raise InfeasibleLayoutError(
            f"Total minimum room area ({total_min:.2f}) exceeds footprint area ({fp_area:.2f})."
        )

    if total_target <= fp_area + EPS:
        areas = [r.target_area for r in spec.rooms]
        if abs(total_target - fp_area) <= EPS:
            return areas, fp_w, fp_h
        # Pack into full width, proportional height so 3 exterior sides (west, east, north) are available.
        w_eff = fp_w
        h_eff = total_target / fp_w
        return areas, w_eff, h_eff

    # Scale down between min_area and target_area to fit footprint_area
    slack = total_target - total_min
    needed = fp_area - total_min
    alpha = (needed / slack) if slack > EPS else 0.0
    areas = [r.min_area + (r.target_area - r.min_area) * alpha for r in spec.rooms]
    return areas, fp_w, fp_h


def _candidate_orderings(
    rooms: list[RoomSpec],
    adj_indices: list[tuple[int, int]],
) -> list[list[int]]:
    n = len(rooms)
    base = list(range(n))

    # Degree map for adjacency BFS
    neighbors: dict[int, list[int]] = {i: [] for i in range(n)}
    for a, b in adj_indices:
        neighbors[a].append(b)
        neighbors[b].append(a)
    for k in neighbors:
        neighbors[k].sort(key=lambda idx: (-len(neighbors[idx]), -rooms[idx].target_area, idx))

    # BFS ordering from highest-degree room
    start = max(range(n), key=lambda idx: (len(neighbors[idx]), rooms[idx].target_area, -idx))
    bfs_order: list[int] = []
    visited = {start}
    queue = [start]
    while queue:
        cur = queue.pop(0)
        bfs_order.append(cur)
        for nxt in neighbors[cur]:
            if nxt not in visited:
                visited.add(nxt)
                queue.append(nxt)
    for i in range(n):
        if i not in visited:
            bfs_order.append(i)

    by_area_desc = sorted(base, key=lambda i: (-rooms[i].target_area, i))
    by_ext_first = sorted(
        base,
        key=lambda i: (not (rooms[i].needs_exterior_wall or rooms[i].min_windows > 0), -rooms[i].target_area, i),
    )

    orderings = [base, bfs_order, by_area_desc, by_ext_first]
    unique: list[list[int]] = []
    seen: set[tuple[int, ...]] = set()
    for ord_list in orderings:
        key = tuple(ord_list)
        if key not in seen:
            seen.add(key)
            unique.append(ord_list)
    return unique


def _optimize_tree(
    spec: LayoutSpec,
    areas: list[float],
    w_eff: float,
    h_eff: float,
    adj_indices: list[tuple[int, int]],
    min_door_len: float,
    min_window_len: float,
) -> tuple[_Node, list[tuple[float, float, float, float]]]:
    n = len(spec.rooms)
    fp_w = spec.footprint.width
    fp_h = spec.footprint.height

    if n == 1:
        tree: _Node = _Leaf(0)
        rects = [(0.0, 0.0, w_eff, h_eff)]
        return tree, rects

    candidates: list[_Node] = []
    for ord_list in _candidate_orderings(spec.rooms, adj_indices):
        candidates.append(_build_balanced_tree(ord_list, areas, w_eff, h_eff))
        candidates.append(_build_strip_tree(ord_list, areas, "H"))
        candidates.append(_build_strip_tree(ord_list, areas, "V"))

    best_tree = candidates[0]
    best_rects: list[tuple[float, float, float, float]] = [(0.0, 0.0, 0.0, 0.0)] * n
    _layout_rects(best_tree, 0.0, 0.0, w_eff, h_eff, areas, best_rects)
    best_cost = _score_layout(
        best_rects, spec.rooms, adj_indices, fp_w, fp_h, min_door_len, min_window_len
    )

    for cand in candidates[1:]:
        rects = [(0.0, 0.0, 0.0, 0.0)] * n
        _layout_rects(cand, 0.0, 0.0, w_eff, h_eff, areas, rects)
        cost = _score_layout(
            rects, spec.rooms, adj_indices, fp_w, fp_h, min_door_len, min_window_len
        )
        if cost < best_cost:
            best_cost = cost
            best_tree = cand
            best_rects = rects

    # Deterministic local search (fixed seed)
    rng = random.Random(42)
    current_tree = _clone_tree(best_tree)
    current_cost = best_cost

    iterations = min(600, max(150, n * 60))
    for step in range(iterations):
        trial_tree = _clone_tree(current_tree)
        leaves: list[_Leaf] = []
        splits: list[_Split] = []
        _collect_leaves(trial_tree, leaves)
        _collect_splits(trial_tree, splits)

        move = step % 3
        if move == 0 and len(leaves) >= 2:
            a_leaf, b_leaf = rng.sample(leaves, 2)
            a_leaf.room_idx, b_leaf.room_idx = b_leaf.room_idx, a_leaf.room_idx
        elif move == 1 and splits:
            sp = rng.choice(splits)
            sp.axis = "H" if sp.axis == "V" else "V"
        elif splits:
            sp = rng.choice(splits)
            sp.left, sp.right = sp.right, sp.left

        trial_rects = [(0.0, 0.0, 0.0, 0.0)] * n
        _layout_rects(trial_tree, 0.0, 0.0, w_eff, h_eff, areas, trial_rects)
        trial_cost = _score_layout(
            trial_rects, spec.rooms, adj_indices, fp_w, fp_h, min_door_len, min_window_len
        )

        temp = max(0.05, 5.0 * (1.0 - step / iterations))
        if trial_cost < current_cost or (
            trial_cost - current_cost < 50.0
            and rng.random() < math.exp(-(trial_cost - current_cost) / temp)
        ):
            current_tree = trial_tree
            current_cost = trial_cost
            if trial_cost < best_cost:
                best_cost = trial_cost
                best_tree = _clone_tree(trial_tree)
                best_rects = trial_rects

    return best_tree, best_rects


def _default_opening_sizes(units: str, fp_w: float, fp_h: float) -> tuple[float, float, float, float]:
    """Return (default_door_w, min_door_len, default_window_w, min_window_len)."""
    u = units.lower()
    if u in ("ft", "feet", "foot"):
        door_w, win_w = 3.0, 4.0
    elif u in ("cm", "centimeter", "centimeters"):
        door_w, win_w = 90.0, 120.0
    elif u in ("mm", "millimeter", "millimeters"):
        door_w, win_w = 900.0, 1200.0
    else:
        door_w, win_w = 0.9, 1.2

    min_dim = min(fp_w, fp_h)
    door_w = min(door_w, min_dim * 0.4)
    win_w = min(win_w, min_dim * 0.4)
    min_door_len = min(door_w * 0.55, min_dim * 0.1)
    min_win_len = min(win_w * 0.55, min_dim * 0.1)
    return door_w, max(min_door_len, 1e-3), win_w, max(min_win_len, 1e-3)


def _extract_walls(
    placed_rooms: list[PlacedRoom],
    fp_w: float,
    fp_h: float,
) -> tuple[list[WallSegment], list[tuple[WallSegment, str]]]:
    walls: list[WallSegment] = []
    ext_wall_sides: list[tuple[WallSegment, str]] = []
    wall_counter = 1

    n = len(placed_rooms)
    for i in range(n):
        r1 = placed_rooms[i]
        for j in range(i + 1, n):
            r2 = placed_rooms[j]
            # Vertical shared wall
            if abs(r1.x2 - r2.x) < EPS or abs(r2.x2 - r1.x) < EPS:
                wx = r1.x2 if abs(r1.x2 - r2.x) < EPS else r2.x2
                y_start = max(r1.y, r2.y)
                y_end = min(r1.y2, r2.y2)
                if y_end - y_start > EPS:
                    walls.append(
                        WallSegment(
                            id=f"w_{wall_counter}",
                            x1=wx,
                            y1=y_start,
                            x2=wx,
                            y2=y_end,
                            length=y_end - y_start,
                            exterior=False,
                            room_ids=(r1.id, r2.id),
                        )
                    )
                    wall_counter += 1
            # Horizontal shared wall
            elif abs(r1.y2 - r2.y) < EPS or abs(r2.y2 - r1.y) < EPS:
                wy = r1.y2 if abs(r1.y2 - r2.y) < EPS else r2.y2
                x_start = max(r1.x, r2.x)
                x_end = min(r1.x2, r2.x2)
                if x_end - x_start > EPS:
                    walls.append(
                        WallSegment(
                            id=f"w_{wall_counter}",
                            x1=x_start,
                            y1=wy,
                            x2=x_end,
                            y2=wy,
                            length=x_end - x_start,
                            exterior=False,
                            room_ids=(r1.id, r2.id),
                        )
                    )
                    wall_counter += 1

    # Exterior walls
    for r in placed_rooms:
        candidates: list[tuple[str, float, float, float, float]] = []
        if abs(r.y) < EPS:
            candidates.append(("north", r.x, 0.0, r.x2, 0.0))
        if abs(r.y2 - fp_h) < EPS:
            candidates.append(("south", r.x, fp_h, r.x2, fp_h))
        if abs(r.x) < EPS:
            candidates.append(("west", 0.0, r.y, 0.0, r.y2))
        if abs(r.x2 - fp_w) < EPS:
            candidates.append(("east", fp_w, r.y, fp_w, r.y2))

        for side, x1, y1, x2, y2 in candidates:
            length = math.hypot(x2 - x1, y2 - y1)
            if length > EPS:
                seg = WallSegment(
                    id=f"w_{wall_counter}",
                    x1=x1,
                    y1=y1,
                    x2=x2,
                    y2=y2,
                    length=length,
                    exterior=True,
                    room_ids=(r.id,),
                )
                walls.append(seg)
                ext_wall_sides.append((seg, side))
                wall_counter += 1

    return walls, ext_wall_sides


def solve_layout(spec: LayoutSpec) -> LayoutResult:
    """Solve a deterministic 2D floorplan layout for the given LayoutSpec."""
    fp_w = spec.footprint.width
    fp_h = spec.footprint.height
    room_index = {r.id: idx for idx, r in enumerate(spec.rooms)}
    adj_indices = [(room_index[a], room_index[b]) for a, b in spec.adjacencies]

    door_w, min_door_len, win_w, min_win_len = _default_opening_sizes(
        spec.footprint.units, fp_w, fp_h
    )
    areas, w_eff, h_eff = _allocate_areas(spec)

    _, rects = _optimize_tree(
        spec, areas, w_eff, h_eff, adj_indices, min_door_len, min_win_len
    )

    placed_rooms: list[PlacedRoom] = []
    for idx, r_spec in enumerate(spec.rooms):
        x, y, w, h = rects[idx]
        placed_rooms.append(
            PlacedRoom(
                id=r_spec.id,
                name=r_spec.name,
                type=r_spec.type,
                x=x,
                y=y,
                width=w,
                height=h,
                area=w * h,
                target_area=r_spec.target_area,
                min_area=r_spec.min_area,
                color=r_spec.color,
            )
        )

    walls, ext_wall_sides = _extract_walls(placed_rooms, fp_w, fp_h)

    # Place doors for requested adjacencies
    doors: list[Door] = []
    door_counter = 1
    placed_door_pairs: set[tuple[str, str]] = set()
    for a, b in spec.adjacencies:
        pair = (a, b) if a < b else (b, a)
        shared_walls = [
            w for w in walls if not w.exterior and set(w.room_ids) == {a, b}
        ]
        if not shared_walls:
            continue
        best_wall = max(shared_walls, key=lambda w: w.length)
        if best_wall.length + EPS < min_door_len:
            continue

        actual_door_w = min(door_w, best_wall.length * 0.7)
        cx = (best_wall.x1 + best_wall.x2) * 0.5
        cy = (best_wall.y1 + best_wall.y2) * 0.5
        horizontal = abs(best_wall.y1 - best_wall.y2) < EPS
        if horizontal:
            dx1, dy1 = cx - actual_door_w * 0.5, cy
            dx2, dy2 = cx + actual_door_w * 0.5, cy
            orientation = "horizontal"
        else:
            dx1, dy1 = cx, cy - actual_door_w * 0.5
            dx2, dy2 = cx, cy + actual_door_w * 0.5
            orientation = "vertical"

        doors.append(
            Door(
                id=f"d_{door_counter}",
                x=cx,
                y=cy,
                x1=dx1,
                y1=dy1,
                x2=dx2,
                y2=dy2,
                width=actual_door_w,
                orientation=orientation,
                wall_id=best_wall.id,
                rooms=pair,
            )
        )
        placed_door_pairs.add(pair)
        door_counter += 1

    # Place exterior windows
    windows: list[Window] = []
    win_counter = 1
    windows_per_room: dict[str, int] = {r.id: 0 for r in spec.rooms}

    for r_spec in spec.rooms:
        req_windows = r_spec.min_windows if r_spec.min_windows > 0 else (1 if r_spec.needs_exterior_wall else 0)
        if req_windows <= 0:
            continue
        room_ext = [
            (seg, side) for seg, side in ext_wall_sides if seg.room_ids == (r_spec.id,)
        ]
        room_ext.sort(key=lambda item: -item[0].length)
        if not room_ext:
            continue

        # Distribute requested windows across available exterior walls
        placed_for_room = 0
        # First pass: 1 per wall segment if multiple walls, else multiple on longest wall
        seg, side = room_ext[0]
        if seg.length + EPS < min_win_len:
            continue

        for k in range(req_windows):
            target_seg, target_side = room_ext[k % len(room_ext)]
            if target_seg.length + EPS < min_win_len:
                continue
            slot_count = sum(1 for idx_k in range(req_windows) if idx_k % len(room_ext) == (k % len(room_ext)))
            slot_idx = k // len(room_ext)
            actual_win_w = min(win_w, (target_seg.length / slot_count) * 0.7)
            if actual_win_w + EPS < min_win_len * 0.5:
                continue

            t = (slot_idx + 0.5) / slot_count
            cx = target_seg.x1 + (target_seg.x2 - target_seg.x1) * t
            cy = target_seg.y1 + (target_seg.y2 - target_seg.y1) * t
            horizontal = abs(target_seg.y1 - target_seg.y2) < EPS
            if horizontal:
                wx1, wy1 = cx - actual_win_w * 0.5, cy
                wx2, wy2 = cx + actual_win_w * 0.5, cy
                orientation = "horizontal"
            else:
                wx1, wy1 = cx, cy - actual_win_w * 0.5
                wx2, wy2 = cx, cy + actual_win_w * 0.5
                orientation = "vertical"

            windows.append(
                Window(
                    id=f"win_{win_counter}",
                    x=cx,
                    y=cy,
                    x1=wx1,
                    y1=wy1,
                    x2=wx2,
                    y2=wy2,
                    width=actual_win_w,
                    orientation=orientation,
                    side=target_side,
                    wall_id=target_seg.id,
                    room_id=r_spec.id,
                )
            )
            win_counter += 1
            placed_for_room += 1

        windows_per_room[r_spec.id] = placed_for_room

    compliance_report = _build_compliance_report(
        spec, placed_rooms, walls, placed_door_pairs, windows_per_room, min_door_len
    )

    return LayoutResult(
        units=spec.footprint.units,
        footprint=spec.footprint,
        rooms=placed_rooms,
        walls=walls,
        doors=doors,
        windows=windows,
        compliance_report=compliance_report,
    )


def _build_compliance_report(
    spec: LayoutSpec,
    placed_rooms: list[PlacedRoom],
    walls: list[WallSegment],
    placed_door_pairs: set[tuple[str, str]],
    windows_per_room: dict[str, int],
    min_door_len: float,
) -> dict[str, Any]:
    fp_w = spec.footprint.width
    fp_h = spec.footprint.height
    violations: list[str] = []

    # 1. Overlap & bounds checks
    overlaps: list[dict[str, Any]] = []
    n = len(placed_rooms)
    for i in range(n):
        r1 = placed_rooms[i]
        if r1.x < -EPS or r1.y < -EPS or r1.x2 > fp_w + EPS or r1.y2 > fp_h + EPS:
            violations.append(f"Room '{r1.id}' extends outside footprint bounds.")
        for j in range(i + 1, n):
            r2 = placed_rooms[j]
            ix = min(r1.x2, r2.x2) - max(r1.x, r2.x)
            iy = min(r1.y2, r2.y2) - max(r1.y, r2.y)
            if ix > EPS and iy > EPS:
                overlap_area = ix * iy
                overlaps.append({"rooms": [r1.id, r2.id], "overlap_area": round(overlap_area, 4)})
                violations.append(f"Rooms '{r1.id}' and '{r2.id}' overlap by {overlap_area:.4f}.")

    # 2. Area checks
    area_checks: list[dict[str, Any]] = []
    area_violations = 0
    for r in placed_rooms:
        meets_min = r.area + 1e-4 >= r.min_area
        if not meets_min:
            area_violations += 1
            violations.append(
                f"Room '{r.id}' area {r.area:.2f} is below min_area {r.min_area:.2f}."
            )
        area_checks.append(
            {
                "room_id": r.id,
                "actual_area": round(r.area, 4),
                "target_area": round(r.target_area, 4),
                "min_area": round(r.min_area, 4),
                "meets_min": meets_min,
                "delta_from_target": round(r.area - r.target_area, 4),
            }
        )

    # 3. Adjacency checks
    adj_checks: list[dict[str, Any]] = []
    adj_satisfied = 0
    for a, b in spec.adjacencies:
        pair = (a, b) if a < b else (b, a)
        shared_len = max(
            (w.length for w in walls if not w.exterior and set(w.room_ids) == {a, b}),
            default=0.0,
        )
        door_placed = pair in placed_door_pairs
        satisfied = shared_len + EPS >= min_door_len and door_placed
        if satisfied:
            adj_satisfied += 1
        else:
            violations.append(f"Adjacency ('{a}', '{b}') not satisfied (shared wall: {shared_len:.2f}).")
        adj_checks.append(
            {
                "pair": [a, b],
                "satisfied": satisfied,
                "shared_wall_length": round(shared_len, 4),
                "door_placed": door_placed,
            }
        )

    # 4. Exterior wall / window checks
    ext_checks: list[dict[str, Any]] = []
    ext_total = 0
    ext_satisfied = 0
    for r_spec in spec.rooms:
        required = r_spec.needs_exterior_wall or r_spec.min_windows > 0
        if not required:
            continue
        ext_total += 1
        ext_len = sum(
            w.length for w in walls if w.exterior and w.room_ids == (r_spec.id,)
        )
        placed_wins = windows_per_room.get(r_spec.id, 0)
        req_wins = r_spec.min_windows if r_spec.min_windows > 0 else 1
        satisfied = ext_len > EPS and placed_wins >= req_wins
        if satisfied:
            ext_satisfied += 1
        else:
            violations.append(
                f"Room '{r_spec.id}' exterior wall/window requirement not satisfied "
                f"(exterior_wall={ext_len:.2f}, windows={placed_wins}/{req_wins})."
            )
        ext_checks.append(
            {
                "room_id": r_spec.id,
                "required": True,
                "satisfied": satisfied,
                "exterior_wall_length": round(ext_len, 4),
                "windows_placed": placed_wins,
                "windows_required": req_wins,
            }
        )

    compliant = len(violations) == 0
    return {
        "compliant": compliant,
        "summary": {
            "total_rooms": len(spec.rooms),
            "placed_rooms": len(placed_rooms),
            "overlap_count": len(overlaps),
            "area_violations": area_violations,
            "adjacency_satisfied": adj_satisfied,
            "adjacency_total": len(spec.adjacencies),
            "exterior_wall_satisfied": ext_satisfied,
            "exterior_wall_total": ext_total,
        },
        "overlaps": overlaps,
        "areas": area_checks,
        "adjacencies": adj_checks,
        "exterior_walls": ext_checks,
        "violations": violations,
    }
