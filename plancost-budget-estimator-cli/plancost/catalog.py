"""JSON unit-cost catalog loader."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .models import CatalogEntry, CostCatalog


class CatalogError(ValueError):
    """Raised when a unit-cost catalog file is invalid."""


def _to_float(val: Any, field_name: str, default: float = 0.0) -> float:
    if val is None:
        return default
    try:
        num = float(val)
    except (TypeError, ValueError) as exc:
        raise CatalogError(f"Catalog field '{field_name}' must be numeric, got {val!r}") from exc
    if num < 0:
        raise CatalogError(f"Catalog field '{field_name}' cannot be negative: {num}")
    return num


def _parse_entry(sku: str, raw: dict[str, Any]) -> CatalogEntry:
    if not isinstance(raw, dict):
        raise CatalogError(f"Catalog entry for '{sku}' must be an object")

    resolved_sku = str(raw.get("sku", sku)).strip()
    if not resolved_sku:
        raise CatalogError("Catalog entry missing 'sku'")

    name = str(raw.get("name", raw.get("description", resolved_sku))).strip()
    unit = str(raw.get("unit", raw.get("uom", "ea"))).strip() or "ea"

    material_cost = _to_float(
        raw.get("material_cost", raw.get("material_unit_cost", raw.get("material", 0.0))),
        f"{resolved_sku}.material_cost",
    )
    labor_cost = _to_float(
        raw.get("labor_cost", raw.get("labor_unit_cost", raw.get("labor", 0.0))),
        f"{resolved_sku}.labor_cost",
    )

    waste_raw = raw.get("waste_factor", raw.get("waste"))
    waste_factor = None if waste_raw is None else _to_float(waste_raw, f"{resolved_sku}.waste_factor")

    taxable = bool(raw.get("taxable", True))
    category = str(raw.get("category", "")).strip()

    return CatalogEntry(
        sku=resolved_sku,
        name=name,
        unit=unit,
        material_cost=material_cost,
        labor_cost=labor_cost,
        waste_factor=waste_factor,
        taxable=taxable,
        category=category,
    )


def parse_catalog_data(data: Any) -> CostCatalog:
    """Parse in-memory JSON data into a CostCatalog."""
    if not isinstance(data, dict):
        raise CatalogError(f"Catalog root must be a JSON object, got {type(data).__name__}")

    currency = str(data.get("currency", "USD")).strip() or "USD"
    tax_rate = _to_float(data.get("tax_rate", 0.0), "tax_rate")
    contingency_rate = _to_float(
        data.get("contingency_rate", data.get("contingency", 0.0)), "contingency_rate"
    )
    default_waste_factor = _to_float(
        data.get("default_waste_factor", data.get("waste_factor", 0.0)), "default_waste_factor"
    )
    default_room_sku = str(data.get("default_room_sku", "")).strip()
    tax_materials_only = bool(data.get("tax_materials_only", False))

    entries: dict[str, CatalogEntry] = {}
    raw_items = data.get("items", data.get("skus", data.get("catalog")))

    if isinstance(raw_items, dict):
        for sku_key, entry_obj in raw_items.items():
            entry = _parse_entry(str(sku_key), entry_obj)
            entries[entry.sku] = entry
    elif isinstance(raw_items, list):
        for entry_obj in raw_items:
            if not isinstance(entry_obj, dict):
                raise CatalogError("Catalog list items must be objects")
            sku_key = str(entry_obj.get("sku", "")).strip()
            if not sku_key:
                raise CatalogError(f"Catalog item missing 'sku': {entry_obj!r}")
            entry = _parse_entry(sku_key, entry_obj)
            entries[entry.sku] = entry
    elif raw_items is None:
        # Also allow flat dict of {SKU: {...}} if no wrapper key is used
        reserved = {
            "currency",
            "tax_rate",
            "contingency_rate",
            "contingency",
            "default_waste_factor",
            "waste_factor",
            "default_room_sku",
            "tax_materials_only",
            "version",
            "name",
        }
        for key, val in data.items():
            if key not in reserved and isinstance(val, dict):
                entry = _parse_entry(str(key), val)
                entries[entry.sku] = entry
    else:
        raise CatalogError(f"Catalog 'items' must be an object or list, got {type(raw_items).__name__}")

    return CostCatalog(
        entries=entries,
        currency=currency,
        tax_rate=tax_rate,
        contingency_rate=contingency_rate,
        default_waste_factor=default_waste_factor,
        default_room_sku=default_room_sku,
        tax_materials_only=tax_materials_only,
    )


def load_catalog(path: str | Path) -> CostCatalog:
    """Load a unit-cost catalog from a JSON file."""
    file_path = Path(path)
    if not file_path.exists():
        raise CatalogError(f"Catalog file not found: {file_path}")
    try:
        data = json.loads(file_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CatalogError(f"Failed to read catalog JSON from {file_path}: {exc}") from exc
    return parse_catalog_data(data)
