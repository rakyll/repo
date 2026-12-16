"""Data models for parsed floorplans, takeoff results, catalogs, and BOM reports."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

Point2D = tuple[float, float]


@dataclass(frozen=True)
class Room:
    """Normalized room geometry in meters."""

    id: str
    name: str
    area_m2: float
    perimeter_m: float
    ceiling_height_m: Optional[float] = None
    waste_pct: Optional[float] = None
    floor_material: str = "default"
    wall_finish: str = "default"


@dataclass(frozen=True)
class Wall:
    """Normalized wall segment in meters."""

    id: str
    length_m: float
    height_m: Optional[float] = None
    sides: int = 1
    room_id: Optional[str] = None


@dataclass(frozen=True)
class Opening:
    """Normalized door or window opening in meters."""

    id: str
    kind: str  # "door" or "window"
    width_m: float
    height_m: Optional[float] = None
    count: int = 1
    material: str = "default"
    room_id: Optional[str] = None


@dataclass(frozen=True)
class Fixture:
    """Normalized furniture or fixture item."""

    id: str
    name: str
    category: str = "fixture"
    count: int = 1
    room_id: Optional[str] = None


@dataclass(frozen=True)
class TakeoffParams:
    """Default takeoff parameters in meters and percentages."""

    ceiling_height_m: float = 2.7
    door_height_m: float = 2.1
    window_height_m: float = 1.2
    waste_pct: float = 10.0
    wall_sides: int = 1


@dataclass
class Floorplan:
    """Normalized 2D floorplan in meters."""

    title: str
    source_units: str
    scale: float = 1.0
    rooms: list[Room] = field(default_factory=list)
    walls: list[Wall] = field(default_factory=list)
    doors: list[Opening] = field(default_factory=list)
    windows: list[Opening] = field(default_factory=list)
    furniture: list[Fixture] = field(default_factory=list)
    params: TakeoffParams = field(default_factory=TakeoffParams)


@dataclass(frozen=True)
class RoomTakeoff:
    """Per-room quantity takeoff in metric units."""

    id: str
    name: str
    floor_material: str
    net_area_m2: float
    waste_pct: float
    waste_area_m2: float
    total_flooring_m2: float
    perimeter_m: float


@dataclass
class TakeoffSummary:
    """Complete material takeoff summary for a floorplan."""

    title: str
    source_units: str
    rooms: list[RoomTakeoff]
    total_net_flooring_m2: float
    total_waste_flooring_m2: float
    total_flooring_m2: float
    gross_wall_area_m2: float
    door_opening_area_m2: float
    window_opening_area_m2: float
    net_wall_paint_m2: float
    gross_perimeter_m: float
    door_width_deduction_m: float
    net_baseboard_m: float
    door_count: int
    window_count: int
    fixture_count: int
    door_breakdown: dict[str, int] = field(default_factory=dict)
    window_breakdown: dict[str, int] = field(default_factory=dict)
    fixture_breakdown: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class CatalogItem:
    """Unit-price catalog entry."""

    sku: str
    category: str
    description: str
    unit: str
    unit_price: float
    material: str = "default"


@dataclass
class PriceCatalog:
    """Loaded unit-price catalog."""

    currency: str = "USD"
    items: list[CatalogItem] = field(default_factory=list)


@dataclass(frozen=True)
class BOMLineItem:
    """Single itemized Bill of Materials line."""

    sku: str
    category: str
    description: str
    quantity: float
    unit: str
    unit_price: float
    line_total: float


@dataclass
class BOMReport:
    """Complete BOM report combining takeoff and unit pricing."""

    takeoff: TakeoffSummary
    currency: str
    line_items: list[BOMLineItem]
    grand_total: float
