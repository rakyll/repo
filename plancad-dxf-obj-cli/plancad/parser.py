"""JSON parser for floorplan-svg-area-cli compatible schemas."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any, Optional, Union

from .errors import ParseError
from .models import Door, Floorplan, Point2D, Room, Wall, Window


def _as_float(value: Any, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ParseError(f"Field '{field_name}' must be a number, got {type(value).__name__}")
    result = float(value)
    if result != result or result in (float("inf"), float("-inf")):
        raise ParseError(f"Field '{field_name}' must be a finite number")
    return result


def _as_optional_float(value: Any, field_name: str) -> Optional[float]:
    if value is None:
        return None
    return _as_float(value, field_name)


def _as_str(value: Any, field_name: str) -> str:
    if not isinstance(value, str):
        raise ParseError(f"Field '{field_name}' must be a string, got {type(value).__name__}")
    return value


def _parse_point(raw: Any, field_name: str) -> Point2D:
    if isinstance(raw, (list, tuple)):
        if len(raw) != 2:
            raise ParseError(f"Point '{field_name}' must have 2 coordinates, got {len(raw)}")
        return Point2D(_as_float(raw[0], f"{field_name}[0]"), _as_float(raw[1], f"{field_name}[1]"))
    if isinstance(raw, dict):
        if "x" not in raw or "y" not in raw:
            raise ParseError(f"Point '{field_name}' object must contain 'x' and 'y'")
        return Point2D(_as_float(raw["x"], f"{field_name}.x"), _as_float(raw["y"], f"{field_name}.y"))
    raise ParseError(f"Point '{field_name}' must be [x, y] or {{x, y}}, got {type(raw).__name__}")


def _parse_room(raw: Any, index: int) -> Room:
    if not isinstance(raw, dict):
        raise ParseError(f"rooms[{index}] must be an object")

    room_id = _as_str(raw["id"], f"rooms[{index}].id") if "id" in raw else f"room_{index + 1}"
    if "name" in raw:
        name = _as_str(raw["name"], f"rooms[{index}].name")
    elif "label" in raw:
        name = _as_str(raw["label"], f"rooms[{index}].label")
    else:
        name = room_id

    raw_points = raw.get("points") or raw.get("polygon") or raw.get("vertices")
    if raw_points is not None:
        if not isinstance(raw_points, list):
            raise ParseError(f"rooms[{index}].points must be a list")
        points = [_parse_point(pt, f"rooms[{index}].points[{i}]") for i, pt in enumerate(raw_points)]
    elif "x" in raw and "y" in raw and ("width" in raw or "w" in raw) and ("height" in raw or "h" in raw):
        x = _as_float(raw["x"], f"rooms[{index}].x")
        y = _as_float(raw["y"], f"rooms[{index}].y")
        w_key = "width" if "width" in raw else "w"
        h_key = "height" if "height" in raw else "h"
        w = _as_float(raw[w_key], f"rooms[{index}].{w_key}")
        h = _as_float(raw[h_key], f"rooms[{index}].{h_key}")
        points = [
            Point2D(x, y),
            Point2D(x + w, y),
            Point2D(x + w, y + h),
            Point2D(x, y + h),
        ]
    else:
        raise ParseError(f"rooms[{index}] must define 'points'/'polygon' or 'x', 'y', 'width', 'height'")

    elevation_raw = raw.get("floor_elevation", raw.get("elevation", 0.0))
    floor_elevation = _as_float(elevation_raw, f"rooms[{index}].floor_elevation")
    room_type_raw = raw.get("type", raw.get("room_type", ""))
    room_type = _as_str(room_type_raw, f"rooms[{index}].type") if room_type_raw is not None else ""

    return Room(
        id=room_id,
        name=name,
        points=points,
        floor_elevation=floor_elevation,
        room_type=room_type,
    )


def _parse_wall(raw: Any, index: int) -> Wall:
    if not isinstance(raw, dict):
        raise ParseError(f"walls[{index}] must be an object")

    wall_id = _as_str(raw["id"], f"walls[{index}].id") if "id" in raw else f"wall_{index + 1}"

    if "start" in raw and "end" in raw:
        start = _parse_point(raw["start"], f"walls[{index}].start")
        end = _parse_point(raw["end"], f"walls[{index}].end")
    elif all(k in raw for k in ("x1", "y1", "x2", "y2")):
        start = Point2D(_as_float(raw["x1"], f"walls[{index}].x1"), _as_float(raw["y1"], f"walls[{index}].y1"))
        end = Point2D(_as_float(raw["x2"], f"walls[{index}].x2"), _as_float(raw["y2"], f"walls[{index}].y2"))
    else:
        raise ParseError(f"walls[{index}] must define 'start' and 'end' (or 'x1', 'y1', 'x2', 'y2')")

    thickness = _as_float(raw.get("thickness", 0.2), f"walls[{index}].thickness")
    height = _as_optional_float(raw.get("height"), f"walls[{index}].height")

    return Wall(id=wall_id, start=start, end=end, thickness=thickness, height=height)


def _parse_opening_position(raw: dict[str, Any], prefix: str) -> Optional[Point2D]:
    if "position" in raw and raw["position"] is not None:
        return _parse_point(raw["position"], f"{prefix}.position")
    if "x" in raw and "y" in raw:
        return Point2D(_as_float(raw["x"], f"{prefix}.x"), _as_float(raw["y"], f"{prefix}.y"))
    return None


def _parse_door(raw: Any, index: int) -> Door:
    if not isinstance(raw, dict):
        raise ParseError(f"doors[{index}] must be an object")

    door_id = _as_str(raw["id"], f"doors[{index}].id") if "id" in raw else f"door_{index + 1}"
    wall_id = _as_str(raw["wall_id"], f"doors[{index}].wall_id") if "wall_id" in raw and raw["wall_id"] is not None else ""
    offset = _as_optional_float(raw.get("offset"), f"doors[{index}].offset")
    position = _parse_opening_position(raw, f"doors[{index}]")

    width = _as_float(raw.get("width", 0.9), f"doors[{index}].width")
    height = _as_float(raw.get("height", 2.1), f"doors[{index}].height")
    sill_raw = raw.get("sill_height", raw.get("sill", 0.0))
    sill_height = _as_float(sill_raw, f"doors[{index}].sill_height")

    swing_raw = raw.get("swing", "left")
    swing = str(swing_raw) if isinstance(swing_raw, (str, int, float)) and not isinstance(swing_raw, bool) else "left"
    hinge_raw = raw.get("hinge", "start")
    hinge = _as_str(hinge_raw, f"doors[{index}].hinge")

    return Door(
        id=door_id,
        wall_id=wall_id,
        offset=offset,
        width=width,
        height=height,
        sill_height=sill_height,
        swing=swing,
        hinge=hinge,
        position=position,
    )


def _parse_window(raw: Any, index: int) -> Window:
    if not isinstance(raw, dict):
        raise ParseError(f"windows[{index}] must be an object")

    win_id = _as_str(raw["id"], f"windows[{index}].id") if "id" in raw else f"window_{index + 1}"
    wall_id = _as_str(raw["wall_id"], f"windows[{index}].wall_id") if "wall_id" in raw and raw["wall_id"] is not None else ""
    offset = _as_optional_float(raw.get("offset"), f"windows[{index}].offset")
    position = _parse_opening_position(raw, f"windows[{index}]")

    width = _as_float(raw.get("width", 1.2), f"windows[{index}].width")
    height = _as_float(raw.get("height", 1.2), f"windows[{index}].height")
    sill_raw = raw.get("sill_height", raw.get("sill", 0.9))
    sill_height = _as_float(sill_raw, f"windows[{index}].sill_height")

    return Window(
        id=win_id,
        wall_id=wall_id,
        offset=offset,
        width=width,
        height=height,
        sill_height=sill_height,
        position=position,
    )


def parse_floorplan_dict(data: Any) -> Floorplan:
    """Parse a Python dictionary into a Floorplan model."""
    if not isinstance(data, dict):
        raise ParseError(f"Top-level JSON must be an object, got {type(data).__name__}")

    title = _as_str(data.get("title", "Untitled Floorplan"), "title")
    units = _as_str(data.get("units", "m"), "units")
    scale = _as_float(data.get("scale", 1.0), "scale")
    width = _as_optional_float(data.get("width"), "width")
    height = _as_optional_float(data.get("height"), "height")

    raw_rooms = data.get("rooms", [])
    raw_walls = data.get("walls", [])
    raw_doors = data.get("doors", [])
    raw_windows = data.get("windows", [])
    raw_furniture = data.get("furniture", [])

    if not isinstance(raw_rooms, list):
        raise ParseError("Field 'rooms' must be a list")
    if not isinstance(raw_walls, list):
        raise ParseError("Field 'walls' must be a list")
    if not isinstance(raw_doors, list):
        raise ParseError("Field 'doors' must be a list")
    if not isinstance(raw_windows, list):
        raise ParseError("Field 'windows' must be a list")
    if not isinstance(raw_furniture, list):
        raise ParseError("Field 'furniture' must be a list")

    rooms = [_parse_room(r, i) for i, r in enumerate(raw_rooms)]
    walls = [_parse_wall(w, i) for i, w in enumerate(raw_walls)]
    doors = [_parse_door(d, i) for i, d in enumerate(raw_doors)]
    windows = [_parse_window(win, i) for i, win in enumerate(raw_windows)]

    return Floorplan(
        title=title,
        units=units,
        scale=scale,
        width=width,
        height=height,
        rooms=rooms,
        walls=walls,
        doors=doors,
        windows=windows,
        furniture=list(raw_furniture),
    )


def parse_floorplan_json(raw_text: str) -> Floorplan:
    """Parse a JSON string into a Floorplan model."""
    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ParseError(f"Invalid JSON input: {exc}") from exc
    return parse_floorplan_dict(data)


def parse_floorplan_file(source: Union[str, Path]) -> Floorplan:
    """Parse a floorplan JSON file path or '-' for stdin."""
    if str(source) == "-":
        raw_text = sys.stdin.read()
        if not raw_text.strip():
            raise ParseError("Empty JSON input from stdin")
        return parse_floorplan_json(raw_text)

    path = Path(source)
    if not path.exists():
        raise ParseError(f"Input file not found: {path}")
    if not path.is_file():
        raise ParseError(f"Input path is not a file: {path}")

    try:
        raw_text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ParseError(f"Failed to read input file '{path}': {exc}") from exc

    return parse_floorplan_json(raw_text)
