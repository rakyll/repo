"""Layered graph layout engine for ASCII flowcharts."""

from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Dict, List, Set, Tuple

from .models import Edge, Graph, Node
from .styles import wrap_label


@dataclass
class BoxPlacement:
    node: Node
    lines: List[str]
    style_name: str
    x: int
    y: int
    width: int
    height: int
    layer: int
    order: int


@dataclass
class LayoutResult:
    boxes: Dict[str, BoxPlacement]
    layers: List[List[str]]
    canvas_width: int
    canvas_height: int
    direction: str


def _break_cycles(node_ids: List[str], edges: List[Edge]) -> List[Tuple[str, str]]:
    """Return DAG edges by removing cycle-forming back-edges via DFS."""
    adj: Dict[str, List[str]] = defaultdict(list)
    for e in edges:
        if e.source != e.target:
            adj[e.source].append(e.target)

    state: Dict[str, int] = {}  # 0=unvisited, 1=visiting, 2=visited
    dag_edges: List[Tuple[str, str]] = []

    def dfs(u: str) -> None:
        state[u] = 1
        for v in adj[u]:
            st = state.get(v, 0)
            if st == 1:
                # Back-edge: skip for layering
                continue
            dag_edges.append((u, v))
            if st == 0:
                dfs(v)
        state[u] = 2

    for nid in node_ids:
        if state.get(nid, 0) == 0:
            dfs(nid)

    return dag_edges


def _assign_layers(node_ids: List[str], dag_edges: List[Tuple[str, str]]) -> Dict[str, int]:
    """Assign longest-path topological layers to nodes."""
    adj: Dict[str, List[str]] = defaultdict(list)
    indeg: Dict[str, int] = {nid: 0 for nid in node_ids}
    for u, v in dag_edges:
        adj[u].append(v)
        indeg[v] += 1

    layer: Dict[str, int] = {nid: 0 for nid in node_ids}
    q = deque([nid for nid in node_ids if indeg[nid] == 0])

    while q:
        u = q.popleft()
        for v in adj[u]:
            if layer[v] < layer[u] + 1:
                layer[v] = layer[u] + 1
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)

    return layer


def _order_layers(
    node_ids: List[str],
    layer_map: Dict[str, int],
    edges: List[Edge],
) -> List[List[str]]:
    """Group nodes by layer and reduce crossings with barycenter sweeps."""
    max_layer = max(layer_map.values(), default=0)
    layers: List[List[str]] = [[] for _ in range(max_layer + 1)]
    for nid in node_ids:
        layers[layer_map[nid]].append(nid)

    preds: Dict[str, List[str]] = defaultdict(list)
    succs: Dict[str, List[str]] = defaultdict(list)
    for e in edges:
        if e.source != e.target:
            preds[e.target].append(e.source)
            succs[e.source].append(e.target)

    pos: Dict[str, int] = {}
    for lyr in layers:
        for idx, nid in enumerate(lyr):
            pos[nid] = idx

    for _ in range(4):
        # Top-down sweep
        for r in range(1, len(layers)):
            def bary_up(nid: str) -> Tuple[float, int]:
                neighbors = [p for p in preds[nid] if layer_map[p] < r]
                if not neighbors:
                    return (float(pos[nid]), pos[nid])
                return (sum(pos[p] for p in neighbors) / len(neighbors), pos[nid])

            layers[r].sort(key=bary_up)
            for idx, nid in enumerate(layers[r]):
                pos[nid] = idx

        # Bottom-up sweep
        for r in range(len(layers) - 2, -1, -1):
            def bary_down(nid: str) -> Tuple[float, int]:
                neighbors = [s for s in succs[nid] if layer_map[s] > r]
                if not neighbors:
                    return (float(pos[nid]), pos[nid])
                return (sum(pos[s] for s in neighbors) / len(neighbors), pos[nid])

            layers[r].sort(key=bary_down)
            for idx, nid in enumerate(layers[r]):
                pos[nid] = idx

    return layers


