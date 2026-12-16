"""Input parsers for planbom, floorplan, and direct takeoff JSON files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .models import RoomInfo, TakeoffDocument, TakeoffItem


class ParseError(ValueError):
    """Raised when an input file cannot be parsed into a TakeoffDocument."""


def _extract_float(obj: dict[str, Any], keys: tuple[str, ...], default: float | None = None) -> float | None:
    for key in keys:
        if key in obj and obj[key] is not None:
            try:
                return float(obj[key])
            except (TypeError, ValueError) as exc:
                raise ParseError(f"Field '{key}' must be numeric, got {obj[key]!r}") from exc
    return default


def _extract_str(obj: dict[str, Any], keys: tuple[str, ...], default: str = "") -> str:
    for key in keys:
        if key in obj and obj[key] is not None:
            return str(obj[key]).strip()
    return default


def _parse_item_dict(
    raw: dict[str, Any],
    default_room: str = "General",
    default_source: str = "takeoff",
) -> TakeoffItem:
    if not isinstance(raw, dict):
        raise ParseError(f"Expected item object, got {type(raw).__name__}")

    sku = _extract_str(raw, ("sku", "item_id", "code", "material_id"))
    if not sku:
        raise ParseError(f"Takeoff item missing 'sku': {raw!r}")

    quantity = _extract_float(raw, ("quantity", "qty", "amount", "count"))
    if quantity is None:
        raise ParseError(f"Takeoff item '{sku}' missing 'quantity'")
    if quantity < 0:
        raise ParseError(f"Takeoff item '{sku}' has negative quantity: {quantity}")

    unit = _extract_str(raw, ("unit", "uom"), default="")
    room = _extract_str(raw, ("room", "zone", "location", "area_name"), default=default_room) or default_room
    name = _extract_str(raw, ("name", "description", "label"), default="")
    notes = _extract_str(raw, ("notes", "note"), default="")
    source = _extract_str(raw, ("source",), default=default_source) or default_source

    return TakeoffItem(
        sku=sku,
        quantity=quantity,
        unit=unit,
        room=room,
        name=name,
        source=source,
        notes=notes,
    )


def _infer_room_area_and_unit(raw: dict[str, Any]) -> tuple[float, str]:
    for key, inferred_unit in (
        ("area_sqft", "sqft"),
        ("sqft", "sqft"),
        ("area_sqm", "sqm"),
        ("sqm", "sqm"),
    ):
        if key in raw and raw[key] is not None:
            val = _extract_float(raw, (key,), 0.0) or 0.0
            unit = _extract_str(raw, ("unit", "area_unit"), default=inferred_unit) or inferred_unit
            return val, unit

    area = _extract_float(raw, ("area",), 0.0) or 0.0
    unit = _extract_str(raw, ("unit", "area_unit"), default="sqft") or "sqft"
    return area, unit


def parse_takeoff_data(
    data: Any,
    default_room_sku: str = "",
    source_hint: str = "",
) -> TakeoffDocument:
    """Parse in-memory JSON data from planbom, floorplan, or direct takeoff format."""
    doc = TakeoffDocument()

    if isinstance(data, list):
        for entry in data:
            doc.items.append(_parse_item_dict(entry, default_source=source_hint or "takeoff"))
        return doc

    if not isinstance(data, dict):
        raise ParseError(f"Expected JSON object or list, got {type(data).__name__}")

    # Copy scalar metadata if present
    for meta_key in ("project", "title", "name", "version", "units", "total_area"):
        if meta_key in data and not isinstance(data[meta_key], (list, dict)):
            doc.metadata[meta_key] = data[meta_key]

    # 1. Parse rooms (floorplan-svg-area-cli style or nested rooms)
    raw_rooms = data.get("rooms")
    if isinstance(raw_rooms, dict):
        room_iterable = [{"name": k, **v} if isinstance(v, dict) else {"name": k, "area": v} for k, v in raw_rooms.items()]
    elif isinstance(raw_rooms, list):
        room_iterable = raw_rooms
    elif raw_rooms is None:
        room_iterable = []
    else:
        raise ParseError(f"'rooms' must be a list or object, got {type(raw_rooms).__name__}")

    for raw_room in room_iterable:
        if not isinstance(raw_room, dict):
            raise ParseError(f"Expected room object, got {type(raw_room).__name__}")
        room_name = _extract_str(raw_room, ("name", "label", "id", "room_id"))
        if not room_name:
            raise ParseError(f"Room entry missing 'name': {raw_room!r}")
        room_id = _extract_str(raw_room, ("id", "room_id"), default="")
        area, area_unit = _infer_room_area_and_unit(raw_room)
        if area < 0:
            raise ParseError(f"Room '{room_name}' has negative area: {area}")
        room_sku = _extract_str(raw_room, ("sku", "finish_sku", "flooring_sku"), default="")

        doc.rooms[room_name] = RoomInfo(
            name=room_name,
            area=area,
            unit=area_unit,
            room_id=room_id,
            sku=room_sku,
        )

        # Nested items inside a room object
        nested_items = raw_room.get("items")
        if isinstance(nested_items, list):
            for raw_item in nested_items:
                doc.items.append(
                    _parse_item_dict(raw_item, default_room=room_name, default_source=source_hint or "takeoff")
                )

        # If room has area and an explicit SKU (or fallback default_room_sku), generate an area takeoff item
        effective_sku = room_sku or default_room_sku
        if area > 0 and effective_sku:
            doc.items.append(
                TakeoffItem(
                    sku=effective_sku,
                    quantity=area,
                    unit=area_unit,
                    room=room_name,
                    name=f"{room_name} ({area:g} {area_unit})",
                    source=source_hint or "floorplan",
                )
            )

    # 2. Parse top-level items (planbom-material-takeoff-cli or direct takeoff)
    for key, detected_source in (
        ("bom", "planbom"),
        ("materials", "planbom"),
        ("takeoff", "takeoff"),
        ("items", "takeoff"),
    ):
        raw_items = data.get(key)
        if raw_items is not None:
            if not isinstance(raw_items, list):
                raise ParseError(f"'{key}' must be a list, got {type(raw_items).__name__}")
            src = source_hint or detected_source
            for raw_item in raw_items:
                doc.items.append(_parse_item_dict(raw_item, default_source=src))

    return doc


def load_takeoff_file(path: str | Path, default_room_sku: str = "") -> TakeoffDocument:
    """Load and parse a single takeoff/BOM/floorplan JSON file."""
    file_path = Path(path)
    if not file_path.exists():
        raise ParseError(f"Input file not found: {file_path}")
    try:
        raw_text = file_path.read_text(encoding="utf-8")
        data = json.loads(raw_text)
    except (OSError, json.JSONDecodeError) as exc:
        raise ParseError(f"Failed to read JSON from {file_path}: {exc}") from exc

    doc = parse_takeoff_data(data, default_room_sku=default_room_sku)
    doc.metadata.setdefault("sources", []).append(str(file_path))
    return doc


def load_takeoffs(paths: list[str | Path], default_room_sku: str = "") -> TakeoffDocument:
    """Load and merge multiple takeoff/BOM/floorplan JSON files."""
    if not paths:
        raise ParseError("At least one input file is required")

    merged = TakeoffDocument()
    sources: list[str] = []
    for path in paths:
        doc = load_takeoff_file(path, default_room_sku=default_room_sku)
        merged.items.extend(doc.items)
        for room_name, room_info in doc.rooms.items():
            if room_name in merged.rooms:
                existing = merged.rooms[room_name]
                if existing.area == 0 and room_info.area > 0:
                    existing.area = room_info.area
                    existing.unit = room_info.unit
                if not existing.sku and room_info.sku:
                    existing.sku = room_info.sku
            else:
                merged.rooms[room_name] = room_info
        for k, v in doc.metadata.items():
            if k == "sources":
                sources.extend(v)
            else:
                merged.metadata[k] = v
    merged.metadata["sources"] = sources
    return merged
