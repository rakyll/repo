"""Parser and validator for JSON and text node-and-edge flowchart specs."""

import json
import re
from typing import Any, Dict, List, Optional, Tuple

from .errors import ParseError, ValidationError
from .models import Edge, Graph, Node
from .styles import VALID_DIRECTIONS, VALID_STYLES

_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]*$")
_NODE_CMD_RE = re.compile(
    r'^node\s+([A-Za-z_][A-Za-z0-9_.-]*)\s*(?::\s*(.*)|"(.*?)"(?:\s+(.*))?|(.*))?$'
)
_NODE_SHORTHAND_RE = re.compile(r'^([A-Za-z_][A-Za-z0-9_.-]*)\s*:\s*(.+)$')
_EDGE_LABELED_RE = re.compile(
    r'^([A-Za-z_][A-Za-z0-9_.-]*)\s*-\[(.*?)\]->\s*([A-Za-z_][A-Za-z0-9_.-]*)$'
)


def _validate_graph(graph: Graph) -> Graph:
    if graph.direction not in VALID_DIRECTIONS:
        raise ValidationError(
            f"Invalid direction '{graph.direction}'. Expected one of: {', '.join(VALID_DIRECTIONS)}"
        )
    if graph.style not in VALID_STYLES:
        raise ValidationError(
            f"Invalid box style '{graph.style}'. Expected one of: {', '.join(VALID_STYLES)}"
        )
    if not isinstance(graph.max_width, int) or isinstance(graph.max_width, bool) or graph.max_width < 1:
        raise ValidationError(f"Invalid max_width '{graph.max_width}'. Must be a positive integer.")

    seen_ids = set()
    for node in graph.nodes:
        if not isinstance(node.id, str) or not node.id.strip():
            raise ValidationError("Node 'id' must be a non-empty string.")
        if node.id in seen_ids:
            raise ValidationError(f"Duplicate node id '{node.id}'.")
        seen_ids.add(node.id)
        if node.style is not None and node.style not in VALID_STYLES:
            raise ValidationError(
                f"Invalid box style '{node.style}' on node '{node.id}'. "
                f"Expected one of: {', '.join(VALID_STYLES)}"
            )
        if node.max_width is not None:
            if (
                not isinstance(node.max_width, int)
                or isinstance(node.max_width, bool)
                or node.max_width < 1
            ):
                raise ValidationError(
                    f"Invalid max_width '{node.max_width}' on node '{node.id}'. Must be a positive integer."
                )

    for idx, edge in enumerate(graph.edges):
        if edge.source not in seen_ids:
            raise ValidationError(
                f"Invalid node reference in edge #{idx + 1}: unknown source node '{edge.source}'."
            )
        if edge.target not in seen_ids:
            raise ValidationError(
                f"Invalid node reference in edge #{idx + 1}: unknown target node '{edge.target}'."
            )

    return graph


