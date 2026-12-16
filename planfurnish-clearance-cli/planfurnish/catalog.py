"""JSON furniture catalog loader and room-type index."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from .models import CatalogItem


class Catalog:
    """Room-typed furniture/fixture catalog."""

    def __init__(self, items: list[CatalogItem]) -> None:
        self._items_by_id: dict[str, CatalogItem] = {}
        self._by_room_type: dict[str, list[CatalogItem]] = {}
        for item in items:
            if item.id in self._items_by_id:
                existing = self._items_by_id[item.id]
                merged_types = list(dict.fromkeys(existing.room_types + item.room_types))
                item = CatalogItem(
                    id=existing.id,
                    name=existing.name,
                    room_types=merged_types,
                    width=existing.width,
                    height=existing.height,
                    clearance=existing.clearance,
                    wall_preferred=existing.wall_preferred,
                    color=existing.color,
                )
            self._items_by_id[item.id] = item
        for item in self._items_by_id.values():
            for rt in item.room_types:
                key = rt.lower()
                self._by_room_type.setdefault(key, []).append(item)

    @classmethod
    def from_file(cls, path: str | Path) -> Catalog:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return cls.from_dict(data)

    @classmethod
    def from_dict(cls, data: Any) -> Catalog:
        items: list[CatalogItem] = []

        if isinstance(data, dict) and "items" in data and isinstance(data["items"], list):
            for entry in data["items"]:
                items.append(cls._parse_item(entry))
        elif isinstance(data, list):
            for entry in data:
                items.append(cls._parse_item(entry))
        elif isinstance(data, dict):
            for room_type, entries in data.items():
                if room_type.startswith("_") or not isinstance(entries, list):
                    continue
                for entry in entries:
                    items.append(cls._parse_item(entry, default_room_type=room_type))
        else:
            raise ValueError("Unsupported catalog JSON structure")

        return cls(items)

    @staticmethod
    def _parse_item(entry: dict[str, Any], default_room_type: Optional[str] = None) -> CatalogItem:
        raw_types = entry.get("room_types")
        if raw_types is None:
            rt = entry.get("room_type", default_room_type or "generic")
            room_types = [str(rt).lower()]
        elif isinstance(raw_types, list):
            room_types = [str(t).lower() for t in raw_types]
        else:
            room_types = [str(raw_types).lower()]

        return CatalogItem(
            id=str(entry["id"]),
            name=str(entry.get("name", entry["id"])),
            room_types=room_types,
            width=float(entry["width"]),
            height=float(entry["height"]),
            clearance=float(entry.get("clearance", 0.0)),
            wall_preferred=bool(entry.get("wall_preferred", True)),
            color=str(entry.get("color", "#8ecae6")),
        )

    def get(self, item_id: str) -> Optional[CatalogItem]:
        return self._items_by_id.get(item_id)

    def for_room_type(self, room_type: str) -> list[CatalogItem]:
        return list(self._by_room_type.get(room_type.lower(), []))

    def all_items(self) -> list[CatalogItem]:
        return list(self._items_by_id.values())
