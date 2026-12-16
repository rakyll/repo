"""Declarative JSON parser and normalizer for floorplan specifications."""

from __future__ import annotations

import json
import math
from typing import Any

from .errors import ParseError
from .models import (
    SUPPORTED_UNITS,
    Door,
    FloorPlan,
    Furniture,
    Room,
    Wall,
    Window,
)


def _as_dict(value: Any, path: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ParseError(f"expected object, got {type(value).__name__}", path)
    return value


def _as_list(value: Any, path: str) -> list[Any]:
    if not isinstance(value, list):
        raise ParseError(f"expected array, got {type(value).__name__}", path)
    return value


def _as_str(value: Any, path: str, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise ParseError(f"expected string, got {type(value).__name__}", path)
    if not allow_empty and not value.strip():
        raise ParseError("must not be empty", path)
    return value


def _as_float(value: Any, path: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ParseError(f"expected number, got {type(value).__name__}", path)
    result = float(value)
    if not math.isfinite(result):
        raise ParseError("number must be finite", path)
    return result


def _req(obj: dict[str, Any], key: str, path: str) -> Any:
    if key not in obj:
        raise ParseError(f"missing required field '{key}'", path)
    return obj[key]


def _parse_room(raw: Any, index: int, scale: float) -> Room:
    path = f"rooms[{index}]"
    obj = _as_dict(raw, path)
    room_id = _as_str(_req(obj, "id", path), f"{path}.id")
    name = _as_str(obj.get("name", room_id), f"{path}.name")
    x = _as_float(_req(obj, "x", path), f"{path}.x") * scale
    y = _as_float(_req(obj, "y", path), f"{path}.y") * scale
    width = _as_float(_req(obj, "width", path), f"{path}.width") * scale
    height = _as_float(_req(obj, "height", path), f"{path}.height") * scale
    color = _as_str(obj.get("color", "#f8fafc"), f"{path}.color")
    label_raw = obj.get("label")
    label = _as_str(label_raw, f"{path}.label", allow_empty=True) if label_raw is not None else None
    return Room(
        id=room_id,
        name=name,
        x=x,
        y=y,
        width=width,
        height=height,
        color=color,
        label=label,
    )


def _parse_wall(raw: Any, index: int, scale: float) -> Wall:
    path = f"walls[{index}]"
    obj = _as_dict(raw, path)
    wall_id = _as_str(_req(obj, "id", path), f"{path}.id")
    x1 = _as_float(_req(obj, "x1", path), f"{path}.x1") * scale
    y1 = _as_float(_req(obj, "y1", path), f"{path}.y1") * scale
    x2 = _as_float(_req(obj, "x2", path), f"{path}.x2") * scale
    y2 = _as_float(_req(obj, "y2", path), f"{path}.y2") * scale
    thickness = _as_float(obj.get("thickness", 0.15), f"{path}.thickness") * scale
    kind = _as_str(obj.get("kind", "interior"), f"{path}.kind")
    return Wall(
        id=wall_id,
        x1=x1,
        y1=y1,
        x2=x2,
        y2=y2,
        thickness=thickness,
        kind=kind,
    )


def _parse_door(raw: Any, index: int, scale: float) -> Door:
    path = f"doors[{index}]"
    obj = _as_dict(raw, path)
    door_id = _as_str(_req(obj, "id", path), f"{path}.id")
    x = _as_float(_req(obj, "x", path), f"{path}.x") * scale
    y = _as_float(_req(obj, "y", path), f"{path}.y") * scale
    width = _as_float(_req(obj, "width", path), f"{path}.width") * scale
    orientation = _as_str(obj.get("orientation", "horizontal"), f"{path}.orientation")
    swing = _as_str(obj.get("swing", "inward"), f"{path}.swing")
    wall_id_raw = obj.get("wall_id")
    wall_id = _as_str(wall_id_raw, f"{path}.wall_id") if wall_id_raw is not None else None
    room_id_raw = obj.get("room_id")
    room_id = _as_str(room_id_raw, f"{path}.room_id") if room_id_raw is not None else None
    return Door(
        id=door_id,
        x=x,
        y=y,
        width=width,
        orientation=orientation,
        swing=swing,
        wall_id=wall_id,
        room_id=room_id,
    )


def _parse_window(raw: Any, index: int, scale: float) -> Window:
    path = f"windows[{index}]"
    obj = _as_dict(raw, path)
    win_id = _as_str(_req(obj, "id", path), f"{path}.id")
    x = _as_float(_req(obj, "x", path), f"{path}.x") * scale
    y = _as_float(_req(obj, "y", path), f"{path}.y") * scale
    width = _as_float(_req(obj, "width", path), f"{path}.width") * scale
    orientation = _as_str(obj.get("orientation", "horizontal"), f"{path}.orientation")
    wall_id_raw = obj.get("wall_id")
    wall_id = _as_str(wall_id_raw, f"{path}.wall_id") if wall_id_raw is not None else None
    room_id_raw = obj.get("room_id")
    room_id = _as_str(room_id_raw, f"{path}.room_id") if room_id_raw is not None else None
    return Window(
        id=win_id,
        x=x,
        y=y,
        width=width,
        orientation=orientation,
        wall_id=wall_id,
        room_id=room_id,
    )


def _parse_furniture(raw: Any, index: int, scale: float) -> Furniture:
    path = f"furniture[{index}]"
    obj = _as_dict(raw, path)
    furn_id = _as_str(_req(obj, "id", path), f"{path}.id")
    name = _as_str(obj.get("name", furn_id), f"{path}.name")
    x = _as_float(_req(obj, "x", path), f"{path}.x") * scale
    y = _as_float(_req(obj, "y", path), f"{path}.y") * scale
    width = _as_float(_req(obj, "width", path), f"{path}.width") * scale
    height = _as_float(_req(obj, "height", path), f"{path}.height") * scale
    room_id_raw = obj.get("room_id")
    room_id = _as_str(room_id_raw, f"{path}.room_id") if room_id_raw is not None else None
    rotation = _as_float(obj.get("rotation", 0.0), f"{path}.rotation")
    color = _as_str(obj.get("color", "#cbd5e1"), f"{path}.color")
    return Furniture(
        id=furn_id,
        name=name,
        x=x,
        y=y,
        width=width,
        height=height,
        room_id=room_id,
        rotation=rotation,
        color=color,
    )


def parse_floorplan(data: dict[str, Any]) -> FloorPlan:
    """Parse and normalize a floorplan dictionary into a FloorPlan model."""
    obj = _as_dict(data, "root")
    title = _as_str(obj.get("title", "FloorPlan"), "title")
    units = _as_str(obj.get("units", "m"), "units").lower()
    if units not in SUPPORTED_UNITS:
        supported = ", ".join(sorted(SUPPORTED_UNITS))
        raise ParseError(f"unsupported units '{units}' (expected one of: {supported})", "units")

    scale = _as_float(obj.get("scale", 1.0), "scale")
    if scale <= 0:
        raise ParseError("scale must be positive", "scale")

    plan_width = _as_float(obj["width"], "width") * scale if "width" in obj and obj["width"] is not None else None
    plan_height = _as_float(obj["height"], "height") * scale if "height" in obj and obj["height"] is not None else None

    rooms = tuple(_parse_room(item, idx, scale) for idx, item in enumerate(_as_list(obj.get("rooms", []), "rooms")))
    walls = tuple(_parse_wall(item, idx, scale) for idx, item in enumerate(_as_list(obj.get("walls", []), "walls")))
    doors = tuple(_parse_door(item, idx, scale) for idx, item in enumerate(_as_list(obj.get("doors", []), "doors")))
    windows = tuple(_parse_window(item, idx, scale) for idx, item in enumerate(_as_list(obj.get("windows", []), "windows")))
    furniture = tuple(
        _parse_furniture(item, idx, scale)
        for idx, item in enumerate(_as_list(obj.get("furniture", []), "furniture"))
    )

    return FloorPlan(
        title=title,
        units=units,
        scale=1.0,
        rooms=rooms,
        walls=walls,
        doors=doors,
        windows=windows,
        furniture=furniture,
        width=plan_width,
        height=plan_height,
    )


def parse_json(text: str) -> FloorPlan:
    """Parse a JSON string into a normalized FloorPlan model."""
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ParseError(f"invalid JSON: {exc.msg} (line {exc.lineno}, column {exc.colno})") from exc
    return parse_floorplan(raw)
