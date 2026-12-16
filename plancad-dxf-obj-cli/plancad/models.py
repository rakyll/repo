"""Data models for PlanCAD floorplan geometry."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Any, Optional


@dataclass(frozen=True)
class Point2D:
    """A 2D point in plan coordinates."""

    x: float
    y: float

    def distance_to(self, other: Point2D) -> float:
        return math.hypot(other.x - self.x, other.y - self.y)


@dataclass
class Room:
    """A 2D room polygon with optional metadata."""

    id: str
    name: str
    points: list[Point2D]
    floor_elevation: float = 0.0
    room_type: str = ""

    @property
    def area(self) -> float:
        """Compute polygon area using the shoelace formula."""
        if len(self.points) < 3:
            return 0.0
        total = 0.0
        n = len(self.points)
        for i in range(n):
            p1 = self.points[i]
            p2 = self.points[(i + 1) % n]
            total += p1.x * p2.y - p2.x * p1.y
        return abs(total) * 0.5

    @property
    def centroid(self) -> Point2D:
        """Compute polygon centroid (falls back to vertex average if degenerate)."""
        if not self.points:
            return Point2D(0.0, 0.0)
        n = len(self.points)
        signed_area = 0.0
        cx = 0.0
        cy = 0.0
        for i in range(n):
            p1 = self.points[i]
            p2 = self.points[(i + 1) % n]
            cross = p1.x * p2.y - p2.x * p1.y
            signed_area += cross
            cx += (p1.x + p2.x) * cross
            cy += (p1.y + p2.y) * cross
        signed_area *= 0.5
        if abs(signed_area) < 1e-9:
            return Point2D(
                sum(p.x for p in self.points) / n,
                sum(p.y for p in self.points) / n,
            )
        factor = 1.0 / (6.0 * signed_area)
        return Point2D(cx * factor, cy * factor)


@dataclass
class Wall:
    """A 2D wall segment that can be extruded into 3D."""

    id: str
    start: Point2D
    end: Point2D
    thickness: float = 0.2
    height: Optional[float] = None

    @property
    def length(self) -> float:
        return self.start.distance_to(self.end)

    @property
    def direction(self) -> tuple[float, float]:
        """Unit direction vector from start to end."""
        length = self.length
        if length == 0.0:
            return (0.0, 0.0)
        return ((self.end.x - self.start.x) / length, (self.end.y - self.start.y) / length)

    @property
    def normal(self) -> tuple[float, float]:
        """Unit left-hand normal vector perpendicular to wall direction."""
        dx, dy = self.direction
        return (-dy, dx)

    def point_at(self, offset: float) -> Point2D:
        """Return 2D point at distance `offset` along the wall from start."""
        dx, dy = self.direction
        return Point2D(self.start.x + dx * offset, self.start.y + dy * offset)


@dataclass
class Door:
    """A door opening hosted on a wall."""

    id: str
    wall_id: str
    offset: Optional[float]
    width: float = 0.9
    height: float = 2.1
    sill_height: float = 0.0
    swing: str = "left"
    hinge: str = "start"
    position: Optional[Point2D] = None


@dataclass
class Window:
    """A window opening hosted on a wall."""

    id: str
    wall_id: str
    offset: Optional[float]
    width: float = 1.2
    height: float = 1.2
    sill_height: float = 0.9
    position: Optional[Point2D] = None


@dataclass
class Floorplan:
    """Top-level parsed floorplan model."""

    title: str = "Untitled Floorplan"
    units: str = "m"
    scale: float = 1.0
    width: Optional[float] = None
    height: Optional[float] = None
    rooms: list[Room] = field(default_factory=list)
    walls: list[Wall] = field(default_factory=list)
    doors: list[Door] = field(default_factory=list)
    windows: list[Window] = field(default_factory=list)
    furniture: list[dict[str, Any]] = field(default_factory=list)
