"""Data models and specification parser for plangen."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .errors import SpecValidationError

DEFAULT_ROOM_COLORS: dict[str, str] = {
    "living": "#E8F4F8",
    "living_room": "#E8F4F8",
    "kitchen": "#FFF3E0",
    "bedroom": "#F3E5F5",
    "bathroom": "#E0F2F1",
    "bath": "#E0F2F1",
    "dining": "#FFF8E1",
    "dining_room": "#FFF8E1",
    "hallway": "#F5F5F5",
    "corridor": "#F5F5F5",
    "office": "#E8EAF6",
    "study": "#E8EAF6",
    "garage": "#ECEFF1",
    "utility": "#EFEBE9",
    "laundry": "#EFEBE9",
    "storage": "#ECEFF1",
}

DEFAULT_COLOR = "#EAEAEA"


@dataclass(frozen=True)
class Footprint:
    width: float
    height: float
    units: str = "m"

    @property
    def area(self) -> float:
        return self.width * self.height

    def to_dict(self) -> dict[str, Any]:
        return {
            "width": round(self.width, 4),
            "height": round(self.height, 4),
            "units": self.units,
        }


@dataclass(frozen=True)
class RoomSpec:
    id: str
    name: str
    type: str
    target_area: float
    min_area: float
    color: str
    needs_exterior_wall: bool = False
    min_windows: int = 0


@dataclass(frozen=True)
class LayoutSpec:
    footprint: Footprint
    rooms: list[RoomSpec]
    adjacencies: list[tuple[str, str]] = field(default_factory=list)


@dataclass(frozen=True)
class PlacedRoom:
    id: str
    name: str
    type: str
    x: float
    y: float
    width: float
    height: float
    area: float
    target_area: float
    min_area: float
    color: str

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
            "type": self.type,
            "x": round(self.x, 4),
            "y": round(self.y, 4),
            "width": round(self.width, 4),
            "height": round(self.height, 4),
            "area": round(self.area, 4),
            "target_area": round(self.target_area, 4),
            "min_area": round(self.min_area, 4),
            "color": self.color,
        }


@dataclass(frozen=True)
class WallSegment:
    id: str
    x1: float
    y1: float
    x2: float
    y2: float
    length: float
    exterior: bool
    room_ids: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "x1": round(self.x1, 4),
            "y1": round(self.y1, 4),
            "x2": round(self.x2, 4),
            "y2": round(self.y2, 4),
            "length": round(self.length, 4),
            "exterior": self.exterior,
            "room_ids": list(self.room_ids),
        }


@dataclass(frozen=True)
class Door:
    id: str
    x: float
    y: float
    x1: float
    y1: float
    x2: float
    y2: float
    width: float
    orientation: str
    wall_id: str
    rooms: tuple[str, str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "x": round(self.x, 4),
            "y": round(self.y, 4),
            "x1": round(self.x1, 4),
            "y1": round(self.y1, 4),
            "x2": round(self.x2, 4),
            "y2": round(self.y2, 4),
            "width": round(self.width, 4),
            "orientation": self.orientation,
            "wall_id": self.wall_id,
            "rooms": list(self.rooms),
        }


@dataclass(frozen=True)
class Window:
    id: str
    x: float
    y: float
    x1: float
    y1: float
    x2: float
    y2: float
    width: float
    orientation: str
    side: str
    wall_id: str
    room_id: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "x": round(self.x, 4),
            "y": round(self.y, 4),
            "x1": round(self.x1, 4),
            "y1": round(self.y1, 4),
            "x2": round(self.x2, 4),
            "y2": round(self.y2, 4),
            "width": round(self.width, 4),
            "orientation": self.orientation,
            "side": self.side,
            "wall_id": self.wall_id,
            "room_id": self.room_id,
        }


@dataclass(frozen=True)
class LayoutResult:
    units: str
    footprint: Footprint
    rooms: list[PlacedRoom]
    walls: list[WallSegment]
    doors: list[Door]
    windows: list[Window]
    compliance_report: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "units": self.units,
            "footprint": self.footprint.to_dict(),
            "rooms": [r.to_dict() for r in self.rooms],
            "walls": [w.to_dict() for w in self.walls],
            "doors": [d.to_dict() for d in self.doors],
            "windows": [w.to_dict() for w in self.windows],
            "compliance_report": self.compliance_report,
        }


def _as_positive_float(value: Any, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SpecValidationError(f"Field '{field_name}' must be a positive number.")
    num = float(value)
    if num <= 0:
        raise SpecValidationError(f"Field '{field_name}' must be greater than 0.")
    return num


def _as_non_negative_float(value: Any, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SpecValidationError(f"Field '{field_name}' must be a non-negative number.")
    num = float(value)
    if num < 0:
        raise SpecValidationError(f"Field '{field_name}' must be >= 0.")
    return num


def parse_spec(data: Any) -> LayoutSpec:
    """Parse and validate a room-program JSON dictionary into a LayoutSpec."""
    if not isinstance(data, dict):
        raise SpecValidationError("Specification root must be a JSON object.")

    fp_raw = data.get("footprint")
    if not isinstance(fp_raw, dict):
        raise SpecValidationError("Missing or invalid 'footprint' object.")

    width = _as_positive_float(fp_raw.get("width"), "footprint.width")
    height = _as_positive_float(fp_raw.get("height"), "footprint.height")
    units_raw = fp_raw.get("units", data.get("units", "m"))
    if not isinstance(units_raw, str) or not units_raw.strip():
        raise SpecValidationError("Field 'footprint.units' must be a non-empty string.")
    footprint = Footprint(width=width, height=height, units=units_raw.strip())

    rooms_raw = data.get("rooms")
    if not isinstance(rooms_raw, list) or not rooms_raw:
        raise SpecValidationError("Field 'rooms' must be a non-empty list.")

    top_exterior_ids: set[str] = set()
    ext_raw = data.get("exterior_walls", [])
    if ext_raw is not None:
        if not isinstance(ext_raw, list):
            raise SpecValidationError("Field 'exterior_walls' must be a list of room IDs.")
        for item in ext_raw:
            if not isinstance(item, str) or not item.strip():
                raise SpecValidationError("Each entry in 'exterior_walls' must be a room ID string.")
            top_exterior_ids.add(item.strip())

    rooms: list[RoomSpec] = []
    seen_ids: set[str] = set()

    for idx, r_raw in enumerate(rooms_raw):
        if not isinstance(r_raw, dict):
            raise SpecValidationError(f"Room at index {idx} must be a JSON object.")

        rid = r_raw.get("id")
        if not isinstance(rid, str) or not rid.strip():
            raise SpecValidationError(f"Room at index {idx} must have a non-empty string 'id'.")
        rid = rid.strip()
        if rid in seen_ids:
            raise SpecValidationError(f"Duplicate room id '{rid}'.")
        seen_ids.add(rid)

        name = r_raw.get("name", rid)
        if not isinstance(name, str) or not name.strip():
            raise SpecValidationError(f"Room '{rid}' has invalid 'name'.")
        name = name.strip()

        rtype = r_raw.get("type", "room")
        if not isinstance(rtype, str) or not rtype.strip():
            raise SpecValidationError(f"Room '{rid}' has invalid 'type'.")
        rtype = rtype.strip()

        if "target_area" in r_raw:
            target_area = _as_positive_float(r_raw["target_area"], f"rooms[{rid}].target_area")
        elif "min_area" in r_raw:
            target_area = _as_positive_float(r_raw["min_area"], f"rooms[{rid}].min_area")
        else:
            raise SpecValidationError(f"Room '{rid}' must specify 'target_area'.")

        if "min_area" in r_raw:
            min_area = _as_non_negative_float(r_raw["min_area"], f"rooms[{rid}].min_area")
        else:
            min_area = 0.0

        if min_area > target_area:
            raise SpecValidationError(
                f"Room '{rid}' has min_area ({min_area}) > target_area ({target_area})."
            )

        color_raw = r_raw.get("color")
        if color_raw is not None:
            if not isinstance(color_raw, str) or not color_raw.strip():
                raise SpecValidationError(f"Room '{rid}' has invalid 'color'.")
            color = color_raw.strip()
        else:
            color = DEFAULT_ROOM_COLORS.get(rtype.lower(), DEFAULT_COLOR)

        needs_ext = bool(
            r_raw.get("needs_exterior_wall", False)
            or r_raw.get("exterior_wall", False)
            or r_raw.get("exterior", False)
            or (rid in top_exterior_ids)
        )

        win_raw = r_raw.get("min_windows", r_raw.get("windows", 0))
        if isinstance(win_raw, bool):
            min_windows = 1 if win_raw else 0
        elif isinstance(win_raw, int) and win_raw >= 0:
            min_windows = win_raw
        else:
            raise SpecValidationError(
                f"Room '{rid}' has invalid 'windows'/'min_windows' value."
            )

        if r_raw.get("needs_window", False) and min_windows == 0:
            min_windows = 1

        if min_windows > 0:
            needs_ext = True

        rooms.append(
            RoomSpec(
                id=rid,
                name=name,
                type=rtype,
                target_area=target_area,
                min_area=min_area,
                color=color,
                needs_exterior_wall=needs_ext,
                min_windows=min_windows,
            )
        )

    for ext_id in sorted(top_exterior_ids):
        if ext_id not in seen_ids:
            raise SpecValidationError(
                f"Room '{ext_id}' referenced in 'exterior_walls' does not exist."
            )

    adj_raw = data.get("adjacencies", [])
    if not isinstance(adj_raw, list):
        raise SpecValidationError("Field 'adjacencies' must be a list.")

    adjacencies: list[tuple[str, str]] = []
    seen_pairs: set[tuple[str, str]] = set()
    for idx, pair in enumerate(adj_raw):
        a: Any = None
        b: Any = None
        if isinstance(pair, (list, tuple)) and len(pair) == 2:
            a, b = pair[0], pair[1]
        elif isinstance(pair, dict):
            if "rooms" in pair and isinstance(pair["rooms"], (list, tuple)) and len(pair["rooms"]) == 2:
                a, b = pair["rooms"][0], pair["rooms"][1]
            elif "a" in pair and "b" in pair:
                a, b = pair["a"], pair["b"]
            elif "from" in pair and "to" in pair:
                a, b = pair["from"], pair["to"]
            else:
                raise SpecValidationError(f"Adjacency at index {idx} has unrecognized format.")
        else:
            raise SpecValidationError(f"Adjacency at index {idx} must be a 2-element pair.")

        if not isinstance(a, str) or not isinstance(b, str) or not a.strip() or not b.strip():
            raise SpecValidationError(f"Adjacency at index {idx} must contain two room ID strings.")
        a, b = a.strip(), b.strip()
        if a not in seen_ids:
            raise SpecValidationError(f"Adjacency references unknown room '{a}'.")
        if b not in seen_ids:
            raise SpecValidationError(f"Adjacency references unknown room '{b}'.")
        if a == b:
            raise SpecValidationError(f"Adjacency cannot link room '{a}' to itself.")

        canonical = (a, b) if a < b else (b, a)
        if canonical not in seen_pairs:
            seen_pairs.add(canonical)
            adjacencies.append(canonical)

    return LayoutSpec(footprint=footprint, rooms=rooms, adjacencies=adjacencies)
