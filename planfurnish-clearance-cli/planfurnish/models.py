"""Data models and JSON serialization for PlanFurnish."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass(frozen=True)
class Rect:
    """Axis-aligned 2D rectangle."""

    x: float
    y: float
    width: float
    height: float

    @property
    def x2(self) -> float:
        return self.x + self.width

    @property
    def y2(self) -> float:
        return self.y + self.height

    @property
    def cx(self) -> float:
        return self.x + self.width / 2.0

    @property
    def cy(self) -> float:
        return self.y + self.height / 2.0

    @property
    def area(self) -> float:
        return max(0.0, self.width) * max(0.0, self.height)

    def intersects(self, other: Rect, tol: float = 1e-6) -> bool:
        """Return True if rectangles overlap with positive area (beyond tol)."""
        return (
            self.x < other.x2 - tol
            and self.x2 > other.x + tol
            and self.y < other.y2 - tol
            and self.y2 > other.y + tol
        )

    def intersection(self, other: Rect) -> Optional[Rect]:
        """Return overlapping rectangle, or None if disjoint/touching."""
        ix1 = max(self.x, other.x)
        iy1 = max(self.y, other.y)
        ix2 = min(self.x2, other.x2)
        iy2 = min(self.y2, other.y2)
        if ix2 <= ix1 or iy2 <= iy1:
            return None
        return Rect(ix1, iy1, ix2 - ix1, iy2 - iy1)

    def contains_rect(self, other: Rect, tol: float = 1e-6) -> bool:
        """Return True if self completely contains other (within tol)."""
        return (
            other.x >= self.x - tol
            and other.y >= self.y - tol
            and other.x2 <= self.x2 + tol
            and other.y2 <= self.y2 + tol
        )

    def distance_to(self, other: Rect) -> float:
        """Euclidean distance between two axis-aligned rectangles (0 if touching/overlapping)."""
        dx = max(0.0, other.x - self.x2, self.x - other.x2)
        dy = max(0.0, other.y - self.y2, self.y - other.y2)
        return math.hypot(dx, dy)

    def expanded(self, margin: float) -> Rect:
        """Return a new Rect expanded by margin on all four sides."""
        return Rect(
            self.x - margin,
            self.y - margin,
            self.width + 2.0 * margin,
            self.height + 2.0 * margin,
        )

    def to_dict(self) -> dict[str, float]:
        return {
            "x": round(self.x, 4),
            "y": round(self.y, 4),
            "width": round(self.width, 4),
            "height": round(self.height, 4),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Rect:
        return cls(
            x=float(data.get("x", 0.0)),
            y=float(data.get("y", 0.0)),
            width=float(data["width"]),
            height=float(data["height"]),
        )


@dataclass
class Room:
    """A named, typed room in the 2D floorplan."""

    id: str
    name: str
    room_type: str
    rect: Rect
    extra: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Room:
        if "bounds" in data and isinstance(data["bounds"], dict):
            rect = Rect.from_dict(data["bounds"])
        else:
            rect = Rect(
                x=float(data.get("x", 0.0)),
                y=float(data.get("y", 0.0)),
                width=float(data["width"]),
                height=float(data["height"]),
            )
        known = {"id", "name", "type", "room_type", "x", "y", "width", "height", "bounds"}
        extra = {k: v for k, v in data.items() if k not in known}
        return cls(
            id=str(data["id"]),
            name=str(data.get("name", data["id"])),
            room_type=str(data.get("type", data.get("room_type", "generic"))).lower(),
            rect=rect,
            extra=extra,
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "id": self.id,
            "name": self.name,
            "type": self.room_type,
            "x": round(self.rect.x, 4),
            "y": round(self.rect.y, 4),
            "width": round(self.rect.width, 4),
            "height": round(self.rect.height, 4),
        }
        out.update(self.extra)
        return out


@dataclass
class Opening:
    """A door or window opening on a wall, optionally with a door swing zone."""

    id: str
    kind: str  # "door" or "window"
    x: float
    y: float
    width: float
    orientation: str = "horizontal"  # "horizontal" (along X) or "vertical" (along Y)
    swing: str = "south"  # "north", "south", "east", "west", "none"
    hinge: str = "start"  # "start" (x/y) or "end" (x+width / y+width)
    room_id: Optional[str] = None
    extra: dict[str, Any] = field(default_factory=dict)

    def swing_rect(self) -> Optional[Rect]:
        """Return the bounding box of the door swing, or None if not a swinging door."""
        if self.kind.lower() != "door" or self.swing.lower() in ("none", "", "sliding"):
            return None
        s = self.swing.lower()
        if self.orientation == "horizontal":
            if s in ("south", "down", "inward"):
                return Rect(self.x, self.y, self.width, self.width)
            if s in ("north", "up", "outward"):
                return Rect(self.x, self.y - self.width, self.width, self.width)
        else:  # vertical
            if s in ("east", "right", "inward"):
                return Rect(self.x, self.y, self.width, self.width)
            if s in ("west", "left", "outward"):
                return Rect(self.x - self.width, self.y, self.width, self.width)
        return None

    def opening_line(self) -> tuple[float, float, float, float]:
        """Return (x1, y1, x2, y2) segment for the opening."""
        if self.orientation == "horizontal":
            return (self.x, self.y, self.x + self.width, self.y)
        return (self.x, self.y, self.x, self.y + self.width)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Opening:
        known = {
            "id",
            "type",
            "kind",
            "x",
            "y",
            "width",
            "length",
            "orientation",
            "swing",
            "swing_direction",
            "hinge",
            "room_id",
        }
        extra = {k: v for k, v in data.items() if k not in known}
        return cls(
            id=str(data["id"]),
            kind=str(data.get("type", data.get("kind", "door"))).lower(),
            x=float(data["x"]),
            y=float(data["y"]),
            width=float(data.get("width", data.get("length", 0.9))),
            orientation=str(data.get("orientation", "horizontal")).lower(),
            swing=str(data.get("swing", data.get("swing_direction", "south"))).lower(),
            hinge=str(data.get("hinge", "start")).lower(),
            room_id=data.get("room_id"),
            extra=extra,
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "id": self.id,
            "type": self.kind,
            "x": round(self.x, 4),
            "y": round(self.y, 4),
            "width": round(self.width, 4),
            "orientation": self.orientation,
            "swing": self.swing,
            "hinge": self.hinge,
        }
        if self.room_id is not None:
            out["room_id"] = self.room_id
        out.update(self.extra)
        return out


@dataclass
class CatalogItem:
    """A furniture or fixture template from the JSON catalog."""

    id: str
    name: str
    room_types: list[str]
    width: float
    height: float
    clearance: float = 0.0
    wall_preferred: bool = True
    color: str = "#8ecae6"


@dataclass
class FurnitureItem:
    """A placed furniture/fixture instance on the floorplan."""

    id: str
    catalog_id: str
    name: str
    x: float
    y: float
    width: float
    height: float
    room_id: Optional[str] = None
    rotation: int = 0
    clearance: float = 0.0
    color: str = "#8ecae6"
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def effective_width(self) -> float:
        return self.height if self.rotation % 180 == 90 else self.width

    @property
    def effective_height(self) -> float:
        return self.width if self.rotation % 180 == 90 else self.height

    @property
    def rect(self) -> Rect:
        return Rect(self.x, self.y, self.effective_width, self.effective_height)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FurnitureItem:
        known = {
            "id",
            "catalog_id",
            "name",
            "type",
            "room_id",
            "x",
            "y",
            "width",
            "height",
            "rotation",
            "clearance",
            "color",
        }
        extra = {k: v for k, v in data.items() if k not in known}
        cid = str(data.get("catalog_id", data.get("type", data["id"])))
        return cls(
            id=str(data["id"]),
            catalog_id=cid,
            name=str(data.get("name", cid)),
            x=float(data["x"]),
            y=float(data["y"]),
            width=float(data["width"]),
            height=float(data["height"]),
            room_id=data.get("room_id"),
            rotation=int(data.get("rotation", 0)) % 360,
            clearance=float(data.get("clearance", 0.0)),
            color=str(data.get("color", "#8ecae6")),
            extra=extra,
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "id": self.id,
            "catalog_id": self.catalog_id,
            "name": self.name,
            "x": round(self.x, 4),
            "y": round(self.y, 4),
            "width": round(self.width, 4),
            "height": round(self.height, 4),
            "rotation": self.rotation,
            "clearance": round(self.clearance, 4),
        }
        if self.room_id is not None:
            out["room_id"] = self.room_id
        out.update(self.extra)
        return out


@dataclass
class Violation:
    """A spatial or clearance violation detected on the layout."""

    code: str
    severity: str  # "error" or "warning"
    message: str
    item_ids: list[str] = field(default_factory=list)
    room_id: Optional[str] = None
    rect: Optional[Rect] = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "code": self.code,
            "severity": self.severity,
            "message": self.message,
            "item_ids": list(self.item_ids),
        }
        if self.room_id is not None:
            out["room_id"] = self.room_id
        if self.rect is not None:
            out["rect"] = self.rect.to_dict()
        return out


@dataclass
class Layout:
    """Top-level 2D JSON floorplan layout."""

    bounds: Rect
    units: str = "m"
    min_walkway: float = 0.9
    rooms: list[Room] = field(default_factory=list)
    furniture: list[FurnitureItem] = field(default_factory=list)
    openings: list[Opening] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Layout:
        bounds_data = data.get("bounds")
        rooms = [Room.from_dict(r) for r in data.get("rooms", [])]
        if isinstance(bounds_data, dict):
            bounds = Rect.from_dict(bounds_data)
        elif rooms:
            min_x = min(r.rect.x for r in rooms)
            min_y = min(r.rect.y for r in rooms)
            max_x = max(r.rect.x2 for r in rooms)
            max_y = max(r.rect.y2 for r in rooms)
            bounds = Rect(min_x, min_y, max_x - min_x, max_y - min_y)
        else:
            bounds = Rect(0.0, 0.0, 10.0, 10.0)

        furniture = [FurnitureItem.from_dict(f) for f in data.get("furniture", [])]
        openings = [Opening.from_dict(o) for o in data.get("openings", [])]
        known = {"bounds", "units", "min_walkway", "rooms", "furniture", "openings"}
        extra = {k: v for k, v in data.items() if k not in known}

        return cls(
            bounds=bounds,
            units=str(data.get("units", "m")),
            min_walkway=float(data.get("min_walkway", 0.9)),
            rooms=rooms,
            furniture=furniture,
            openings=openings,
            extra=extra,
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "bounds": self.bounds.to_dict(),
            "units": self.units,
            "min_walkway": round(self.min_walkway, 4),
            "rooms": [r.to_dict() for r in self.rooms],
            "openings": [o.to_dict() for o in self.openings],
            "furniture": [f.to_dict() for f in self.furniture],
        }
        out.update(self.extra)
        return out
