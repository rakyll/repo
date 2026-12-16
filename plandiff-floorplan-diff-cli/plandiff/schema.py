"""Strict schema parser, validator, and unit-aware geometry normalization."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SUPPORTED_UNITS: dict[str, float] = {
    "m": 1.0,
    "cm": 0.01,
    "mm": 0.001,
    "ft": 0.3048,
    "in": 0.0254,
}

ENTITY_CATEGORIES: tuple[str, ...] = (
    "rooms",
    "walls",
    "doors",
    "windows",
    "furniture",
)

GEOMETRY_KEYS: set[str] = {
    "x",
    "y",
    "width",
    "height",
    "length",
    "depth",
    "thickness",
    "x1",
    "y1",
    "x2",
    "y2",
    "start",
    "end",
    "points",
    "polygon",
}


class SchemaError(ValueError):
    """Raised when a floorplan JSON document fails schema validation."""


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _require_number(obj: dict[str, Any], key: str, path: str, *, positive: bool = False, non_negative: bool = False) -> float:
    if key not in obj:
        raise SchemaError(f"{path}: missing required numeric field '{key}'")
    val = obj[key]
    if not _is_number(val):
        raise SchemaError(f"{path}.{key}: expected finite number, got {type(val).__name__}")
    fval = float(val)
    if positive and fval <= 0:
        raise SchemaError(f"{path}.{key}: expected positive number, got {fval}")
    if non_negative and fval < 0:
        raise SchemaError(f"{path}.{key}: expected non-negative number, got {fval}")
    return fval


def _optional_number(obj: dict[str, Any], key: str, path: str, default: float, *, positive: bool = False, non_negative: bool = False) -> float:
    if key not in obj or obj[key] is None:
        return default
    return _require_number(obj, key, path, positive=positive, non_negative=non_negative)


def _parse_point(pt: Any, path: str) -> tuple[float, float]:
    if isinstance(pt, (list, tuple)) and len(pt) == 2:
        x, y = pt[0], pt[1]
    elif isinstance(pt, dict) and "x" in pt and "y" in pt:
        x, y = pt["x"], pt["y"]
    else:
        raise SchemaError(f"{path}: expected [x, y] or {{'x': ..., 'y': ...}}")
    if not _is_number(x) or not _is_number(y):
        raise SchemaError(f"{path}: point coordinates must be finite numbers")
    return (float(x), float(y))


def _polygon_area(points: list[tuple[float, float]]) -> float:
    n = len(points)
    total = 0.0
    for i in range(n):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % n]
        total += x1 * y2 - x2 * y1
    return abs(total) * 0.5


def _polygon_centroid(points: list[tuple[float, float]]) -> tuple[float, float]:
    # Fall back to vertex average if signed area is near zero
    n = len(points)
    signed_area2 = 0.0
    cx = 0.0
    cy = 0.0
    for i in range(n):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % n]
        cross = x1 * y2 - x2 * y1
        signed_area2 += cross
        cx += (x1 + x2) * cross
        cy += (y1 + y2) * cross
    if abs(signed_area2) < 1e-12:
        return (
            sum(p[0] for p in points) / n,
            sum(p[1] for p in points) / n,
        )
    factor = 1.0 / (3.0 * signed_area2)
    return (cx * factor, cy * factor)


@dataclass(frozen=True)
class NormalizedEntity:
    """Unit-normalized representation (in meters) of a floorplan entity."""

    id: str
    category: str
    shape: str  # "rect", "polygon", "line"
    x: float
    y: float
    width: float
    height: float
    length: float
    area: float
    cx: float
    cy: float
    thickness: float = 0.0
    x1: float | None = None
    y1: float | None = None
    x2: float | None = None
    y2: float | None = None
    points: tuple[tuple[float, float], ...] = ()
    properties: dict[str, Any] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def label(self) -> str:
        for key in ("name", "label", "type"):
            val = self.properties.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
        return self.id


@dataclass(frozen=True)
class FloorPlan:
    """Validated and unit-normalized 2D house layout."""

    title: str
    units: str
    unit_to_m: float
    scale: float
    width: float | None  # in meters
    height: float | None  # in meters
    rooms: dict[str, NormalizedEntity]
    walls: dict[str, NormalizedEntity]
    doors: dict[str, NormalizedEntity]
    windows: dict[str, NormalizedEntity]
    furniture: dict[str, NormalizedEntity]

    def by_category(self, category: str) -> dict[str, NormalizedEntity]:
        return getattr(self, category)


def _extract_properties(raw: dict[str, Any]) -> dict[str, Any]:
    return {
        k: v
        for k, v in raw.items()
        if k != "id" and k not in GEOMETRY_KEYS
    }


def _parse_room(raw: dict[str, Any], path: str, scale_m: float) -> NormalizedEntity:
    eid = raw["id"]
    props = _extract_properties(raw)
    pts_raw = raw.get("points") if "points" in raw else raw.get("polygon")
    if pts_raw is not None:
        if not isinstance(pts_raw, list) or len(pts_raw) < 3:
            raise SchemaError(f"{path}: polygon points must be a list of at least 3 points")
        pts = [
            (px * scale_m, py * scale_m)
            for px, py in (_parse_point(p, f"{path}.points[{i}]") for i, p in enumerate(pts_raw))
        ]
        area = _polygon_area(pts)
        if area <= 0:
            raise SchemaError(f"{path}: polygon room must have positive area")
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        cx, cy = _polygon_centroid(pts)
        w = max_x - min_x
        h = max_y - min_y
        return NormalizedEntity(
            id=eid,
            category="rooms",
            shape="polygon",
            x=min_x,
            y=min_y,
            width=w,
            height=h,
            length=0.0,
            area=area,
            cx=cx,
            cy=cy,
            points=tuple(pts),
            properties=props,
            raw=dict(raw),
        )

    x = _require_number(raw, "x", path) * scale_m
    y = _require_number(raw, "y", path) * scale_m
    w = _require_number(raw, "width", path, positive=True) * scale_m
    h = _require_number(raw, "height", path, positive=True) * scale_m
    return NormalizedEntity(
        id=eid,
        category="rooms",
        shape="rect",
        x=x,
        y=y,
        width=w,
        height=h,
        length=0.0,
        area=w * h,
        cx=x + w * 0.5,
        cy=y + h * 0.5,
        properties=props,
        raw=dict(raw),
    )


def _parse_wall(raw: dict[str, Any], path: str, scale_m: float) -> NormalizedEntity:
    eid = raw["id"]
    props = _extract_properties(raw)
    thickness = _optional_number(raw, "thickness", path, 0.0, non_negative=True) * scale_m

    if "x1" in raw or "y1" in raw or "x2" in raw or "y2" in raw:
        x1 = _require_number(raw, "x1", path) * scale_m
        y1 = _require_number(raw, "y1", path) * scale_m
        x2 = _require_number(raw, "x2", path) * scale_m
        y2 = _require_number(raw, "y2", path) * scale_m
    elif "start" in raw and "end" in raw:
        sx, sy = _parse_point(raw["start"], f"{path}.start")
        ex, ey = _parse_point(raw["end"], f"{path}.end")
        x1, y1, x2, y2 = sx * scale_m, sy * scale_m, ex * scale_m, ey * scale_m
    elif "x" in raw and "y" in raw and "width" in raw and "height" in raw:
        x = _require_number(raw, "x", path) * scale_m
        y = _require_number(raw, "y", path) * scale_m
        w = _require_number(raw, "width", path, non_negative=True) * scale_m
        h = _require_number(raw, "height", path, non_negative=True) * scale_m
        if w == 0 and h == 0:
            raise SchemaError(f"{path}: wall must have non-zero dimensions")
        length = max(w, h)
        area = w * h
        return NormalizedEntity(
            id=eid,
            category="walls",
            shape="rect",
            x=x,
            y=y,
            width=w,
            height=h,
            length=length,
            area=area,
            cx=x + w * 0.5,
            cy=y + h * 0.5,
            thickness=min(w, h) if thickness == 0 else thickness,
            properties=props,
            raw=dict(raw),
        )
    else:
        raise SchemaError(f"{path}: wall requires (x1, y1, x2, y2), (start, end), or (x, y, width, height)")

    length = math.hypot(x2 - x1, y2 - y1)
    if length <= 0:
        raise SchemaError(f"{path}: wall must have positive length")
    min_x, max_x = min(x1, x2), max(x1, x2)
    min_y, max_y = min(y1, y2), max(y1, y2)
    return NormalizedEntity(
        id=eid,
        category="walls",
        shape="line",
        x=min_x,
        y=min_y,
        width=max_x - min_x,
        height=max_y - min_y,
        length=length,
        area=length * thickness,
        cx=(x1 + x2) * 0.5,
        cy=(y1 + y2) * 0.5,
        thickness=thickness,
        x1=x1,
        y1=y1,
        x2=x2,
        y2=y2,
        properties=props,
        raw=dict(raw),
    )


def _parse_opening(raw: dict[str, Any], category: str, path: str, scale_m: float) -> NormalizedEntity:
    """Parse a door or window entity."""
    eid = raw["id"]
    props = _extract_properties(raw)

    if "x1" in raw and "y1" in raw and "x2" in raw and "y2" in raw:
        x1 = _require_number(raw, "x1", path) * scale_m
        y1 = _require_number(raw, "y1", path) * scale_m
        x2 = _require_number(raw, "x2", path) * scale_m
        y2 = _require_number(raw, "y2", path) * scale_m
        length = math.hypot(x2 - x1, y2 - y1)
        if length <= 0:
            raise SchemaError(f"{path}: {category} must have positive length")
        thickness = _optional_number(raw, "thickness", path, 0.0, non_negative=True) * scale_m
        return NormalizedEntity(
            id=eid,
            category=category,
            shape="line",
            x=min(x1, x2),
            y=min(y1, y2),
            width=length,
            height=thickness,
            length=length,
            area=length * thickness,
            cx=(x1 + x2) * 0.5,
            cy=(y1 + y2) * 0.5,
            thickness=thickness,
            x1=x1,
            y1=y1,
            x2=x2,
            y2=y2,
            properties=props,
            raw=dict(raw),
        )

    x = _require_number(raw, "x", path) * scale_m
    y = _require_number(raw, "y", path) * scale_m
    if "width" in raw:
        w = _require_number(raw, "width", path, positive=True) * scale_m
    elif "length" in raw:
        w = _require_number(raw, "length", path, positive=True) * scale_m
    else:
        raise SchemaError(f"{path}: {category} requires 'width' or 'length'")

    h = _optional_number(
        raw,
        "height",
        path,
        _optional_number(raw, "thickness", path, 0.0, non_negative=True),
        non_negative=True,
    ) * scale_m

    return NormalizedEntity(
        id=eid,
        category=category,
        shape="rect",
        x=x,
        y=y,
        width=w,
        height=h,
        length=w,
        area=w * h,
        cx=x + w * 0.5,
        cy=y + h * 0.5,
        thickness=h,
        properties=props,
        raw=dict(raw),
    )


def _parse_furniture(raw: dict[str, Any], path: str, scale_m: float) -> NormalizedEntity:
    eid = raw["id"]
    props = _extract_properties(raw)
    x = _require_number(raw, "x", path) * scale_m
    y = _require_number(raw, "y", path) * scale_m
    w = _require_number(raw, "width", path, positive=True) * scale_m
    if "height" in raw:
        h = _require_number(raw, "height", path, positive=True) * scale_m
    elif "depth" in raw:
        h = _require_number(raw, "depth", path, positive=True) * scale_m
    elif "length" in raw:
        h = _require_number(raw, "length", path, positive=True) * scale_m
    else:
        raise SchemaError(f"{path}: furniture requires 'height', 'depth', or 'length'")

    return NormalizedEntity(
        id=eid,
        category="furniture",
        shape="rect",
        x=x,
        y=y,
        width=w,
        height=h,
        length=0.0,
        area=w * h,
        cx=x + w * 0.5,
        cy=y + h * 0.5,
        properties=props,
        raw=dict(raw),
    )


def parse_floorplan(data: Any, *, source: str = "<input>") -> FloorPlan:
    """Validate and normalize a parsed JSON floorplan object."""
    if not isinstance(data, dict):
        raise SchemaError(f"{source}: top-level JSON value must be an object")

    title_raw = data.get("title", "")
    if not isinstance(title_raw, str):
        raise SchemaError(f"{source}.title: expected string")

    units_raw = data.get("units")
    if not isinstance(units_raw, str) or units_raw not in SUPPORTED_UNITS:
        allowed = ", ".join(SUPPORTED_UNITS.keys())
        raise SchemaError(f"{source}.units: must be one of [{allowed}], got {units_raw!r}")
    unit_to_m = SUPPORTED_UNITS[units_raw]

    scale = _optional_number(data, "scale", source, 1.0, positive=True)
    canvas_w = (
        _require_number(data, "width", source, positive=True) * unit_to_m
        if "width" in data and data["width"] is not None
        else None
    )
    canvas_h = (
        _require_number(data, "height", source, positive=True) * unit_to_m
        if "height" in data and data["height"] is not None
        else None
    )

    parsed_categories: dict[str, dict[str, NormalizedEntity]] = {}
    for category in ENTITY_CATEGORIES:
        items = data.get(category, [])
        if not isinstance(items, list):
            raise SchemaError(f"{source}.{category}: expected list")
        seen: dict[str, NormalizedEntity] = {}
        for idx, item in enumerate(items):
            path = f"{source}.{category}[{idx}]"
            if not isinstance(item, dict):
                raise SchemaError(f"{path}: expected object")
            eid = item.get("id")
            if not isinstance(eid, str) or not eid.strip():
                raise SchemaError(f"{path}.id: expected non-empty string")
            if eid in seen:
                raise SchemaError(f"{path}.id: duplicate id {eid!r} in {category}")

            if category == "rooms":
                ent = _parse_room(item, path, unit_to_m)
            elif category == "walls":
                ent = _parse_wall(item, path, unit_to_m)
            elif category in ("doors", "windows"):
                ent = _parse_opening(item, category, path, unit_to_m)
            else:
                ent = _parse_furniture(item, path, unit_to_m)
            seen[eid] = ent
        parsed_categories[category] = seen

    return FloorPlan(
        title=title_raw,
        units=units_raw,
        unit_to_m=unit_to_m,
        scale=scale,
        width=canvas_w,
        height=canvas_h,
        rooms=parsed_categories["rooms"],
        walls=parsed_categories["walls"],
        doors=parsed_categories["doors"],
        windows=parsed_categories["windows"],
        furniture=parsed_categories["furniture"],
    )


def load_floorplan(path: str | Path) -> FloorPlan:
    """Load and validate a floorplan JSON file."""
    p = Path(path)
    try:
        text = p.read_text(encoding="utf-8")
    except OSError as exc:
        raise SchemaError(f"Unable to read {p}: {exc}") from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise SchemaError(f"Invalid JSON in {p}: {exc}") from exc
    return parse_floorplan(data, source=str(p))
