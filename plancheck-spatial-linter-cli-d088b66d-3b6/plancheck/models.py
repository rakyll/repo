"""Data models and JSON loader/validator for PlanCheck."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from plancheck.geometry import Rect


DEFAULT_MIN_WALKWAY = 60.0
DEFAULT_DOOR_CLEARANCE = 40.0
DEFAULT_WINDOW_CLEARANCE = 30.0
DEFAULT_DIRECTIONAL_DOOR_CLEARANCE = 80.0
DEFAULT_DIRECTIONAL_WINDOW_CLEARANCE = 40.0


class FloorplanError(ValueError):
    """Raised when the input floorplan JSON is malformed or fails schema validation."""


def _require_number(value: Any, field_name: str, *, positive: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise FloorplanError(f"Field '{field_name}' must be a finite number.")
    num = float(value)
    if not math.isfinite(num):
        raise FloorplanError(f"Field '{field_name}' must be finite.")
    if positive and num <= 0.0:
        raise FloorplanError(f"Field '{field_name}' must be > 0 (got {num}).")
    return num


def _require_nonempty_str(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise FloorplanError(f"Field '{field_name}' must be a non-empty string.")
    return value.strip()


def _parse_rect(obj: dict[str, Any], prefix: str) -> Rect:
    for key in ("x", "y", "width", "height"):
        if key not in obj:
            raise FloorplanError(f"{prefix} is missing required field '{key}'.")
    return Rect(
        x=_require_number(obj["x"], f"{prefix}.x"),
        y=_require_number(obj["y"], f"{prefix}.y"),
        width=_require_number(obj["width"], f"{prefix}.width", positive=True),
        height=_require_number(obj["height"], f"{prefix}.height", positive=True),
    )


@dataclass(frozen=True)
class Room:
    id: str
    rect: Rect
    name: str = ""
    kind: str = "room"


@dataclass(frozen=True)
class Furniture:
    id: str
    rect: Rect
    name: str = ""
    kind: str = "furniture"
    room_id: Optional[str] = None


@dataclass(frozen=True)
class Opening:
    id: str
    kind: str  # "door" or "window"
    rect: Rect
    clearance_rect: Rect
    swing_direction: Optional[str] = None


@dataclass(frozen=True)
class Floorplan:
    bounds: Rect
    rooms: tuple[Room, ...] = ()
    furniture: tuple[Furniture, ...] = ()
    openings: tuple[Opening, ...] = ()
    units: str = "cm"
    min_walkway: float = DEFAULT_MIN_WALKWAY


@dataclass(frozen=True)
class Defect:
    rule_id: str
    category: str
    severity: str
    element_ids: tuple[str, ...]
    coordinates: dict[str, float]
    message: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "category": self.category,
            "severity": self.severity,
            "element_ids": list(self.element_ids),
            "coordinates": dict(self.coordinates),
            "message": self.message,
        }


def _compute_opening_clearance(
    raw: dict[str, Any],
    rect: Rect,
    kind: str,
    prefix: str,
) -> tuple[Rect, Optional[str]]:
    if "clearance" in raw and raw["clearance"] is not None:
        c_raw = raw["clearance"]
        if not isinstance(c_raw, dict):
            raise FloorplanError(f"{prefix}.clearance must be an object.")
        return _parse_rect(c_raw, f"{prefix}.clearance"), None

    direction_raw = raw.get("swing_direction") or raw.get("direction") or raw.get("side")
    direction = direction_raw.strip().lower() if isinstance(direction_raw, str) else None

    if "clearance_depth" in raw and raw["clearance_depth"] is not None:
        depth = _require_number(raw["clearance_depth"], f"{prefix}.clearance_depth", positive=True)
    elif direction is not None:
        depth = (
            DEFAULT_DIRECTIONAL_DOOR_CLEARANCE
            if kind == "door"
            else DEFAULT_DIRECTIONAL_WINDOW_CLEARANCE
        )
    else:
        depth = DEFAULT_DOOR_CLEARANCE if kind == "door" else DEFAULT_WINDOW_CLEARANCE

    if direction is None:
        return rect.expanded(depth), None

    if direction in ("north", "up"):
        return Rect(rect.x, rect.y - depth, rect.width, depth), direction
    if direction in ("south", "down"):
        return Rect(rect.x, rect.y2, rect.width, depth), direction
    if direction in ("west", "left"):
        return Rect(rect.x - depth, rect.y, depth, rect.height), direction
    if direction in ("east", "right"):
        return Rect(rect.x2, rect.y, depth, rect.height), direction

    raise FloorplanError(
        f"{prefix} has unsupported direction '{direction_raw}'. "
        "Expected north/south/east/west or up/down/left/right."
    )


def parse_floorplan(data: Any) -> Floorplan:
    """Validate and parse a decoded JSON object into a Floorplan."""
    if not isinstance(data, dict):
        raise FloorplanError("Floorplan JSON root must be an object.")

    # Parse bounds: either 'bounds' object or top-level 'width'/'height'
    if "bounds" in data:
        bounds_raw = data["bounds"]
        if not isinstance(bounds_raw, dict):
            raise FloorplanError("Field 'bounds' must be an object.")
        bx = _require_number(bounds_raw.get("x", 0.0), "bounds.x")
        by = _require_number(bounds_raw.get("y", 0.0), "bounds.y")
        if "width" not in bounds_raw or "height" not in bounds_raw:
            raise FloorplanError("Field 'bounds' must include 'width' and 'height'.")
        bw = _require_number(bounds_raw["width"], "bounds.width", positive=True)
        bh = _require_number(bounds_raw["height"], "bounds.height", positive=True)
        bounds = Rect(bx, by, bw, bh)
    elif "width" in data and "height" in data:
        bw = _require_number(data["width"], "width", positive=True)
        bh = _require_number(data["height"], "height", positive=True)
        bounds = Rect(0.0, 0.0, bw, bh)
    else:
        raise FloorplanError(
            "Floorplan must define 'bounds' ({x, y, width, height}) or top-level 'width' and 'height'."
        )

    units = "cm"
    if "units" in data and data["units"] is not None:
        units = _require_nonempty_str(data["units"], "units")

    min_walkway = DEFAULT_MIN_WALKWAY
    if "min_walkway" in data and data["min_walkway"] is not None:
        min_walkway = _require_number(data["min_walkway"], "min_walkway", positive=True)

    seen_ids: set[str] = set()

    def register_id(element_id: str, kind_label: str) -> None:
        if element_id in seen_ids:
            raise FloorplanError(f"Duplicate element id '{element_id}' ({kind_label}).")
        seen_ids.add(element_id)

    # Parse rooms
    rooms_raw = data.get("rooms", [])
    if not isinstance(rooms_raw, list):
        raise FloorplanError("Field 'rooms' must be a list.")
    rooms: list[Room] = []
    for idx, item in enumerate(rooms_raw):
        prefix = f"rooms[{idx}]"
        if not isinstance(item, dict):
            raise FloorplanError(f"{prefix} must be an object.")
        rid = _require_nonempty_str(item.get("id"), f"{prefix}.id")
        register_id(rid, "room")
        rect = _parse_rect(item, prefix)
        name = str(item.get("name", "")) if item.get("name") is not None else ""
        kind = str(item.get("type", "room")) if item.get("type") is not None else "room"
        rooms.append(Room(id=rid, rect=rect, name=name, kind=kind))

    # Parse furniture
    furniture_raw = data.get("furniture", [])
    if not isinstance(furniture_raw, list):
        raise FloorplanError("Field 'furniture' must be a list.")
    furniture: list[Furniture] = []
    for idx, item in enumerate(furniture_raw):
        prefix = f"furniture[{idx}]"
        if not isinstance(item, dict):
            raise FloorplanError(f"{prefix} must be an object.")
        fid = _require_nonempty_str(item.get("id"), f"{prefix}.id")
        register_id(fid, "furniture")
        rect = _parse_rect(item, prefix)
        name = str(item.get("name", "")) if item.get("name") is not None else ""
        kind = str(item.get("type", "furniture")) if item.get("type") is not None else "furniture"
        room_id = item.get("room_id")
        if room_id is not None:
            room_id = _require_nonempty_str(room_id, f"{prefix}.room_id")
        furniture.append(Furniture(id=fid, rect=rect, name=name, kind=kind, room_id=room_id))

    # Parse openings (from 'openings', plus optional 'doors' and 'windows')
    openings: list[Opening] = []
    opening_sources: list[tuple[str, Any, Optional[str]]] = [
        ("openings", data.get("openings", []), None),
        ("doors", data.get("doors", []), "door"),
        ("windows", data.get("windows", []), "window"),
    ]
    for source_name, items_raw, forced_kind in opening_sources:
        if not isinstance(items_raw, list):
            raise FloorplanError(f"Field '{source_name}' must be a list.")
        for idx, item in enumerate(items_raw):
            prefix = f"{source_name}[{idx}]"
            if not isinstance(item, dict):
                raise FloorplanError(f"{prefix} must be an object.")
            oid = _require_nonempty_str(item.get("id"), f"{prefix}.id")
            register_id(oid, source_name)
            kind_raw = forced_kind if forced_kind is not None else item.get("type")
            kind = _require_nonempty_str(kind_raw, f"{prefix}.type").lower()
            if kind not in ("door", "window"):
                raise FloorplanError(f"{prefix}.type must be 'door' or 'window' (got '{kind}').")
            rect = _parse_rect(item, prefix)
            clearance_rect, swing_dir = _compute_opening_clearance(item, rect, kind, prefix)
            openings.append(
                Opening(
                    id=oid,
                    kind=kind,
                    rect=rect,
                    clearance_rect=clearance_rect,
                    swing_direction=swing_dir,
                )
            )

    return Floorplan(
        bounds=bounds,
        rooms=tuple(rooms),
        furniture=tuple(furniture),
        openings=tuple(openings),
        units=units,
        min_walkway=min_walkway,
    )


def load_floorplan(path: str | Path) -> Floorplan:
    """Load and parse a floorplan JSON file from *path*."""
    file_path = Path(path)
    try:
        raw_text = file_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise FloorplanError(f"Unable to read '{file_path}': {exc}") from exc

    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise FloorplanError(f"Invalid JSON in '{file_path}': {exc}") from exc

    return parse_floorplan(data)
