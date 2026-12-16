"""Unit-price catalog loader and Bill of Materials calculator."""

from __future__ import annotations

from collections import defaultdict
import json
import math
from pathlib import Path
from typing import Any, Optional

from .models import BOMLineItem, BOMReport, CatalogItem, PriceCatalog, TakeoffSummary


class CatalogError(ValueError):
    """Raised when a unit-price catalog JSON file is invalid."""


def _parse_price(value: Any, context: str) -> float:
    try:
        num = float(value)
    except (TypeError, ValueError) as exc:
        raise CatalogError(f"Invalid unit_price in {context}: {value!r}") from exc
    if math.isnan(num) or math.isinf(num) or num < 0:
        raise CatalogError(f"unit_price must be a finite non-negative number in {context}: {value!r}")
    return num


def parse_catalog_dict(data: dict[str, Any]) -> PriceCatalog:
    """Parse a unit-price catalog dictionary."""
    if not isinstance(data, dict):
        raise CatalogError("Catalog JSON root must be an object")

    currency = str(data.get("currency") or "USD")
    items: list[CatalogItem] = []

    if "items" in data:
        raw_items = data["items"]
        if not isinstance(raw_items, list):
            raise CatalogError("Catalog 'items' must be a list")
        for idx, entry in enumerate(raw_items):
            if not isinstance(entry, dict):
                raise CatalogError(f"Catalog items[{idx}] must be an object")
            category = str(entry.get("category") or "").strip().lower()
            if not category:
                raise CatalogError(f"Catalog items[{idx}] missing 'category'")
            sku = str(entry.get("sku") or entry.get("id") or f"{category.upper()}-{idx + 1}")
            material = str(
                entry.get("material") or entry.get("finish") or entry.get("type") or "default"
            ).strip().lower()
            description = str(entry.get("description") or entry.get("name") or f"{category} ({material})")
            unit = str(entry.get("unit") or ("ea" if category in {"door", "window", "fixture"} else "m2"))
            unit_price = _parse_price(entry.get("unit_price", 0.0), f"items[{idx}]")
            items.append(
                CatalogItem(
                    sku=sku,
                    category=category,
                    description=description,
                    unit=unit,
                    unit_price=unit_price,
                    material=material,
                )
            )
    else:
        # Support compact category-keyed dictionary format.
        for key, entry in data.items():
            if key == "currency":
                continue
            if not isinstance(entry, dict):
                raise CatalogError(f"Catalog entry for '{key}' must be an object")
            category = key.strip().lower()
            sku = str(entry.get("sku") or entry.get("id") or f"{category.upper()}-STD")
            material = str(entry.get("material") or "default").strip().lower()
            description = str(entry.get("description") or entry.get("name") or category.title())
            unit = str(entry.get("unit") or ("ea" if category in {"door", "window", "fixture"} else "m2"))
            unit_price = _parse_price(entry.get("unit_price", 0.0), key)
            items.append(
                CatalogItem(
                    sku=sku,
                    category=category,
                    description=description,
                    unit=unit,
                    unit_price=unit_price,
                    material=material,
                )
            )

    return PriceCatalog(currency=currency, items=items)


def load_catalog(path: str | Path) -> PriceCatalog:
    """Load and parse a JSON unit-price catalog from disk."""
    file_path = Path(path)
    try:
        raw_text = file_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise CatalogError(f"Cannot read catalog file {file_path}: {exc}") from exc

    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise CatalogError(f"Invalid JSON in catalog {file_path}: {exc}") from exc

    return parse_catalog_dict(data)


def _find_catalog_item(
    catalog: Optional[PriceCatalog],
    category: str,
    material: str,
    default_sku: str,
    default_desc: str,
    default_unit: str,
) -> CatalogItem:
    if catalog is not None:
        mat_key = material.strip().lower()
        for item in catalog.items:
            if item.category == category and item.material == mat_key:
                return item
        for item in catalog.items:
            if item.category == category and item.material == "default":
                return item
    return CatalogItem(
        sku=default_sku,
        category=category,
        description=default_desc,
        unit=default_unit,
        unit_price=0.0,
        material=material,
    )


def build_bom_report(
    takeoff: TakeoffSummary,
    catalog: Optional[PriceCatalog] = None,
) -> BOMReport:
    """Apply unit prices from catalog to takeoff quantities to build a BOMReport."""
    currency = catalog.currency if catalog is not None else "USD"
    line_items: list[BOMLineItem] = []

    def _add_line(
        category: str,
        material: str,
        quantity: float,
        default_sku: str,
        default_desc: str,
        default_unit: str,
    ) -> None:
        if quantity <= 0:
            return
        cat_item = _find_catalog_item(
            catalog, category, material, default_sku, default_desc, default_unit
        )
        qty_rounded = round(quantity, 4)
        line_total = round(qty_rounded * cat_item.unit_price, 2)
        line_items.append(
            BOMLineItem(
                sku=cat_item.sku,
                category=category,
                description=cat_item.description if cat_item.material == material.lower() or material == "default" else f"{cat_item.description} ({material})",
                quantity=qty_rounded,
                unit=cat_item.unit,
                unit_price=round(cat_item.unit_price, 2),
                line_total=line_total,
            )
        )

    # 1. Flooring grouped by material
    flooring_by_mat: dict[str, float] = defaultdict(float)
    for room in takeoff.rooms:
        flooring_by_mat[room.floor_material] += room.total_flooring_m2
    for mat, qty in flooring_by_mat.items():
        _add_line(
            "flooring",
            mat,
            qty,
            f"FLR-{mat.upper()}",
            f"Flooring ({mat})" if mat != "default" else "Flooring",
            "m2",
        )

    # 2. Wall paint
    _add_line(
        "paint",
        "default",
        takeoff.net_wall_paint_m2,
        "PNT-WALL",
        "Interior Wall Paint",
        "m2",
    )

    # 3. Baseboard
    _add_line(
        "baseboard",
        "default",
        takeoff.net_baseboard_m,
        "BSB-STD",
        "Baseboard Trim",
        "m",
    )

    # 4. Doors
    for mat, count in takeoff.door_breakdown.items():
        _add_line(
            "door",
            mat,
            float(count),
            f"DOR-{mat.upper()}",
            f"Door ({mat})" if mat != "default" else "Door",
            "ea",
        )

    # 5. Windows
    for mat, count in takeoff.window_breakdown.items():
        _add_line(
            "window",
            mat,
            float(count),
            f"WIN-{mat.upper()}",
            f"Window ({mat})" if mat != "default" else "Window",
            "ea",
        )

    # 6. Fixtures / furniture
    for name, count in takeoff.fixture_breakdown.items():
        _add_line(
            "fixture",
            name,
            float(count),
            f"FIX-{name.upper().replace(' ', '-')}",
            f"Fixture ({name})",
            "ea",
        )

    grand_total = round(sum(item.line_total for item in line_items), 2)
    return BOMReport(
        takeoff=takeoff,
        currency=currency,
        line_items=line_items,
        grand_total=grand_total,
    )
