"""Cost estimation and quote comparison engine."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from .models import (
    ComparisonResult,
    CostCatalog,
    EstimateResult,
    LineItemCost,
    RoomCostSummary,
    TakeoffDocument,
)


def _money(value: float) -> float:
    return round(value + 1e-12, 2) if value >= 0 else round(value - 1e-12, 2)


def _qty(value: float) -> float:
    return round(value, 4)


def estimate_costs(
    doc: TakeoffDocument,
    catalog: CostCatalog,
    *,
    budget: float | None = None,
    tax_rate_override: float | None = None,
    contingency_override: float | None = None,
    waste_factor_override: float | None = None,
) -> EstimateResult:
    """Price a TakeoffDocument against a CostCatalog."""
    tax_rate = catalog.tax_rate if tax_rate_override is None else tax_rate_override
    contingency_rate = (
        catalog.contingency_rate if contingency_override is None else contingency_override
    )

    line_items: list[LineItemCost] = []
    missing_skus: list[dict[str, Any]] = []

    room_totals: dict[str, dict[str, float | int]] = defaultdict(
        lambda: {"item_count": 0, "material_cost": 0.0, "labor_cost": 0.0, "subtotal": 0.0}
    )

    taxable_base = 0.0

    for item in doc.items:
        entry = catalog.entries.get(item.sku)
        if entry is None:
            missing_skus.append(
                {
                    "sku": item.sku,
                    "room": item.room,
                    "quantity": item.quantity,
                    "unit": item.unit,
                    "name": item.name,
                }
            )
            continue

        if waste_factor_override is not None:
            waste_factor = waste_factor_override
        elif entry.waste_factor is not None:
            waste_factor = entry.waste_factor
        else:
            waste_factor = catalog.default_waste_factor

        effective_quantity = _qty(item.quantity * (1.0 + waste_factor))
        material_cost = _money(effective_quantity * entry.material_cost)
        labor_cost = _money(item.quantity * entry.labor_cost)
        subtotal = _money(material_cost + labor_cost)

        line_item = LineItemCost(
            sku=entry.sku,
            name=item.name or entry.name,
            room=item.room,
            unit=item.unit or entry.unit,
            quantity=_qty(item.quantity),
            waste_factor=round(waste_factor, 4),
            effective_quantity=effective_quantity,
            material_unit_cost=entry.material_cost,
            labor_unit_cost=entry.labor_cost,
            material_cost=material_cost,
            labor_cost=labor_cost,
            subtotal=subtotal,
            taxable=entry.taxable,
            category=entry.category,
            source=item.source,
        )
        line_items.append(line_item)

        if entry.taxable:
            taxable_base += material_cost if catalog.tax_materials_only else subtotal

        rt = room_totals[item.room]
        rt["item_count"] += 1
        rt["material_cost"] = _money(float(rt["material_cost"]) + material_cost)
        rt["labor_cost"] = _money(float(rt["labor_cost"]) + labor_cost)
        rt["subtotal"] = _money(float(rt["subtotal"]) + subtotal)

    # Ensure rooms present in doc.rooms appear even if they had 0 priced items
    all_room_names = list(dict.fromkeys([*doc.rooms.keys(), *room_totals.keys()]))
    rooms: list[RoomCostSummary] = []
    for room_name in all_room_names:
        rt = room_totals.get(
            room_name, {"item_count": 0, "material_cost": 0.0, "labor_cost": 0.0, "subtotal": 0.0}
        )
        room_info = doc.rooms.get(room_name)
        area = room_info.area if room_info else 0.0
        area_unit = room_info.unit if room_info else "sqft"
        subtotal_val = _money(float(rt["subtotal"]))
        cost_per_area = _money(subtotal_val / area) if area > 0 else None
        rooms.append(
            RoomCostSummary(
                room=room_name,
                area=area,
                area_unit=area_unit,
                item_count=int(rt["item_count"]),
                material_cost=_money(float(rt["material_cost"])),
                labor_cost=_money(float(rt["labor_cost"])),
                subtotal=subtotal_val,
                cost_per_area=cost_per_area,
            )
        )

    material_total = _money(sum(li.material_cost for li in line_items))
    labor_total = _money(sum(li.labor_cost for li in line_items))
    subtotal = _money(material_total + labor_total)
    tax_amount = _money(taxable_base * tax_rate)
    contingency_amount = _money(subtotal * contingency_rate)
    grand_total = _money(subtotal + tax_amount + contingency_amount)

    budget_overrun = False
    budget_variance: float | None = None
    if budget is not None:
        budget_variance = _money(grand_total - budget)
        budget_overrun = grand_total > budget

    return EstimateResult(
        currency=catalog.currency,
        line_items=line_items,
        rooms=rooms,
        missing_skus=missing_skus,
        material_total=material_total,
        labor_total=labor_total,
        subtotal=subtotal,
        tax_rate=tax_rate,
        tax_amount=tax_amount,
        contingency_rate=contingency_rate,
        contingency_amount=contingency_amount,
        grand_total=grand_total,
        budget=budget,
        budget_overrun=budget_overrun,
        budget_variance=budget_variance,
        metadata=dict(doc.metadata),
    )


def _delta_entry(a_val: float, b_val: float) -> dict[str, float | None]:
    delta = _money(b_val - a_val)
    pct = round((delta / a_val) * 100.0, 2) if a_val != 0 else None
    return {
        "quote_a": _money(a_val),
        "quote_b": _money(b_val),
        "delta": delta,
        "pct_change": pct,
    }


def compare_estimates(
    quote_a: EstimateResult,
    quote_b: EstimateResult,
    *,
    label_a: str = "Quote A",
    label_b: str = "Quote B",
) -> ComparisonResult:
    """Compute summary, per-room, and itemized cost deltas between two EstimateResults."""
    summary_deltas = {
        "material_total": _delta_entry(quote_a.material_total, quote_b.material_total),
        "labor_total": _delta_entry(quote_a.labor_total, quote_b.labor_total),
        "subtotal": _delta_entry(quote_a.subtotal, quote_b.subtotal),
        "tax_amount": _delta_entry(quote_a.tax_amount, quote_b.tax_amount),
        "contingency_amount": _delta_entry(quote_a.contingency_amount, quote_b.contingency_amount),
        "grand_total": _delta_entry(quote_a.grand_total, quote_b.grand_total),
    }

    rooms_a = {r.room: r for r in quote_a.rooms}
    rooms_b = {r.room: r for r in quote_b.rooms}
    all_rooms = list(dict.fromkeys([*rooms_a.keys(), *rooms_b.keys()]))

    room_deltas: list[dict[str, Any]] = []
    for room_name in all_rooms:
        ra = rooms_a.get(room_name)
        rb = rooms_b.get(room_name)
        sub_a = ra.subtotal if ra else 0.0
        sub_b = rb.subtotal if rb else 0.0
        delta = _money(sub_b - sub_a)
        pct = round((delta / sub_a) * 100.0, 2) if sub_a != 0 else None
        room_deltas.append(
            {
                "room": room_name,
                "quote_a_subtotal": _money(sub_a),
                "quote_b_subtotal": _money(sub_b),
                "delta": delta,
                "pct_change": pct,
                "quote_a_area": ra.area if ra else 0.0,
                "quote_b_area": rb.area if rb else 0.0,
            }
        )

    # Aggregate line items by (room, sku) so duplicate lines in the same room combine cleanly
    def _group_items(items: list[LineItemCost]) -> dict[tuple[str, str], dict[str, Any]]:
        grouped: dict[tuple[str, str], dict[str, Any]] = {}
        for li in items:
            key = (li.room, li.sku)
            if key not in grouped:
                grouped[key] = {
                    "room": li.room,
                    "sku": li.sku,
                    "name": li.name,
                    "unit": li.unit,
                    "quantity": 0.0,
                    "subtotal": 0.0,
                }
            grouped[key]["quantity"] = _qty(grouped[key]["quantity"] + li.quantity)
            grouped[key]["subtotal"] = _money(grouped[key]["subtotal"] + li.subtotal)
        return grouped

    items_a = _group_items(quote_a.line_items)
    items_b = _group_items(quote_b.line_items)
    all_keys = list(dict.fromkeys([*items_a.keys(), *items_b.keys()]))

    item_deltas: list[dict[str, Any]] = []
    for key in all_keys:
        ia = items_a.get(key)
        ib = items_b.get(key)
        qty_a = ia["quantity"] if ia else 0.0
        qty_b = ib["quantity"] if ib else 0.0
        sub_a = ia["subtotal"] if ia else 0.0
        sub_b = ib["subtotal"] if ib else 0.0
        delta = _money(sub_b - sub_a)
        pct = round((delta / sub_a) * 100.0, 2) if sub_a != 0 else None
        ref = ib or ia
        item_deltas.append(
            {
                "room": key[0],
                "sku": key[1],
                "name": ref["name"] if ref else key[1],
                "unit": ref["unit"] if ref else "",
                "quote_a_qty": qty_a,
                "quote_b_qty": qty_b,
                "qty_delta": _qty(qty_b - qty_a),
                "quote_a_subtotal": _money(sub_a),
                "quote_b_subtotal": _money(sub_b),
                "delta": delta,
                "pct_change": pct,
            }
        )

    return ComparisonResult(
        quote_a_label=label_a,
        quote_b_label=label_b,
        currency=quote_b.currency or quote_a.currency,
        summary_deltas=summary_deltas,
        room_deltas=room_deltas,
        item_deltas=item_deltas,
    )