def compute_layout(graph: Graph) -> LayoutResult:
    """Compute aligned box placements for all nodes in the graph."""
    if not graph.nodes:
        return LayoutResult(
            boxes={},
            layers=[],
            canvas_width=0,
            canvas_height=0,
            direction=graph.direction,
        )

    node_map: Dict[str, Node] = {n.id: n for n in graph.nodes}
    node_ids = [n.id for n in graph.nodes]

    # Measure boxes
    dims: Dict[str, Tuple[List[str], int, int, str]] = {}
    for n in graph.nodes:
        mw = n.max_width if n.max_width is not None else graph.max_width
        lines = wrap_label(n.label, mw)
        inner_w = max((len(line) for line in lines), default=0)
        box_w = max(5, inner_w + 4)
        box_h = len(lines) + 2
        style_name = n.style if n.style is not None else graph.style
        dims[n.id] = (lines, box_w, box_h, style_name)

    dag_edges = _break_cycles(node_ids, graph.edges)
    layer_map = _assign_layers(node_ids, dag_edges)
    layers = _order_layers(node_ids, layer_map, graph.edges)

    boxes: Dict[str, BoxPlacement] = {}
    margin_x = 4
    margin_y = 2

    if graph.direction == "TB":
        h_gap = 6
        v_gap = 5

        layer_widths: List[int] = []
        layer_heights: List[int] = []
        for lyr in layers:
            w_sum = sum(dims[nid][1] for nid in lyr) + h_gap * max(0, len(lyr) - 1)
            h_max = max((dims[nid][2] for nid in lyr), default=0)
            layer_widths.append(w_sum)
            layer_heights.append(h_max)

        max_w = max(layer_widths, default=0)
        cur_y = margin_y
        for r, lyr in enumerate(layers):
            cur_x = margin_x + (max_w - layer_widths[r]) // 2
            lh = layer_heights[r]
            for order, nid in enumerate(lyr):
                lines, bw, bh, style_name = dims[nid]
                y_offset = cur_y + (lh - bh) // 2
                boxes[nid] = BoxPlacement(
                    node=node_map[nid],
                    lines=lines,
                    style_name=style_name,
                    x=cur_x,
                    y=y_offset,
                    width=bw,
                    height=bh,
                    layer=r,
                    order=order,
                )
                cur_x += bw + h_gap
            cur_y += lh + v_gap

        canvas_w = max_w + margin_x * 2
        canvas_h = cur_y - v_gap + margin_y
    else:
        # LR layout
        h_gap = 8
        v_gap = 3

        layer_widths = []
        layer_heights = []
        for lyr in layers:
            w_max = max((dims[nid][1] for nid in lyr), default=0)
            h_sum = sum(dims[nid][2] for nid in lyr) + v_gap * max(0, len(lyr) - 1)
            layer_widths.append(w_max)
            layer_heights.append(h_sum)

        max_h = max(layer_heights, default=0)
        cur_x = margin_x
        for r, lyr in enumerate(layers):
            cur_y = margin_y + (max_h - layer_heights[r]) // 2
            lw = layer_widths[r]
            for order, nid in enumerate(lyr):
                lines, bw, bh, style_name = dims[nid]
                x_offset = cur_x + (lw - bw) // 2
                boxes[nid] = BoxPlacement(
                    node=node_map[nid],
                    lines=lines,
                    style_name=style_name,
                    x=x_offset,
                    y=cur_y,
                    width=bw,
                    height=bh,
                    layer=r,
                    order=order,
                )
                cur_y += bh + v_gap
            cur_x += lw + h_gap

        canvas_w = cur_x - h_gap + margin_x
        canvas_h = max_h + margin_y * 2

    return LayoutResult(
        boxes=boxes,
        layers=layers,
        canvas_width=canvas_w,
        canvas_height=canvas_h,
        direction=graph.direction,
    )
