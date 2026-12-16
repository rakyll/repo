"""Orthogonal arrow router using grid A* with turn and crossing penalties."""

import heapq
from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from .layout import BoxPlacement, LayoutResult
from .models import Edge

# Directions: 0=Right, 1=Down, 2=Left, 3=Up
DX = (1, 0, -1, 0)
DY = (0, 1, 0, -1)

ARROW_FOR_DIR = {
    0: "►",
    1: "▼",
    2: "◄",
    3: "▲",
}


@dataclass
class RoutedEdge:
    edge: Edge
    points: List[Tuple[int, int]]
    arrow_pos: Tuple[int, int]
    arrow_char: str
    label_pos: Optional[Tuple[int, int]] = None


def _distribute_ports(count: int, start: int, end: int) -> List[int]:
    """Distribute `count` integer port coordinates evenly in [start, end]."""
    if count <= 0:
        return []
    span = end - start + 1
    if span <= 1:
        return [start] * count
    if count == 1:
        return [start + span // 2]
    result: List[int] = []
    for i in range(count):
        pos = start + round(i * (span - 1) / (count - 1))
        result.append(pos)
    return result


def _assign_ports(
    edges: List[Edge],
    boxes: Dict[str, BoxPlacement],
    direction: str,
) -> List[Tuple[Tuple[int, int], int, Tuple[int, int], int]]:
    """Assign (start_pt, start_dir, end_pt, end_dir) for each edge."""
    # Group outgoing and incoming edges per box side so ports don't collide
    out_groups: Dict[Tuple[str, str], List[int]] = defaultdict(list)
    in_groups: Dict[Tuple[str, str], List[int]] = defaultdict(list)

    edge_sides: List[Tuple[str, str]] = []
    for idx, e in enumerate(edges):
        src = boxes[e.source]
        dst = boxes[e.target]
        if e.source == e.target:
            out_side = "right"
            in_side = "bottom" if src.height >= 3 else "top"
        elif direction == "TB":
            if src.layer < dst.layer:
                out_side = "bottom"
                in_side = "top"
            else:
                out_side = "right"
                in_side = "right" if src.layer == dst.layer else "top"
        else:  # LR
            if src.layer < dst.layer:
                out_side = "right"
                in_side = "left"
            else:
                out_side = "bottom"
                in_side = "bottom" if src.layer == dst.layer else "left"

        edge_sides.append((out_side, in_side))
        out_groups[(e.source, out_side)].append(idx)
        in_groups[(e.target, in_side)].append(idx)

    # Sort edges within each port group by the other endpoint's coordinate to minimize crossings
    out_coords: Dict[int, Tuple[Tuple[int, int], int]] = {}
    in_coords: Dict[int, Tuple[Tuple[int, int], int]] = {}

    for (nid, side), idxs in out_groups.items():
        box = boxes[nid]
        if side in ("top", "bottom"):
            idxs.sort(key=lambda i: boxes[edges[i].target].x + boxes[edges[i].target].width // 2)
            xs = _distribute_ports(len(idxs), box.x + 1, box.x + box.width - 2)
            y = box.y - 1 if side == "top" else box.y + box.height
            d = 3 if side == "top" else 1
            for i, x in zip(idxs, xs):
                out_coords[i] = ((x, y), d)
        else:
            idxs.sort(key=lambda i: boxes[edges[i].target].y + boxes[edges[i].target].height // 2)
            ys = _distribute_ports(len(idxs), box.y + 1, box.y + box.height - 2)
            x = box.x - 1 if side == "left" else box.x + box.width
            d = 2 if side == "left" else 0
            for i, y in zip(idxs, ys):
                out_coords[i] = ((x, y), d)

    for (nid, side), idxs in in_groups.items():
        box = boxes[nid]
        if side in ("top", "bottom"):
            idxs.sort(key=lambda i: boxes[edges[i].source].x + boxes[edges[i].source].width // 2)
            xs = _distribute_ports(len(idxs), box.x + 1, box.x + box.width - 2)
            y = box.y - 1 if side == "top" else box.y + box.height
            d = 1 if side == "top" else 3  # direction entering box
            for i, x in zip(idxs, xs):
                in_coords[i] = ((x, y), d)
        else:
            idxs.sort(key=lambda i: boxes[edges[i].source].y + boxes[edges[i].source].height // 2)
            ys = _distribute_ports(len(idxs), box.y + 1, box.y + box.height - 2)
            x = box.x - 1 if side == "left" else box.x + box.width
            d = 0 if side == "left" else 2
            for i, y in zip(idxs, ys):
                in_coords[i] = ((x, y), d)

    result = []
    for idx in range(len(edges)):
        sp, sd = out_coords[idx]
        ep, ed = in_coords[idx]
        result.append((sp, sd, ep, ed))
    return result


def _astar_route(
    w: int,
    h: int,
    blocked: bytearray,
    halo: bytearray,
    used_h: bytearray,
    used_v: bytearray,
    start: Tuple[int, int],
    start_dir: int,
    goal: Tuple[int, int],
    goal_dir: int,
) -> List[Tuple[int, int]]:
    """Find an orthogonal path from start to goal on a w*h grid."""
    sx, sy = start
    gx, gy = goal
    if start == goal:
        return [start]

    size = w * h
    INF = 10**9
    # dist[idx * 4 + dir]
    dist = [INF] * (size * 4)
    parent = [-1] * (size * 4)

    start_state = (sy * w + sx) * 4 + start_dir
    dist[start_state] = 0
    pq: List[Tuple[int, int, int]] = [(abs(sx - gx) + abs(sy - gy), 0, start_state)]

    goal_state = -1
    expansions = 0
    max_expansions = 60000

    while pq:
        _, g_cost, state = heapq.heappop(pq)
        if g_cost > dist[state]:
            continue
        cell = state >> 2
        d = state & 3
        cx = cell % w
        cy = cell // w

        if cx == gx and cy == gy and d == goal_dir:
            goal_state = state
            break

        expansions += 1
        if expansions > max_expansions:
            break

        for nd in range(4):
            nx = cx + DX[nd]
            ny = cy + DY[nd]
            if nx < 0 or nx >= w or ny < 0 or ny >= h:
                continue
            if nx == gx and ny == gy and nd != goal_dir:
                continue
            ncell = ny * w + nx
            if blocked[ncell] and not (nx == gx and ny == gy):
                continue

            step_cost = 1
            if nd != d:
                step_cost += 8
            if halo[ncell] and not (nx == gx and ny == gy) and not (nx == sx and ny == sy):
                step_cost += 6

            is_horiz = nd in (0, 2)
            if is_horiz:
                if used_h[ncell]:
                    step_cost += 22
                elif used_v[ncell]:
                    step_cost += 12
            else:
                if used_v[ncell]:
                    step_cost += 22
                elif used_h[ncell]:
                    step_cost += 12

            ng = g_cost + step_cost
            nstate = ncell * 4 + nd
            if ng < dist[nstate]:
                dist[nstate] = ng
                parent[nstate] = state
                h_cost = abs(nx - gx) + abs(ny - gy)
                heapq.heappush(pq, (ng + h_cost, ng, nstate))

    if goal_state == -1:
        # Fallback simple orthogonal L-path
        pts: List[Tuple[int, int]] = [(sx, sy)]
        cx, cy = sx, sy
        while cx != gx:
            cx += 1 if gx > cx else -1
            pts.append((cx, cy))
        while cy != gy:
            cy += 1 if gy > cy else -1
            pts.append((cx, cy))
        return pts

    rev: List[Tuple[int, int]] = []
    cur = goal_state
    while cur != -1:
        cell = cur >> 2
        rev.append((cell % w, cell // w))
        cur = parent[cur]
    rev.reverse()
    return rev


def route_edges(edges: List[Edge], layout: LayoutResult) -> List[RoutedEdge]:
    """Route all edges orthogonally around boxes."""
    if not edges or not layout.boxes:
        return []

    w = layout.canvas_width
    h = layout.canvas_height
    blocked = bytearray(w * h)
    halo = bytearray(w * h)

    for box in layout.boxes.values():
        for by in range(box.y, box.y + box.height):
            row_off = by * w
            for bx in range(box.x, box.x + box.width):
                blocked[row_off + bx] = 1
        for hy in range(max(0, box.y - 1), min(h, box.y + box.height + 1)):
            row_off = hy * w
            for hx in range(max(0, box.x - 1), min(w, box.x + box.width + 1)):
                halo[row_off + hx] = 1

    ports = _assign_ports(edges, layout.boxes, layout.direction)
    used_h = bytearray(w * h)
    used_v = bytearray(w * h)

    routed: List[RoutedEdge] = []
    for edge, (sp, sd, ep, ed) in zip(edges, ports):
        pts = _astar_route(w, h, blocked, halo, used_h, used_v, sp, sd, ep, ed)

        for idx in range(len(pts) - 1):
            x1, y1 = pts[idx]
            x2, y2 = pts[idx + 1]
            if x1 != x2:
                used_h[y1 * w + x1] = 1
                used_h[y2 * w + x2] = 1
            else:
                used_v[y1 * w + x1] = 1
                used_v[y2 * w + x2] = 1

        arrow_char = ARROW_FOR_DIR[ed]
        routed.append(
            RoutedEdge(
                edge=edge,
                points=pts,
                arrow_pos=ep,
                arrow_char=arrow_char,
            )
        )

    return routed
