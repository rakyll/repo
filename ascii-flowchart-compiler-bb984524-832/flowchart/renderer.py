"""UTF-8 box-drawing renderer for laid-out and routed flowcharts."""

from typing import Dict, List, Optional, Tuple

from .errors import ValidationError
from .layout import BoxPlacement, compute_layout
from .models import Graph
from .parser import parse_spec
from .router import RoutedEdge, route_edges
from .styles import BOX_STYLES, VALID_DIRECTIONS, VALID_STYLES

# Bitmask: N=1, E=2, S=4, W=8
_N, _E, _S, _W = 1, 2, 4, 8

_MASK_TO_CHAR: Dict[int, str] = {
    _E | _W: "─",
    _N | _S: "│",
    _E: "─",
    _W: "─",
    _N: "│",
    _S: "│",
    _S | _E: "┌",
    _S | _W: "┐",
    _N | _E: "└",
    _N | _W: "┘",
    _N | _S | _E | _W: "┼",
    _N | _S | _E: "├",
    _N | _S | _W: "┤",
    _E | _W | _S: "┬",
    _E | _W | _N: "┴",
}


def _dir_mask(dx: int, dy: int) -> int:
    if dx == 1:
        return _E
    if dx == -1:
        return _W
    if dy == 1:
        return _S
    if dy == -1:
        return _N
    return 0


def _draw_box(grid: List[List[str]], box: BoxPlacement) -> None:
    st = BOX_STYLES[box.style_name]
    x, y, w, h = box.x, box.y, box.width, box.height
    inner_w = w - 2

    # Top border
    grid[y][x] = st.top_left
    for cx in range(x + 1, x + w - 1):
        grid[y][cx] = st.horizontal
    grid[y][x + w - 1] = st.top_right

    # Content lines
    for row_idx in range(h - 2):
        cy = y + 1 + row_idx
        grid[cy][x] = st.vertical
        text = box.lines[row_idx] if row_idx < len(box.lines) else ""
        centered = text.center(inner_w)
        for i, ch in enumerate(centered):
            grid[cy][x + 1 + i] = ch
        grid[cy][x + w - 1] = st.vertical

    # Bottom border
    grid[y + h - 1][x] = st.bottom_left
    for cx in range(x + 1, x + w - 1):
        grid[y + h - 1][cx] = st.horizontal
    grid[y + h - 1][x + w - 1] = st.bottom_right


def _place_edge_label(
    grid: List[List[str]],
    routed: RoutedEdge,
    box_mask: List[List[bool]],
) -> None:
    label = routed.edge.label
    if not label:
        return
    text = f" {label} "
    pts = routed.points
    if not pts:
        return

    h = len(grid)
    w = len(grid[0]) if h else 0
    mid_idx = len(pts) // 2
    mx, my = pts[mid_idx]

    # Try candidate positions near midpoint (on-path or adjacent)
    candidates: List[Tuple[int, int]] = [
        (mx - len(text) // 2, my),
        (mx + 1, my),
        (mx - len(text) // 2, my - 1),
        (mx - len(text) // 2, my + 1),
    ]

    for start_x, row_y in candidates:
        if row_y < 0 or row_y >= h:
            continue
        if start_x < 0 or start_x + len(text) > w:
            continue
        if any(box_mask[row_y][start_x + i] for i in range(len(text))):
            continue
        # Avoid overwriting arrowheads
        if any(
            (start_x + i, row_y) == routed.arrow_pos
            or grid[row_y][start_x + i] in ("▼", "▲", "►", "◄")
            for i in range(len(text))
        ):
            continue
        for i, ch in enumerate(text):
            grid[row_y][start_x + i] = ch
        return


def render_graph(graph: Graph) -> str:
    """Lay out, route, and render a Graph into a UTF-8 box-drawing string."""
    layout = compute_layout(graph)
    if not layout.boxes:
        return ""

    w = layout.canvas_width
    h = layout.canvas_height
    grid: List[List[str]] = [[" " for _ in range(w)] for _ in range(h)]
    edge_masks: List[List[int]] = [[0 for _ in range(w)] for _ in range(h)]
    box_mask: List[List[bool]] = [[False for _ in range(w)] for _ in range(h)]

    for box in layout.boxes.values():
        for by in range(box.y, box.y + box.height):
            for bx in range(box.x, box.x + box.width):
                box_mask[by][bx] = True

    routed_edges = route_edges(graph.edges, layout)

    # Accumulate orthogonal segment masks
    for re_item in routed_edges:
        pts = re_item.points
        for i in range(len(pts) - 1):
            x1, y1 = pts[i]
            x2, y2 = pts[i + 1]
            dx, dy = x2 - x1, y2 - y1
            edge_masks[y1][x1] |= _dir_mask(dx, dy)
            edge_masks[y2][x2] |= _dir_mask(-dx, -dy)

    for y in range(h):
        for x in range(w):
            m = edge_masks[y][x]
            if m:
                grid[y][x] = _MASK_TO_CHAR.get(m, "┼")

    # Place arrowheads
    for re_item in routed_edges:
        ax, ay = re_item.arrow_pos
        if 0 <= ay < h and 0 <= ax < w:
            grid[ay][ax] = re_item.arrow_char

    # Draw boxes on top
    for box in layout.boxes.values():
        _draw_box(grid, box)

    # Place edge labels
    for re_item in routed_edges:
        if re_item.edge.label:
            _place_edge_label(grid, re_item, box_mask)

    lines = ["".join(row).rstrip() for row in grid]
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines)


def compile_flowchart(
    spec: str,
    fmt: str = "auto",
    direction: Optional[str] = None,
    style: Optional[str] = None,
    max_width: Optional[int] = None,
) -> str:
    """Parse, optionally override options, and render a flowchart specification."""
    graph = parse_spec(spec, fmt=fmt)

    if direction is not None:
        d = direction.upper()
        if d not in VALID_DIRECTIONS:
            raise ValidationError(
                f"Invalid direction '{direction}'. Expected one of: {', '.join(VALID_DIRECTIONS)}"
            )
        graph.direction = d

    if style is not None:
        s = style.lower()
        if s not in VALID_STYLES:
            raise ValidationError(
                f"Invalid box style '{style}'. Expected one of: {', '.join(VALID_STYLES)}"
            )
        graph.style = s

    if max_width is not None:
        if max_width < 1:
            raise ValidationError(f"Invalid max_width '{max_width}'. Must be a positive integer.")
        graph.max_width = max_width

    return render_graph(graph)
