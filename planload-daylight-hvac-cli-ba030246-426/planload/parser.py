"""JSON parser and validator for floorplan specifications."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from planload.errors import ParseError, ValidationError
from planload.models import (
    ClimateConfig,
    FloorplanSpec,
    Point,
    RoomSpec,
    WallSpec,
    WindowSpec,
)

UNIT_TO_METERS: dict[str, float] = {
    "m": 1.0,
    "cm": 0.01,
    "mm": 0.001,
    "ft": 0.3048,
    "in": 0.0254,
}


def _as_float(value: Any, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError(f"Field '{field_name}' must be a number, got {type(value).__name__}.")
    return float(value)


def _as_positive_float(value: Any, field_name: str) -> float:
    val = _as_float(value, field_name)
    if val <= 0:
        raise ValidationError(f"Field '{field_name}' must be > 0, got {val}.")
    return val


def _parse_point(raw: Any, field_name: str) -> Point:
    if isinstance(raw, dict):
        if "x" not in raw or "y" not in raw:
            raise ValidationError(f"Point in '{field_name}' must contain 'x' and 'y'.")
        return Point(_as_float(raw["x"], f"{field_name}.x"), _as_float(raw["y"], f"{field_name}.y"))
    if isinstance(raw, (list, tuple)) and len(raw) == 2:
        return Point(_as_float(raw[0], f"{field_name}[0]"), _as_float(raw[1], f"{field_name}[1]"))
    raise ValidationError(f"Invalid point format in '{field_name}'. Expected [x, y] or {{'x': ..., 'y': ...}}.")


def _parse_climate(raw: Any) -> ClimateConfig:
    if raw is None:
        return ClimateConfig()
    if not isinstance(raw, dict):
        raise ValidationError("Field 'climate' must be an object.")
    defaults = ClimateConfig()
    return ClimateConfig(
        heating_delta_t_c=_as_float(raw.get("heating_delta_t_c", defaults.heating_delta_t_c), "climate.heating_delta_t_c"),
        cooling_delta_t_c=_as_float(raw.get("cooling_delta_t_c", defaults.cooling_delta_t_c), "climate.cooling_delta_t_c"),
        solar_irradiance_w_m2=_as_positive_float(
            raw.get("solar_irradiance_w_m2", defaults.solar_irradiance_w_m2),
            "climate.solar_irradiance_w_m2",
        ),
        infiltration_ach=_as_float(raw.get("infiltration_ach", defaults.infiltration_ach), "climate.infiltration_ach"),
        wall_u_value=_as_positive_float(raw.get("wall_u_value", defaults.wall_u_value), "climate.wall_u_value"),
        window_u_value=_as_positive_float(raw.get("window_u_value", defaults.window_u_value), "climate.window_u_value"),
        window_shgc=_as_float(raw.get("window_shgc", defaults.window_shgc), "climate.window_shgc"),
        roof_u_value=_as_positive_float(raw.get("roof_u_value", defaults.roof_u_value), "climate.roof_u_value"),
    )


def _parse_room(raw: Any, index: int, unit_scale_m: float) -> RoomSpec:
    if not isinstance(raw, dict):
        raise ValidationError(f"rooms[{index}] must be an object.")
    room_id = str(raw.get("id") or f"room_{index + 1}")
    name = str(raw.get("name") or room_id)

    raw_points = raw.get("points") or raw.get("polygon") or raw.get("vertices")
    if raw_points is not None:
        if not isinstance(raw_points, list) or len(raw_points) < 3:
            raise ValidationError(f"Room '{room_id}' polygon must have at least 3 points.")
        points = tuple(_parse_point(pt, f"rooms[{index}].points[{i}]") for i, pt in enumerate(raw_points))
    elif all(k in raw for k in ("x", "y", "width", "height")):
        x = _as_float(raw["x"], f"rooms[{index}].x")
        y = _as_float(raw["y"], f"rooms[{index}].y")
        w = _as_positive_float(raw["width"], f"rooms[{index}].width")
        h = _as_positive_float(raw["height"], f"rooms[{index}].height")
        points = (
            Point(x, y),
            Point(x + w, y),
            Point(x + w, y + h),
            Point(x, y + h),
        )
    else:
        raise ValidationError(
            f"Room '{room_id}' must define 'points' (or 'polygon') or rectangle fields 'x', 'y', 'width', 'height'."
        )

    if "ceiling_height_m" in raw:
        ceiling_height_m = _as_positive_float(raw["ceiling_height_m"], f"rooms[{index}].ceiling_height_m")
    elif "ceiling_height" in raw:
        ceiling_height_m = _as_positive_float(raw["ceiling_height"], f"rooms[{index}].ceiling_height") * unit_scale_m
    else:
        ceiling_height_m = 2.7

    occupancy_raw = raw.get("occupancy", 1)
    if isinstance(occupancy_raw, bool) or not isinstance(occupancy_raw, int) or occupancy_raw < 0:
        raise ValidationError(f"Room '{room_id}' occupancy must be a non-negative integer.")

    equipment_watts = _as_float(raw.get("equipment_watts", 50.0), f"rooms[{index}].equipment_watts")
    if equipment_watts < 0:
        raise ValidationError(f"Room '{room_id}' equipment_watts must be >= 0.")

    u_wall = _as_positive_float(raw["u_value_wall"], f"rooms[{index}].u_value_wall") if "u_value_wall" in raw else None
    u_win = _as_positive_float(raw["u_value_window"], f"rooms[{index}].u_value_window") if "u_value_window" in raw else None
    shgc = _as_float(raw["shgc"], f"rooms[{index}].shgc") if "shgc" in raw else None
    if shgc is not None and not (0.0 <= shgc <= 1.0):
        raise ValidationError(f"Room '{room_id}' shgc must be between 0 and 1.")
    min_wfr = _as_float(raw["min_wfr"], f"rooms[{index}].min_wfr") if "min_wfr" in raw else None
    if min_wfr is not None and min_wfr < 0:
        raise ValidationError(f"Room '{room_id}' min_wfr must be >= 0.")

    return RoomSpec(
        id=room_id,
        name=name,
        points=points,
        ceiling_height_m=ceiling_height_m,
        occupancy=occupancy_raw,
        equipment_watts=equipment_watts,
        u_value_wall=u_wall,
        u_value_window=u_win,
        shgc=shgc,
        min_wfr=min_wfr,
    )


def _parse_wall(raw: Any, index: int) -> WallSpec:
    if not isinstance(raw, dict):
        raise ValidationError(f"walls[{index}] must be an object.")
    wall_id = str(raw.get("id") or f"wall_{index + 1}")
    if "start" in raw and "end" in raw:
        start = _parse_point(raw["start"], f"walls[{index}].start")
        end = _parse_point(raw["end"], f"walls[{index}].end")
    elif all(k in raw for k in ("x1", "y1", "x2", "y2")):
        start = Point(_as_float(raw["x1"], f"walls[{index}].x1"), _as_float(raw["y1"], f"walls[{index}].y1"))
        end = Point(_as_float(raw["x2"], f"walls[{index}].x2"), _as_float(raw["y2"], f"walls[{index}].y2"))
    else:
        raise ValidationError(f"Wall '{wall_id}' must define 'start'/'end' or 'x1','y1','x2','y2'.")

    is_exterior = bool(raw.get("is_exterior", True))
    room_id = str(raw["room_id"]) if raw.get("room_id") is not None else None
    u_value = _as_positive_float(raw["u_value"], f"walls[{index}].u_value") if "u_value" in raw else None
    return WallSpec(
        id=wall_id,
        start=start,
        end=end,
        is_exterior=is_exterior,
        room_id=room_id,
        u_value=u_value,
    )


def _parse_window(raw: Any, index: int, unit_scale_m: float) -> WindowSpec:
    if not isinstance(raw, dict):
        raise ValidationError(f"windows[{index}] must be an object.")
    win_id = str(raw.get("id") or f"win_{index + 1}")
    if "x" not in raw or "y" not in raw or "width" not in raw:
        raise ValidationError(f"Window '{win_id}' must define 'x', 'y', and 'width'.")

    x = _as_float(raw["x"], f"windows[{index}].x")
    y = _as_float(raw["y"], f"windows[{index}].y")
    width = _as_positive_float(raw["width"], f"windows[{index}].width")

    if "height_m" in raw:
        height_m = _as_positive_float(raw["height_m"], f"windows[{index}].height_m")
    elif "height" in raw:
        height_m = _as_positive_float(raw["height"], f"windows[{index}].height") * unit_scale_m
    else:
        height_m = 1.2

    if "sill_height_m" in raw:
        sill_height_m = _as_float(raw["sill_height_m"], f"windows[{index}].sill_height_m")
    elif "sill_height" in raw:
        sill_height_m = _as_float(raw["sill_height"], f"windows[{index}].sill_height") * unit_scale_m
    else:
        sill_height_m = 0.9

    orientation = raw.get("orientation")
    if orientation is not None and not isinstance(orientation, (str, int, float)):
        raise ValidationError(f"Window '{win_id}' orientation must be a string or number.")
    if isinstance(orientation, bool):
        raise ValidationError(f"Window '{win_id}' orientation cannot be a boolean.")

    wall_id = str(raw["wall_id"]) if raw.get("wall_id") is not None else None
    room_id = str(raw["room_id"]) if raw.get("room_id") is not None else None
    shgc = _as_float(raw["shgc"], f"windows[{index}].shgc") if "shgc" in raw else None
    if shgc is not None and not (0.0 <= shgc <= 1.0):
        raise ValidationError(f"Window '{win_id}' shgc must be between 0 and 1.")
    u_value = _as_positive_float(raw["u_value"], f"windows[{index}].u_value") if "u_value" in raw else None

    return WindowSpec(
        id=win_id,
        x=x,
        y=y,
        width=width,
        height_m=height_m,
        sill_height_m=sill_height_m,
        orientation=orientation,
        wall_id=wall_id,
        room_id=room_id,
        shgc=shgc,
        u_value=u_value,
    )


def parse_floorplan(data: dict[str, Any]) -> FloorplanSpec:
    """Validate and convert a raw JSON dictionary into a FloorplanSpec."""
    if not isinstance(data, dict):
        raise ValidationError("Floorplan JSON root must be an object.")

    units = str(data.get("units", "m")).strip().lower()
    if units not in UNIT_TO_METERS:
        raise ValidationError(
            f"Unsupported units '{units}'. Supported units: {', '.join(sorted(UNIT_TO_METERS))}."
        )

    scale = _as_positive_float(data.get("scale", 1.0), "scale")
    north_angle = _as_float(data.get("north_angle", 0.0), "north_angle") % 360.0
    plan_name = str(data.get("name") or data.get("title") or "Untitled Floorplan")
    unit_scale_m = scale * UNIT_TO_METERS[units]

    raw_rooms = data.get("rooms")
    if not isinstance(raw_rooms, list) or len(raw_rooms) == 0:
        raise ValidationError("Field 'rooms' must be a non-empty list.")
    rooms = tuple(_parse_room(r, i, unit_scale_m) for i, r in enumerate(raw_rooms))

    seen_room_ids: set[str] = set()
    for r in rooms:
        if r.id in seen_room_ids:
            raise ValidationError(f"Duplicate room id '{r.id}'.")
        seen_room_ids.add(r.id)

    raw_walls = data.get("walls") or []
    if not isinstance(raw_walls, list):
        raise ValidationError("Field 'walls' must be a list.")
    walls = tuple(_parse_wall(w, i) for i, w in enumerate(raw_walls))

    wall_ids = {w.id for w in walls}
    for w in walls:
        if w.room_id is not None and w.room_id not in seen_room_ids:
            raise ValidationError(f"Wall '{w.id}' references unknown room_id '{w.room_id}'.")

    raw_windows = data.get("windows") or []
    if not isinstance(raw_windows, list):
        raise ValidationError("Field 'windows' must be a list.")
    windows = tuple(_parse_window(win, i, unit_scale_m) for i, win in enumerate(raw_windows))

    for win in windows:
        if win.room_id is not None and win.room_id not in seen_room_ids:
            raise ValidationError(f"Window '{win.id}' references unknown room_id '{win.room_id}'.")
        if win.wall_id is not None and wall_ids and win.wall_id not in wall_ids:
            raise ValidationError(f"Window '{win.id}' references unknown wall_id '{win.wall_id}'.")

    climate = _parse_climate(data.get("climate"))

    return FloorplanSpec(
        name=plan_name,
        units=units,
        scale=scale,
        north_angle=north_angle,
        rooms=rooms,
        walls=walls,
        windows=windows,
        climate=climate,
    )


def load_floorplan(path: str | Path) -> FloorplanSpec:
    """Read and parse a floorplan JSON file."""
    file_path = Path(path)
    if not file_path.exists():
        raise ParseError(f"Input file not found: {file_path}")
    try:
        raw_text = file_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ParseError(f"Unable to read '{file_path}': {exc}") from exc

    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ParseError(f"Invalid JSON in '{file_path}': {exc}") from exc

    return parse_floorplan(data)
