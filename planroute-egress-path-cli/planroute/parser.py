"""JSON parser and unit normalizer for 2D floorplans."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from .errors import ParseError
from .models import (
    SUPPORTED_UNITS,
    Door,
    ExitMarker,
    FloorPlan,
    Furniture,
    Room,
    Wall,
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


def _as_bool(value: Any, path: str) -> bool:
    if not isinstance(value, bool):
        raise ParseError(f"expected boolean, got {type(value).__name__}", path)
    return value


def _as_float(value: Any, path: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ParseError(f"expected number, got {type(value).__name__}", path)
    result = float(value)
    if not math.isfinite(result):
        raise ParseError("number must be finite", path)
    return result


def _as_positive_float(value: Any, path: str) -> float:
    result = _as_float(value, path)
    if result <= 0.0:
        raise ParseError("must be > 0", path)
    return result


def _req(obj: dict[str, Any], key: str, path: str) -> Any:
    if key not in obj:
        raise ParseError(f"missing required field '{key}'", path)
    return obj[key]


def _parse_str_list(value: Any, path: str) -> tuple[str, ...]:
    if value is None:
        return ()
    items = _as_list(value, path)
    return tuple(_as_str(item, f"{path}[{i}]") for i, item in enumerate(items))


def _parse_room(raw: Any, index: int, factor: float) -> Room:
    path = f"rooms[{index}]"
    obj = _as_dict(raw, path)
    room_id = _as_str(_req(obj, "id", path), f"{path}.id")
    name = _as_str(obj.get("name", room_id), f"{path}.name")
    x = _as_float(_req(obj, "x", path), f"{path}.x") * factor
    y = _as_float(_req(obj, "y", path), f"{path}.y") * factor
    width = _as_positive_float(_req(obj, "width", path), f"{path}.width") * factor
    height = _as_positive_float(_req(obj, "height", path), f"{path}.height") * factor

    kind_raw = obj.get("kind", obj.get("type", obj.get("role", "room")))
    kind = _as_str(kind_raw, f"{path}.kind").lower()
    if "is_corridor" in obj:
        is_corridor = _as_bool(obj["is_corridor"], f"{path}.is_corridor")
    else:
        is_corridor = kind in {"corridor", "hallway", "hall", "passage"}

    default_color = "#fef3c7" if is_corridor else "#f8fafc"
    color = _as_str(obj.get("color", default_color), f"{path}.color")
    label_raw = obj.get("label")
    label = _as_str(label_raw, f"{path}.label", allow_empty=True) if label_raw is not None else None
    open_to = _parse_str_list(obj.get("open_to"), f"{path}.open_to")
    return Room(
        id=room_id,
        name=name,
        x=x,
        y=y,
        width=width,
        height=height,
        kind=kind,
        is_corridor=is_corridor,
        color=color,
        label=label,
        open_to=open_to,
    )


def _parse_wall(raw: Any, index: int, factor: float) -> Wall:
    path = f"walls[{index}]"
    obj = _as_dict(raw, path)
    wall_id = _as_str(_req(obj, "id", path), f"{path}.id")
    x1 = _as_float(_req(obj, "x1", path), f"{path}.x1") * factor
    y1 = _as_float(_req(obj, "y1", path), f"{path}.y1") * factor
    x2 = _as_float(_req(obj, "x2", path), f"{path}.x2") * factor
    y2 = _as_float(_req(obj, "y2", path), f"{path}.y2") * factor
    thickness = _as_positive_float(obj.get("thickness", 0.15 / factor), f"{path}.thickness") * factor
    kind = _as_str(obj.get("kind", "interior"), f"{path}.kind").lower()
    return Wall(
        id=wall_id,
        x1=x1,
        y1=y1,
        x2=x2,
        y2=y2,
        thickness=thickness,
        kind=kind,
    )


def _parse_door(raw: Any, index: int, factor: float) -> Door:
    path = f"doors[{index}]"
    obj = _as_dict(raw, path)
    door_id = _as_str(_req(obj, "id", path), f"{path}.id")
    x = _as_float(_req(obj, "x", path), f"{path}.x") * factor
    y = _as_float(_req(obj, "y", path), f"{path}.y") * factor
    width = _as_positive_float(_req(obj, "width", path), f"{path}.width") * factor
    orientation = _as_str(obj.get("orientation", "horizontal"), f"{path}.orientation").lower()
    if orientation not in {"horizontal", "vertical"}:
        raise ParseError(f"orientation must be 'horizontal' or 'vertical', got '{orientation}'", f"{path}.orientation")
    swing = _as_str(obj.get("swing", "inward"), f"{path}.swing")
    wall_id_raw = obj.get("wall_id")
    wall_id = _as_str(wall_id_raw, f"{path}.wall_id") if wall_id_raw is not None else None
    room_id_raw = obj.get("room_id")
    room_id = _as_str(room_id_raw, f"{path}.room_id") if room_id_raw is not None else None
    connects = _parse_str_list(obj.get("connects"), f"{path}.connects")
    kind = _as_str(obj.get("kind", "interior"), f"{path}.kind").lower()

    is_exit = False
    for flag_key in ("is_exit", "exit", "exterior"):
        if flag_key in obj:
            is_exit = is_exit or _as_bool(obj[flag_key], f"{path}.{flag_key}")
    if kind in {"exit", "exterior", "egress"}:
        is_exit = True

    return Door(
        id=door_id,
        x=x,
        y=y,
        width=width,
        orientation=orientation,
        swing=swing,
        wall_id=wall_id,
        room_id=room_id,
        connects=connects,
        is_exit=is_exit,
        kind=kind,
    )


def _parse_exit(raw: Any, index: int, factor: float) -> ExitMarker:
    path = f"exits[{index}]"
    obj = _as_dict(raw, path)
    exit_id = _as_str(_req(obj, "id", path), f"{path}.id")
    x = _as_float(_req(obj, "x", path), f"{path}.x") * factor
    y = _as_float(_req(obj, "y", path), f"{path}.y") * factor
    width_raw = obj.get("width")
    width = _as_positive_float(width_raw, f"{path}.width") * factor if width_raw is not None else 0.9
    room_id_raw = obj.get("room_id")
    room_id = _as_str(room_id_raw, f"{path}.room_id") if room_id_raw is not None else None
    door_id_raw = obj.get("door_id")
    door_id = _as_str(door_id_raw, f"{path}.door_id") if door_id_raw is not None else None
    label = _as_str(obj.get("label", "EXIT"), f"{path}.label")
    return ExitMarker(
        id=exit_id,
        x=x,
        y=y,
        width=width,
        room_id=room_id,
        door_id=door_id,
        label=label,
    )


def _parse_furniture(raw: Any, index: int, factor: float) -> Furniture:
    path = f"furniture[{index}]"
    obj = _as_dict(raw, path)
    furn_id = _as_str(_req(obj, "id", path), f"{path}.id")
    name = _as_str(obj.get("name", furn_id), f"{path}.name")
    x = _as_float(_req(obj, "x", path), f"{path}.x") * factor
    y = _as_float(_req(obj, "y", path), f"{path}.y") * factor
    width = _as_positive_float(_req(obj, "width", path), f"{path}.width") * factor
    height = _as_positive_float(_req(obj, "height", path), f"{path}.height") * factor
    room_id_raw = obj.get("room_id")
    room_id = _as_str(room_id_raw, f"{path}.room_id") if room_id_raw is not None else None
    color = _as_str(obj.get("color", "#cbd5e1"), f"{path}.color")
    return Furniture(
        id=furn_id,
        name=name,
        x=x,
        y=y,
        width=width,
        height=height,
        room_id=room_id,
        color=color,
    )


def _check_unique_ids(items: tuple[Any, ...], kind: str) -> None:
    seen: set[str] = set()
    for item in items:
        if item.id in seen:
            raise ParseError(f"duplicate {kind} id '{item.id}'", kind)
        seen.add(item.id)


def parse_floorplan(raw: dict[str, Any]) -> FloorPlan:
    """Parse a raw JSON dict into a meter-normalized FloorPlan."""
    obj = _as_dict(raw, "root")
    title = _as_str(obj.get("title", "FloorPlan"), "title")
    units = _as_str(obj.get("units", "m"), "units").lower()
    if units not in SUPPORTED_UNITS:
        supported = ", ".join(sorted(SUPPORTED_UNITS))
        raise ParseError(f"unsupported units '{units}' (expected one of: {supported})", "units")
    scale = _as_positive_float(obj.get("scale", 1.0), "scale")
    factor = SUPPORTED_UNITS[units] * scale

    rooms = tuple(
        _parse_room(r, i, factor)
        for i, r in enumerate(_as_list(obj.get("rooms", []), "rooms"))
    )
    walls = tuple(
        _parse_wall(w, i, factor)
        for i, w in enumerate(_as_list(obj.get("walls", []), "walls"))
    )
    doors = tuple(
        _parse_door(d, i, factor)
        for i, d in enumerate(_as_list(obj.get("doors", []), "doors"))
    )
    exits = tuple(
        _parse_exit(e, i, factor)
        for i, e in enumerate(_as_list(obj.get("exits", []), "exits"))
    )
    furniture = tuple(
        _parse_furniture(f, i, factor)
        for i, f in enumerate(_as_list(obj.get("furniture", []), "furniture"))
    )

    _check_unique_ids(rooms, "rooms")
    _check_unique_ids(walls, "walls")
    _check_unique_ids(doors, "doors")
    _check_unique_ids(exits, "exits")
    _check_unique_ids(furniture, "furniture")

    width_raw = obj.get("width")
    height_raw = obj.get("height")
    width = _as_positive_float(width_raw, "width") * factor if width_raw is not None else None
    height = _as_positive_float(height_raw, "height") * factor if height_raw is not None else None

    return FloorPlan(
        title=title,
        units=units,
        scale=scale,
        rooms=rooms,
        walls=walls,
        doors=doors,
        exits=exits,
        furniture=furniture,
        width=width,
        height=height,
    )


def load_floorplan(path: str | Path) -> FloorPlan:
    """Load and parse a floorplan JSON file from disk."""
    file_path = Path(path)
    try:
        text = file_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ParseError(f"cannot read file '{file_path}': {exc}") from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ParseError(f"invalid JSON in '{file_path}': {exc}") from exc
    return parse_floorplan(data)
