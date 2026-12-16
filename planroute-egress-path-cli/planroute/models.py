"""Data models for floorplans, navigation graphs, and egress/ADA analysis."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


SUPPORTED_UNITS: dict[str, float] = {
    "m": 1.0,
    "cm": 0.01,
    "mm": 0.001,
    "ft": 0.3048,
    "in": 0.0254,
}


@dataclass(frozen=True)
class Room:
    """A rectangular room or corridor in normalized meter coordinates."""

    id: str
    name: str
    x: float
    y: float
    width: float
    height: float
    kind: str = "room"  # room | corridor | hallway | lobby | stairwell
    is_corridor: bool = False
    color: str = "#f8fafc"
    label: str | None = None
    open_to: tuple[str, ...] = field(default_factory=tuple)

    @property
    def x2(self) -> float:
        return self.x + self.width

    @property
    def y2(self) -> float:
        return self.y + self.height

    @property
    def center(self) -> tuple[float, float]:
        return (self.x + self.width / 2.0, self.y + self.height / 2.0)

    @property
    def area(self) -> float:
        return self.width * self.height

    @property
    def min_dimension(self) -> float:
        return min(self.width, self.height)

    @property
    def max_dimension(self) -> float:
        return max(self.width, self.height)

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "id": self.id,
            "name": self.name,
            "x": round(self.x, 6),
            "y": round(self.y, 6),
            "width": round(self.width, 6),
            "height": round(self.height, 6),
            "kind": self.kind,
            "is_corridor": self.is_corridor,
            "area_m2": round(self.area, 6),
        }
        if self.label is not None:
            data["label"] = self.label
        return data


@dataclass(frozen=True)
class Wall:
    """A straight wall segment between (x1, y1) and (x2, y2) in meters."""

    id: str
    x1: float
    y1: float
    x2: float
    y2: float
    thickness: float = 0.15
    kind: str = "interior"  # interior | exterior

    def to_dict(self) -> dict[str, Any]:
        dx = self.x2 - self.x1
        dy = self.y2 - self.y1
        length = (dx * dx + dy * dy) ** 0.5
        return {
            "id": self.id,
            "x1": round(self.x1, 6),
            "y1": round(self.y1, 6),
            "x2": round(self.x2, 6),
            "y2": round(self.y2, 6),
            "thickness": round(self.thickness, 6),
            "length": round(length, 6),
            "kind": self.kind,
        }


@dataclass(frozen=True)
class Door:
    """A door placed on a wall or room boundary in meters."""

    id: str
    x: float
    y: float
    width: float
    orientation: str = "horizontal"  # horizontal | vertical
    swing: str = "inward"
    wall_id: str | None = None
    room_id: str | None = None
    connects: tuple[str, ...] = field(default_factory=tuple)
    is_exit: bool = False
    kind: str = "interior"  # interior | exit | exterior

    @property
    def center(self) -> tuple[float, float]:
        if self.orientation == "vertical":
            return (self.x, self.y + self.width / 2.0)
        return (self.x + self.width / 2.0, self.y)

    @property
    def segment(self) -> tuple[float, float, float, float]:
        if self.orientation == "vertical":
            return (self.x, self.y, self.x, self.y + self.width)
        return (self.x, self.y, self.x + self.width, self.y)

    def to_dict(self) -> dict[str, Any]:
        cx, cy = self.center
        data: dict[str, Any] = {
            "id": self.id,
            "x": round(self.x, 6),
            "y": round(self.y, 6),
            "center": [round(cx, 6), round(cy, 6)],
            "width_m": round(self.width, 6),
            "width_mm": round(self.width * 1000.0, 2),
            "orientation": self.orientation,
            "is_exit": self.is_exit,
            "kind": self.kind,
        }
        if self.wall_id is not None:
            data["wall_id"] = self.wall_id
        if self.room_id is not None:
            data["room_id"] = self.room_id
        if self.connects:
            data["connects"] = list(self.connects)
        return data


@dataclass(frozen=True)
class ExitMarker:
    """An explicit exterior exit marker in meters."""

    id: str
    x: float
    y: float
    width: float = 0.9
    room_id: str | None = None
    door_id: str | None = None
    label: str = "EXIT"

    @property
    def center(self) -> tuple[float, float]:
        return (self.x, self.y)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "x": round(self.x, 6),
            "y": round(self.y, 6),
            "width_m": round(self.width, 6),
            "room_id": self.room_id,
            "door_id": self.door_id,
            "label": self.label,
        }


@dataclass(frozen=True)
class Furniture:
    """A rectangular furniture obstacle in meters."""

    id: str
    name: str
    x: float
    y: float
    width: float
    height: float
    room_id: str | None = None
    color: str = "#cbd5e1"

    @property
    def x2(self) -> float:
        return self.x + self.width

    @property
    def y2(self) -> float:
        return self.y + self.height

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "x": round(self.x, 6),
            "y": round(self.y, 6),
            "width": round(self.width, 6),
            "height": round(self.height, 6),
            "room_id": self.room_id,
        }


@dataclass(frozen=True)
class FloorPlan:
    """Complete normalized floorplan specification (coordinates in meters)."""

    title: str = "FloorPlan"
    units: str = "m"
    scale: float = 1.0
    rooms: tuple[Room, ...] = field(default_factory=tuple)
    walls: tuple[Wall, ...] = field(default_factory=tuple)
    doors: tuple[Door, ...] = field(default_factory=tuple)
    exits: tuple[ExitMarker, ...] = field(default_factory=tuple)
    furniture: tuple[Furniture, ...] = field(default_factory=tuple)
    width: float | None = None
    height: float | None = None

    def bounds(self) -> tuple[float, float, float, float]:
        """Return (min_x, min_y, max_x, max_y) in meters."""
        xs: list[float] = []
        ys: list[float] = []
        for r in self.rooms:
            xs.extend([r.x, r.x2])
            ys.extend([r.y, r.y2])
        for w in self.walls:
            xs.extend([w.x1, w.x2])
            ys.extend([w.y1, w.y2])
        for d in self.doors:
            x1, y1, x2, y2 = d.segment
            xs.extend([x1, x2])
            ys.extend([y1, y2])
        for ex in self.exits:
            xs.append(ex.x)
            ys.append(ex.y)
        if not xs or not ys:
            w = self.width if self.width is not None else 10.0
            h = self.height if self.height is not None else 10.0
            return (0.0, 0.0, w, h)
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        if self.width is not None:
            max_x = max(max_x, min_x + self.width)
        if self.height is not None:
            max_y = max(max_y, min_y + self.height)
        return (min_x, min_y, max_x, max_y)


@dataclass(frozen=True)
class NavNode:
    """A node in the walkable navigation graph."""

    id: str
    kind: str  # room | corridor | door | exit
    x: float
    y: float
    ref_id: str
    label: str
    is_exit: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "x": round(self.x, 6),
            "y": round(self.y, 6),
            "ref_id": self.ref_id,
            "label": self.label,
            "is_exit": self.is_exit,
        }


@dataclass(frozen=True)
class NavEdge:
    """An undirected weighted edge in the navigation graph."""

    source: str
    target: str
    distance_m: float
    kind: str = "walk"  # door_link | corridor_link | exit_link

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "target": self.target,
            "distance_m": round(self.distance_m, 6),
            "distance_mm": round(self.distance_m * 1000.0, 2),
            "kind": self.kind,
        }


@dataclass
class NavGraph:
    """Walkable room/door/corridor/exit navigation graph."""

    nodes: dict[str, NavNode] = field(default_factory=dict)
    edges: list[NavEdge] = field(default_factory=list)
    adjacency: dict[str, list[tuple[str, float]]] = field(default_factory=dict)

    def add_node(self, node: NavNode) -> None:
        self.nodes[node.id] = node
        self.adjacency.setdefault(node.id, [])

    def add_edge(self, source: str, target: str, distance_m: float, kind: str = "walk") -> None:
        if source == target:
            return
        # Avoid duplicate undirected edges
        for nbr, _ in self.adjacency.get(source, []):
            if nbr == target:
                return
        self.edges.append(NavEdge(source=source, target=target, distance_m=distance_m, kind=kind))
        self.adjacency.setdefault(source, []).append((target, distance_m))
        self.adjacency.setdefault(target, []).append((source, distance_m))

    def to_dict(self) -> dict[str, Any]:
        return {
            "node_count": len(self.nodes),
            "edge_count": len(self.edges),
            "nodes": [n.to_dict() for n in self.nodes.values()],
            "edges": [e.to_dict() for e in self.edges],
        }


@dataclass(frozen=True)
class EgressPath:
    """Shortest egress path from a room/corridor to the nearest exterior exit."""

    room_id: str
    room_name: str
    is_corridor: bool
    reachable: bool
    exit_id: str | None
    distance_m: float | None
    node_path: tuple[str, ...]
    waypoints: tuple[tuple[float, float], ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "room_id": self.room_id,
            "room_name": self.room_name,
            "is_corridor": self.is_corridor,
            "reachable": self.reachable,
            "exit_id": self.exit_id,
            "distance_m": round(self.distance_m, 4) if self.distance_m is not None else None,
            "distance_mm": round(self.distance_m * 1000.0, 1) if self.distance_m is not None else None,
            "node_path": list(self.node_path),
            "waypoints": [[round(x, 4), round(y, 4)] for x, y in self.waypoints],
        }


@dataclass(frozen=True)
class Finding:
    """A compliance or circulation issue detected during analysis."""

    code: str
    severity: str  # error | warning
    target_type: str  # room | corridor | door | floorplan
    target_id: str
    message: str
    measured_m: float | None = None
    threshold_m: float | None = None
    x: float | None = None
    y: float | None = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "code": self.code,
            "severity": self.severity,
            "target_type": self.target_type,
            "target_id": self.target_id,
            "message": self.message,
        }
        if self.measured_m is not None:
            data["measured_m"] = round(self.measured_m, 4)
            data["measured_mm"] = round(self.measured_m * 1000.0, 1)
        if self.threshold_m is not None:
            data["threshold_m"] = round(self.threshold_m, 4)
            data["threshold_mm"] = round(self.threshold_m * 1000.0, 1)
        if self.x is not None and self.y is not None:
            data["location"] = [round(self.x, 4), round(self.y, 4)]
        return data


@dataclass(frozen=True)
class AnalysisConfig:
    """Configurable thresholds in meters for egress and ADA checks."""

    min_door_width_m: float = 0.815  # 815 mm (ADA 32" clear)
    min_corridor_width_m: float = 0.915  # 915 mm (ADA 36" accessible route)
    max_dead_end_m: float = 6.0  # 6000 mm (common 20 ft dead-end limit)
    turning_circle_diameter_m: float = 1.5  # 1500 mm ADA turning circle
    max_egress_distance_m: float | None = None  # optional max travel distance check
    adjacency_tolerance_m: float = 0.25  # geometric snap tolerance

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "min_door_width_m": round(self.min_door_width_m, 4),
            "min_door_width_mm": round(self.min_door_width_m * 1000.0, 1),
            "min_corridor_width_m": round(self.min_corridor_width_m, 4),
            "min_corridor_width_mm": round(self.min_corridor_width_m * 1000.0, 1),
            "max_dead_end_m": round(self.max_dead_end_m, 4),
            "max_dead_end_mm": round(self.max_dead_end_m * 1000.0, 1),
            "turning_circle_diameter_m": round(self.turning_circle_diameter_m, 4),
            "turning_circle_diameter_mm": round(self.turning_circle_diameter_m * 1000.0, 1),
        }
        if self.max_egress_distance_m is not None:
            data["max_egress_distance_m"] = round(self.max_egress_distance_m, 4)
            data["max_egress_distance_mm"] = round(self.max_egress_distance_m * 1000.0, 1)
        return data


@dataclass(frozen=True)
class TurningCircleResult:
    """Result of 1500mm wheelchair turning circle check for a room/corridor."""

    room_id: str
    room_name: str
    is_corridor: bool
    passes: bool
    center: tuple[float, float] | None
    diameter_m: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "room_id": self.room_id,
            "room_name": self.room_name,
            "is_corridor": self.is_corridor,
            "passes": self.passes,
            "diameter_m": round(self.diameter_m, 4),
            "diameter_mm": round(self.diameter_m * 1000.0, 1),
            "center": [round(self.center[0], 4), round(self.center[1], 4)] if self.center else None,
        }


@dataclass(frozen=True)
class AnalysisReport:
    """Complete analysis output for a floorplan."""

    title: str
    source_units: str
    config: AnalysisConfig
    graph: NavGraph
    egress_paths: tuple[EgressPath, ...]
    turning_circles: tuple[TurningCircleResult, ...]
    findings: tuple[Finding, ...]
    exits: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return len(self.findings) == 0

    def summary(self) -> dict[str, Any]:
        reachable = [p for p in self.egress_paths if p.reachable and p.distance_m is not None]
        max_dist = max((p.distance_m for p in reachable if p.distance_m is not None), default=None)
        unreachable_count = sum(1 for p in self.egress_paths if not p.reachable)
        error_count = sum(1 for f in self.findings if f.severity == "error")
        warning_count = sum(1 for f in self.findings if f.severity == "warning")
        return {
            "passed": self.passed,
            "room_count": len(self.egress_paths),
            "exit_count": len(self.exits),
            "reachable_rooms": len(reachable),
            "unreachable_rooms": unreachable_count,
            "max_egress_distance_m": round(max_dist, 4) if max_dist is not None else None,
            "max_egress_distance_mm": round(max_dist * 1000.0, 1) if max_dist is not None else None,
            "turning_circle_failures": sum(1 for tc in self.turning_circles if not tc.passes),
            "finding_count": len(self.findings),
            "error_count": error_count,
            "warning_count": warning_count,
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "source_units": self.source_units,
            "canonical_units": "m",
            "summary": self.summary(),
            "thresholds": self.config.to_dict(),
            "exits": list(self.exits),
            "egress_paths": [p.to_dict() for p in self.egress_paths],
            "turning_circles": [tc.to_dict() for tc in self.turning_circles],
            "findings": [f.to_dict() for f in self.findings],
            "graph": self.graph.to_dict(),
        }
