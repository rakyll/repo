"""Parser and unit normalizer for 2D JSON floorplans."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Optional

from .models import (
    Fixture,
    Floorplan,
    Opening,
    Point2D,
    Room,
    TakeoffParams,
    Wall,
)

UNIT_TO_METERS: dict[str, float] = {
    "m": 1.0,
    "cm": 0.01,
    "mm": 0.001,
    "ft": 0.3048,
    "in": 0.0254,
}


class FloorplanParseError(ValueError):
    """Raised when a floorplan JSON document is invalid or malformed."""


def _parse_point(raw: Any, context: str) -> Point2D:
    if isinstance(raw, (list, tuple)) and len(raw) >= 2:
        try:
            return (float(raw[0]), float(raw[1]))
        except (TypeError, ValueError) as exc:
            raise FloorplanParseError(f"Invalid point coordinates in {context}: {raw!r}") from exc
    if isinstance(raw, dict) and "x" in raw and "y" in raw:
        try:
            return (float(raw["x"]), float(raw["y"]))
        except (TypeError, ValueError) as exc:
            raise FloorplanParseError(f"Invalid point coordinates in {context}: {raw!r}") from exc
    raise FloorplanParseError(f"Expected [x, y] or {{x, y}} in {context}, got {raw!r}")


def _polygon_area_and_perimeter(points: list[Point2D]) -> tuple[float, float]:
    if len(points) < 3:
        raise FloorplanParseError(f"Polygon room requires at least 3 points, got {len(points)}")
    area_sum = 0.0
    perimeter = 0.0
    n = len(points)
    for i in range(n):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % n]
        area_sum += x1 * y2 - x2 * y1
        perimeter += math.hypot(x2 - x1, y2 - y1)
    return abs(area_sum) * 0.5, perimeter


def _polyline_length(points: list[Point2D]) -> float:
    if len(points) < 2:
        raise FloorplanParseError(f"Wall polyline requires at least 2 points, got {len(points)}")
    total = 0.0
    for i in range(len(points) - 1):
        x1, y1 = points[i]
        x2, y2 = points[i + 1]
        total += math.hypot(x2 - x1, y2 - y1)
    return total


def _non_negative_float(value: Any, field_name: str) -> float:
    try:
        num = float(value)
    except (TypeError, ValueError) as exc:
        raise FloorplanParseError(f"{field_name} must be a number, got {value!r}") from exc
    if math.isnan(num) or math.isinf(num) or num < 0:
        raise FloorplanParseError(f"{field_name} must be a finite non-negative number, got {value!r}")
    return num


def _positive_float(value: Any, field_name: str) -> float:
    num = _non_negative_float(value, field_name)
    if num <= 0:
        raise FloorplanParseError(f"{field_name} must be > 0, got {value!r}")
    return num


def _positive_int(value: Any, field_name: str) -> int:
    if isinstance(value, bool):
        raise FloorplanParseError(f"{field_name} must be an integer, got {value!r}")
    try:
        num = int(value)
    except (TypeError, ValueError) as exc:
        raise FloorplanParseError(f"{field_name} must be an integer, got {value!r}") from exc
    if num < 1:
        raise FloorplanParseError(f"{field_name} must be >= 1, got {value!r}")
    return num


def _parse_room(raw: Any, idx: int, linear_factor: float) -> Room:
    if not isinstance(raw, dict):
        raise FloorplanParseError(f"rooms[{idx}] must be an object")

    room_id = str(raw.get("id") or f"room-{idx + 1}")
    name = str(raw.get("name") or raw.get("label") or room_id)

    points_raw = raw.get("points") or raw.get("vertices") or raw.get("polygon")
    if points_raw is not None:
        if not isinstance(points_raw, list):
            raise FloorplanParseError(f"rooms[{idx}].points must be a list")
        pts = [_parse_point(p, f"rooms[{idx}].points[{i}]") for i, p in enumerate(points_raw)]
        raw_area, raw_perim = _polygon_area_and_perimeter(pts)
        area_m2 = raw_area * (linear_factor ** 2)
        perimeter_m = raw_perim * linear_factor
    elif ("width" in raw or "w" in raw) and ("height" in raw or "h" in raw or "length" in raw or "depth" in raw):
        w_val = raw.get("width", raw.get("w"))
        h_val = raw.get("height", raw.get("h", raw.get("length", raw.get("depth"))))
        w = _non_negative_float(w_val, f"rooms[{idx}].width") * linear_factor
        h = _non_negative_float(h_val, f"rooms[{idx}].height") * linear_factor
        area_m2 = w * h
        perimeter_m = 2.0 * (w + h)
    elif "area" in raw:
        area_m2 = _non_negative_float(raw["area"], f"rooms[{idx}].area") * (linear_factor ** 2)
        perimeter_m = (
            _non_negative_float(raw["perimeter"], f"rooms[{idx}].perimeter") * linear_factor
            if "perimeter" in raw
            else 0.0
        )
    else:
        raise FloorplanParseError(
            f"rooms[{idx}] must define 'points', ('width' and 'height'), or 'area'"
        )

    ceiling_height_m: Optional[float] = None
    if raw.get("ceiling_height") is not None:
        ceiling_height_m = (
            _positive_float(raw["ceiling_height"], f"rooms[{idx}].ceiling_height")
            * linear_factor
        )

    waste_pct: Optional[float] = None
    if raw.get("waste_pct") is not None:
        waste_pct = _non_negative_float(raw["waste_pct"], f"rooms[{idx}].waste_pct")

    floor_material = str(
        raw.get("floor_material")
        or raw.get("floor_finish")
        or raw.get("finish")
        or raw.get("material")
        or "default"
    )
    wall_finish = str(raw.get("wall_finish") or "default")

    return Room(
        id=room_id,
        name=name,
        area_m2=area_m2,
        perimeter_m=perimeter_m,
        ceiling_height_m=ceiling_height_m,
        waste_pct=waste_pct,
        floor_material=floor_material,
        wall_finish=wall_finish,
    )


def _parse_wall(raw: Any, idx: int, linear_factor: float, default_sides: int) -> Wall:
    if not isinstance(raw, dict):
        raise FloorplanParseError(f"walls[{idx}] must be an object")

    wall_id = str(raw.get("id") or f"wall-{idx + 1}")

    if "length" in raw:
        length_m = _non_negative_float(raw["length"], f"walls[{idx}].length") * linear_factor
    elif "points" in raw:
        pts_raw = raw["points"]
        if not isinstance(pts_raw, list):
            raise FloorplanParseError(f"walls[{idx}].points must be a list")
        pts = [_parse_point(p, f"walls[{idx}].points[{i}]") for i, p in enumerate(pts_raw)]
        length_m = _polyline_length(pts) * linear_factor
    elif "start" in raw and "end" in raw:
        p1 = _parse_point(raw["start"], f"walls[{idx}].start")
        p2 = _parse_point(raw["end"], f"walls[{idx}].end")
        length_m = math.hypot(p2[0] - p1[0], p2[1] - p1[1]) * linear_factor
    elif all(k in raw for k in ("x1", "y1", "x2", "y2")):
        x1 = float(raw["x1"])
        y1 = float(raw["y1"])
        x2 = float(raw["x2"])
        y2 = float(raw["y2"])
        length_m = math.hypot(x2 - x1, y2 - y1) * linear_factor
    else:
        raise FloorplanParseError(
            f"walls[{idx}] must define 'start'/'end', 'x1/y1/x2/y2', 'points', or 'length'"
        )

    height_m: Optional[float] = None
    if raw.get("height") is not None:
        height_m = _positive_float(raw["height"], f"walls[{idx}].height") * linear_factor

    sides = (
        _positive_int(raw["sides"], f"walls[{idx}].sides")
        if raw.get("sides") is not None
        else default_sides
    )
    room_id = str(raw["room_id"]) if raw.get("room_id") is not None else None

    return Wall(
        id=wall_id,
        length_m=length_m,
        height_m=height_m,
        sides=sides,
        room_id=room_id,
    )


def _parse_opening(
    raw: Any, idx: int, kind: str, linear_factor: float, default_width_m: float
) -> Opening:
    if not isinstance(raw, dict):
        raise FloorplanParseError(f"{kind}s[{idx}] must be an object")

    opening_id = str(raw.get("id") or f"{kind}-{idx + 1}")
    if raw.get("width") is not None:
        width_m = _non_negative_float(raw["width"], f"{kind}s[{idx}].width") * linear_factor
    else:
        width_m = default_width_m

    height_m: Optional[float] = None
    if raw.get("height") is not None:
        height_m = _non_negative_float(raw["height"], f"{kind}s[{idx}].height") * linear_factor

    count = _positive_int(raw.get("count", 1), f"{kind}s[{idx}].count")
    material = str(raw.get("material") or raw.get("type") or raw.get("kind") or "default")
    room_id = str(raw["room_id"]) if raw.get("room_id") is not None else None

    return Opening(
        id=opening_id,
        kind=kind,
        width_m=width_m,
        height_m=height_m,
        count=count,
        material=material,
        room_id=room_id,
    )


def _parse_fixture(raw: Any, idx: int) -> Fixture:
    if not isinstance(raw, dict):
        raise FloorplanParseError(f"furniture[{idx}] must be an object")

    fixture_id = str(raw.get("id") or f"fixture-{idx + 1}")
    name = str(raw.get("name") or raw.get("type") or raw.get("kind") or raw.get("label") or "fixture")
    category = str(raw.get("category") or name)
    count = _positive_int(raw.get("count", 1), f"furniture[{idx}].count")
    room_id = str(raw["room_id"]) if raw.get("room_id") is not None else None

    return Fixture(
        id=fixture_id,
        name=name,
        category=category,
        count=count,
        room_id=room_id,
    )


def parse_floorplan_dict(data: dict[str, Any]) -> Floorplan:
    """Parse and normalize a floorplan dictionary into metric Floorplan model."""
    if not isinstance(data, dict):
        raise FloorplanParseError("Floorplan JSON root must be an object")

    title = str(data.get("title") or "Untitled Floorplan")
    raw_units = str(data.get("units") or "m").strip().lower()
    if raw_units not in UNIT_TO_METERS:
        supported = ", ".join(sorted(UNIT_TO_METERS))
        raise FloorplanParseError(f"Unsupported units {raw_units!r}; expected one of: {supported}")

    scale = _positive_float(data.get("scale", 1.0), "scale")
    linear_factor = UNIT_TO_METERS[raw_units] * scale

    takeoff_cfg = data.get("takeoff") if isinstance(data.get("takeoff"), dict) else {}

    def _get_param(key: str) -> Any:
        if key in data and data[key] is not None:
            return data[key]
        return takeoff_cfg.get(key)

    ceiling_raw = _get_param("ceiling_height")
    ceiling_height_m = (
        _positive_float(ceiling_raw, "ceiling_height") * linear_factor
        if ceiling_raw is not None
        else 2.7
    )

    door_h_raw = _get_param("door_height")
    door_height_m = (
        _positive_float(door_h_raw, "door_height") * linear_factor
        if door_h_raw is not None
        else 2.1
    )

    win_h_raw = _get_param("window_height")
    window_height_m = (
        _positive_float(win_h_raw, "window_height") * linear_factor
        if win_h_raw is not None
        else 1.2
    )

    waste_raw = _get_param("waste_pct")
    waste_pct = (
        _non_negative_float(waste_raw, "waste_pct")
        if waste_raw is not None
        else 10.0
    )

    sides_raw = _get_param("wall_sides")
    wall_sides = (
        _positive_int(sides_raw, "wall_sides")
        if sides_raw is not None
        else 1
    )

    params = TakeoffParams(
        ceiling_height_m=ceiling_height_m,
        door_height_m=door_height_m,
        window_height_m=window_height_m,
        waste_pct=waste_pct,
        wall_sides=wall_sides,
    )

    rooms_raw = data.get("rooms") or []
    if not isinstance(rooms_raw, list):
        raise FloorplanParseError("'rooms' must be a list")
    rooms = [_parse_room(r, i, linear_factor) for i, r in enumerate(rooms_raw)]

    walls_raw = data.get("walls") or []
    if not isinstance(walls_raw, list):
        raise FloorplanParseError("'walls' must be a list")
    walls = [_parse_wall(w, i, linear_factor, wall_sides) for i, w in enumerate(walls_raw)]

    doors_raw = data.get("doors") or []
    if not isinstance(doors_raw, list):
        raise FloorplanParseError("'doors' must be a list")
    doors = [_parse_opening(d, i, "door", linear_factor, 0.9) for i, d in enumerate(doors_raw)]

    windows_raw = data.get("windows") or []
    if not isinstance(windows_raw, list):
        raise FloorplanParseError("'windows' must be a list")
    windows = [
        _parse_opening(w, i, "window", linear_factor, 1.2) for i, w in enumerate(windows_raw)
    ]

    furniture_raw = data.get("furniture") or []
    if not isinstance(furniture_raw, list):
        raise FloorplanParseError("'furniture' must be a list")
    furniture = [_parse_fixture(f, i) for i, f in enumerate(furniture_raw)]

    return Floorplan(
        title=title,
        source_units=raw_units,
        scale=scale,
        rooms=rooms,
        walls=walls,
        doors=doors,
        windows=windows,
        furniture=furniture,
        params=params,
    )


def load_floorplan(path: str | Path) -> Floorplan:
    """Load and parse a 2D JSON floorplan from disk."""
    file_path = Path(path)
    try:
        raw_text = file_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise FloorplanParseError(f"Cannot read floorplan file {file_path}: {exc}") from exc

    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise FloorplanParseError(f"Invalid JSON in {file_path}: {exc}") from exc

    return parse_floorplan_dict(data)
