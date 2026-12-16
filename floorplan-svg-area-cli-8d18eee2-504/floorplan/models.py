"""Data models for declarative floorplan specifications."""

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
    """A rectangular room in floorplan coordinates."""

    id: str
    name: str
    x: float
    y: float
    width: float
    height: float
    color: str = "#f8fafc"
    label: str | None = None

    @property
    def x2(self) -> float:
        return self.x + self.width

    @property
    def y2(self) -> float:
        return self.y + self.height

    @property
    def area(self) -> float:
        return self.width * self.height

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "id": self.id,
            "name": self.name,
            "x": round(self.x, 6),
            "y": round(self.y, 6),
            "width": round(self.width, 6),
            "height": round(self.height, 6),
            "area": round(self.area, 6),
            "color": self.color,
        }
        if self.label is not None:
            data["label"] = self.label
        return data


@dataclass(frozen=True)
class Wall:
    """A straight wall segment between (x1, y1) and (x2, y2)."""

    id: str
    x1: float
    y1: float
    x2: float
    y2: float
    thickness: float = 0.15
    kind: str = "interior"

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
    """A door placed on a wall or within a room boundary."""

    id: str
    x: float
    y: float
    width: float
    orientation: str = "horizontal"  # horizontal | vertical
    swing: str = "inward"
    wall_id: str | None = None
    room_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "id": self.id,
            "x": round(self.x, 6),
            "y": round(self.y, 6),
            "width": round(self.width, 6),
            "orientation": self.orientation,
            "swing": self.swing,
        }
        if self.wall_id is not None:
            data["wall_id"] = self.wall_id
        if self.room_id is not None:
            data["room_id"] = self.room_id
        return data


@dataclass(frozen=True)
class Window:
    """A window placed on a wall or within a room boundary."""

    id: str
    x: float
    y: float
    width: float
    orientation: str = "horizontal"  # horizontal | vertical
    wall_id: str | None = None
    room_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "id": self.id,
            "x": round(self.x, 6),
            "y": round(self.y, 6),
            "width": round(self.width, 6),
            "orientation": self.orientation,
        }
        if self.wall_id is not None:
            data["wall_id"] = self.wall_id
        if self.room_id is not None:
            data["room_id"] = self.room_id
        return data


@dataclass(frozen=True)
class Furniture:
    """A rectangular furniture item placed inside a room or floorplan."""

    id: str
    name: str
    x: float
    y: float
    width: float
    height: float
    room_id: str | None = None
    rotation: float = 0.0
    color: str = "#cbd5e1"

    @property
    def x2(self) -> float:
        return self.x + self.width

    @property
    def y2(self) -> float:
        return self.y + self.height

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "id": self.id,
            "name": self.name,
            "x": round(self.x, 6),
            "y": round(self.y, 6),
            "width": round(self.width, 6),
            "height": round(self.height, 6),
            "rotation": round(self.rotation, 6),
            "color": self.color,
        }
        if self.room_id is not None:
            data["room_id"] = self.room_id
        return data


@dataclass(frozen=True)
class FloorPlan:
    """Complete normalized floorplan specification."""

    title: str = "FloorPlan"
    units: str = "m"
    scale: float = 1.0
    rooms: tuple[Room, ...] = field(default_factory=tuple)
    walls: tuple[Wall, ...] = field(default_factory=tuple)
    doors: tuple[Door, ...] = field(default_factory=tuple)
    windows: tuple[Window, ...] = field(default_factory=tuple)
    furniture: tuple[Furniture, ...] = field(default_factory=tuple)
    width: float | None = None
    height: float | None = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "title": self.title,
            "units": self.units,
            "scale": round(self.scale, 6),
            "rooms": [r.to_dict() for r in self.rooms],
            "walls": [w.to_dict() for w in self.walls],
            "doors": [d.to_dict() for d in self.doors],
            "windows": [w.to_dict() for w in self.windows],
            "furniture": [f.to_dict() for f in self.furniture],
        }
        if self.width is not None:
            data["width"] = round(self.width, 6)
        if self.height is not None:
            data["height"] = round(self.height, 6)
        return data
