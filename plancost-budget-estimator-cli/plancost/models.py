"""Data models for PlanCost budget estimation and quote comparison."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class TakeoffItem:
    sku: str
    quantity: float
    unit: str = ""
    room: str = "General"
    name: str = ""
    source: str = "takeoff"
    notes: str = ""


@dataclass
class RoomInfo:
    name: str
    area: float = 0.0
    unit: str = "sqft"
    room_id: str = ""
    sku: str = ""


@dataclass
class TakeoffDocument:
    items: list[TakeoffItem] = field(default_factory=list)
    rooms: dict[str, RoomInfo] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class CatalogEntry:
    sku: str
    name: str
    unit: str
    material_cost: float
    labor_cost: float = 0.0
    waste_factor: float | None = None
    taxable: bool = True
    category: str = ""


@dataclass
class CostCatalog:
    entries: dict[str, CatalogEntry] = field(default_factory=dict)
    currency: str = "USD"
    tax_rate: float = 0.0
    contingency_rate: float = 0.0
    default_waste_factor: float = 0.0
    default_room_sku: str = ""
    tax_materials_only: bool = False


@dataclass
class LineItemCost:
    sku: str
    name: str
    room: str
    unit: str
    quantity: float
    waste_factor: float
    effective_quantity: float
    material_unit_cost: float
    labor_unit_cost: float
    material_cost: float
    labor_cost: float
    subtotal: float
    taxable: bool = True
    category: str = ""
    source: str = "takeoff"


@dataclass
class RoomCostSummary:
    room: str
    area: float
    area_unit: str
    item_count: int
    material_cost: float
    labor_cost: float
    subtotal: float
    cost_per_area: float | None = None


@dataclass
class EstimateResult:
    currency: str
    line_items: list[LineItemCost]
    rooms: list[RoomCostSummary]
    missing_skus: list[dict[str, Any]]
    material_total: float
    labor_total: float
    subtotal: float
    tax_rate: float
    tax_amount: float
    contingency_rate: float
    contingency_amount: float
    grand_total: float
    budget: float | None = None
    budget_overrun: bool = False
    budget_variance: float | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "currency": self.currency,
            "summary": {
                "material_total": self.material_total,
                "labor_total": self.labor_total,
                "subtotal": self.subtotal,
                "tax_rate": self.tax_rate,
                "tax_amount": self.tax_amount,
                "contingency_rate": self.contingency_rate,
                "contingency_amount": self.contingency_amount,
                "grand_total": self.grand_total,
                "budget": self.budget,
                "budget_overrun": self.budget_overrun,
                "budget_variance": self.budget_variance,
                "missing_sku_count": len(self.missing_skus),
                "line_item_count": len(self.line_items),
                "room_count": len(self.rooms),
            },
            "line_items": [asdict(item) for item in self.line_items],
            "rooms": [asdict(room) for room in self.rooms],
            "missing_skus": list(self.missing_skus),
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EstimateResult:
        summary = data.get("summary", {})
        line_items = [
            LineItemCost(**item) for item in data.get("line_items", [])
        ]
        rooms = [
            RoomCostSummary(**room) for room in data.get("rooms", [])
        ]
        return cls(
            currency=str(data.get("currency", "USD")),
            line_items=line_items,
            rooms=rooms,
            missing_skus=list(data.get("missing_skus", [])),
            material_total=float(summary.get("material_total", 0.0)),
            labor_total=float(summary.get("labor_total", 0.0)),
            subtotal=float(summary.get("subtotal", 0.0)),
            tax_rate=float(summary.get("tax_rate", 0.0)),
            tax_amount=float(summary.get("tax_amount", 0.0)),
            contingency_rate=float(summary.get("contingency_rate", 0.0)),
            contingency_amount=float(summary.get("contingency_amount", 0.0)),
            grand_total=float(summary.get("grand_total", 0.0)),
            budget=summary.get("budget"),
            budget_overrun=bool(summary.get("budget_overrun", False)),
            budget_variance=summary.get("budget_variance"),
            metadata=dict(data.get("metadata", {})),
        )


@dataclass
class ComparisonResult:
    quote_a_label: str
    quote_b_label: str
    currency: str
    summary_deltas: dict[str, dict[str, float | None]]
    room_deltas: list[dict[str, Any]]
    item_deltas: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return {
            "quote_a": self.quote_a_label,
            "quote_b": self.quote_b_label,
            "currency": self.currency,
            "summary_deltas": self.summary_deltas,
            "room_deltas": self.room_deltas,
            "item_deltas": self.item_deltas,
        }