def parse_json(text: str) -> Graph:
    """Parse a JSON flowchart specification into a validated Graph."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ParseError(f"Invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}") from exc

    if not isinstance(data, dict):
        raise ParseError("JSON specification must be an object.")

    direction = str(data.get("direction", "TB")).upper()
    style = str(data.get("style", "single")).lower()
    max_width = data.get("max_width", 24)

    raw_nodes = data.get("nodes")
    if raw_nodes is None:
        raise ParseError("JSON specification must include a 'nodes' field.")

    nodes: List[Node] = []
    if isinstance(raw_nodes, list):
        for i, item in enumerate(raw_nodes):
            if not isinstance(item, dict):
                raise ParseError(f"Node entry #{i + 1} must be an object.")
            if "id" not in item:
                raise ParseError(f"Node entry #{i + 1} is missing required field 'id'.")
            node_id = item["id"]
            if not isinstance(node_id, str):
                raise ValidationError(f"Node entry #{i + 1} 'id' must be a string.")
            label = item.get("label", node_id)
            if not isinstance(label, str):
                label = str(label)
            node_style = item.get("style")
            if node_style is not None:
                node_style = str(node_style).lower()
            node_max_width = item.get("max_width")
            nodes.append(
                Node(
                    id=node_id,
                    label=label,
                    style=node_style,
                    max_width=node_max_width,
                )
            )
    elif isinstance(raw_nodes, dict):
        for node_id, val in raw_nodes.items():
            if isinstance(val, dict):
                label = val.get("label", node_id)
                node_style = val.get("style")
                if node_style is not None:
                    node_style = str(node_style).lower()
                nodes.append(
                    Node(
                        id=str(node_id),
                        label=str(label),
                        style=node_style,
                        max_width=val.get("max_width"),
                    )
                )
            else:
                nodes.append(Node(id=str(node_id), label=str(val)))
    else:
        raise ParseError("'nodes' must be a list or an object.")

    raw_edges = data.get("edges", [])
    if not isinstance(raw_edges, list):
        raise ParseError("'edges' must be a list.")

    edges: List[Edge] = []
    for i, item in enumerate(raw_edges):
        if not isinstance(item, dict):
            raise ParseError(f"Edge entry #{i + 1} must be an object.")
        src = item.get("from", item.get("source"))
        dst = item.get("to", item.get("target"))
        if src is None or dst is None:
            raise ParseError(f"Edge entry #{i + 1} must define 'from'/'to' (or 'source'/'target').")
        if not isinstance(src, str) or not isinstance(dst, str):
            raise ValidationError(f"Edge entry #{i + 1} endpoints must be strings.")
        label = item.get("label")
        if label is not None:
            label = str(label)
        edges.append(Edge(source=src, target=dst, label=label))

    return _validate_graph(
        Graph(nodes=nodes, edges=edges, direction=direction, style=style, max_width=max_width)
    )


def _parse_node_options(opts_str: Optional[str], line_no: int) -> Tuple[Optional[str], Optional[int]]:
    node_style: Optional[str] = None
    node_max_width: Optional[int] = None
    if not opts_str:
        return node_style, node_max_width
    for token in opts_str.strip().split():
        if "=" not in token:
            raise ParseError(f"Line {line_no}: unexpected token '{token}' in node declaration.")
        key, val = token.split("=", 1)
        key = key.strip().lower()
        val = val.strip()
        if key == "style":
            node_style = val.lower()
        elif key == "max_width":
            try:
                node_max_width = int(val)
            except ValueError as exc:
                raise ValidationError(f"Line {line_no}: invalid max_width '{val}'.") from exc
        else:
            raise ParseError(f"Line {line_no}: unknown node option '{key}'.")
    return node_style, node_max_width


def _unquote(s: str) -> str:
    s = s.strip()
    if len(s) >= 2 and ((s[0] == '"' and s[-1] == '"') or (s[0] == "'" and s[-1] == "'")):
        return s[1:-1].replace("\\n", "\n")
    return s.replace("\\n", "\n")


def parse_text(text: str) -> Graph:
    """Parse a declarative text node-and-edge specification into a validated Graph."""
    direction = "TB"
    style = "single"
    max_width = 24
    nodes: List[Node] = []
    edges: List[Edge] = []

    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#") or line.startswith("//"):
            continue

        lower = line.lower()
        if lower.startswith("direction "):
            direction = line.split(None, 1)[1].strip().upper()
            continue
        if lower.startswith("style "):
            style = line.split(None, 1)[1].strip().lower()
            continue
        if lower.startswith("max_width "):
            val_str = line.split(None, 1)[1].strip()
            try:
                max_width = int(val_str)
            except ValueError as exc:
                raise ValidationError(f"Line {line_no}: invalid max_width '{val_str}'.") from exc
            continue

        # Edge with inline label: a -[label]-> b
        m_edge_lbl = _EDGE_LABELED_RE.match(line)
        if m_edge_lbl:
            src, lbl, dst = m_edge_lbl.groups()
            edges.append(Edge(source=src, target=dst, label=lbl.strip() or None))
            continue

        # Standard / chained edge: a -> b [: label]
        if "->" in line:
            label_part: Optional[str] = None
            edge_part = line
            if ":" in line:
                edge_part, lbl_raw = line.split(":", 1)
                label_part = _unquote(lbl_raw) or None
            parts = [p.strip() for p in edge_part.split("->")]
            if any(not _IDENT_RE.match(p) for p in parts) or len(parts) < 2:
                raise ParseError(f"Line {line_no}: invalid edge syntax '{line}'.")
            for idx in range(len(parts) - 1):
                lbl = label_part if idx == len(parts) - 2 else None
                edges.append(Edge(source=parts[idx], target=parts[idx + 1], label=lbl))
            continue

        # Node declaration: node id ...
        if lower.startswith("node ") or lower == "node":
            m_node = _NODE_CMD_RE.match(line)
            if not m_node:
                raise ParseError(f"Line {line_no}: invalid node declaration '{line}'.")
            node_id, colon_lbl, quoted_lbl, opts, bare_lbl = m_node.groups()
            if quoted_lbl is not None:
                label = quoted_lbl.replace("\\n", "\n")
                node_style, node_max_width = _parse_node_options(opts, line_no)
            elif colon_lbl is not None:
                label = _unquote(colon_lbl)
                node_style, node_max_width = None, None
            elif bare_lbl is not None:
                label = _unquote(bare_lbl)
                node_style, node_max_width = None, None
            else:
                label = node_id
                node_style, node_max_width = None, None
            nodes.append(
                Node(id=node_id, label=label, style=node_style, max_width=node_max_width)
            )
            continue

        # Shorthand node: id: label
        m_short = _NODE_SHORTHAND_RE.match(line)
        if m_short:
            node_id, lbl_raw = m_short.groups()
            nodes.append(Node(id=node_id, label=_unquote(lbl_raw)))
            continue

        raise ParseError(f"Line {line_no}: unrecognized syntax '{line}'.")

    return _validate_graph(
        Graph(nodes=nodes, edges=edges, direction=direction, style=style, max_width=max_width)
    )


def parse_spec(text: str, fmt: str = "auto") -> Graph:
    """Parse a flowchart specification in 'json', 'text', or 'auto' mode."""
    fmt_lower = fmt.lower()
    if fmt_lower == "json":
        return parse_json(text)
    if fmt_lower == "text":
        return parse_text(text)
    if fmt_lower != "auto":
        raise ValueError(f"Unsupported format '{fmt}'. Expected 'auto', 'json', or 'text'.")

    stripped = text.lstrip()
    if stripped.startswith("{") or stripped.startswith("["):
        return parse_json(text)
    return parse_text(text)
