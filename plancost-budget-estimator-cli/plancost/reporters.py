"""Output formatters (JSON, CSV, Markdown) for estimates and comparisons."""

from __future__ import annotations

import csv
import io
import json

from .models import ComparisonResult, EstimateResult


def _fmt_money(val: float, currency: str = "USD") -> str:
    prefix = "$" if currency == "USD" else f"{currency} "
    sign = "-" if val < 0 else ""
    return f"{sign}{prefix}{abs(val):,.2f}"


def _fmt_delta(val: float, currency: str = "USD") -> str:
    prefix = "$" if currency == "USD" else f"{currency} "
    if val > 0:
        return f"+{prefix}{val:,.2f}"
    if val < 0:
        return f"-{prefix}{abs(val):,.2f}"
    return f"{prefix}0.00"


def format_estimate_json(result: EstimateResult) -> str:
    return json.dumps(result.to_dict(), indent=2) + "\n"


def format_estimate_csv(result: EstimateResult, view: str = "all") -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")

    if view == "items":
        writer.writerow(
            [
                "room",
                "sku",
                "name",
                "unit",
                "quantity",
                "waste_factor",
                "effective_quantity",
                "material_unit_cost",
                "labor_unit_cost",
                "material_cost",
                "labor_cost",
                "subtotal",
                "taxable",
                "category",
            ]
        )
        for li in result.line_items:
            writer.writerow(
                [
                    li.room,
                    li.sku,
                    li.name,
                    li.unit,
                    li.quantity,
                    li.waste_factor,
                    li.effective_quantity,
                    li.material_unit_cost,
                    li.labor_unit_cost,
                    li.material_cost,
                    li.labor_cost,
                    li.subtotal,
                    li.taxable,
                    li.category,
                ]
            )
        return buf.getvalue()

    if view == "rooms":
        writer.writerow(
            [
                "room",
                "area",
                "area_unit",
                "item_count",
                "material_cost",
                "labor_cost",
                "subtotal",
                "cost_per_area",
            ]
        )
        for rm in result.rooms:
            writer.writerow(
                [
                    rm.room,
                    rm.area,
                    rm.area_unit,
                    rm.item_count,
                    rm.material_cost,
                    rm.labor_cost,
                    rm.subtotal,
                    "" if rm.cost_per_area is None else rm.cost_per_area,
                ]
            )
        return buf.getvalue()

    # Default "all": unified CSV with record_type
    writer.writerow(
        [
            "record_type",
            "room",
            "sku",
            "name",
            "unit",
            "quantity",
            "waste_factor",
            "effective_quantity",
            "material_cost",
            "labor_cost",
            "subtotal",
            "area",
            "cost_per_area",
        ]
    )
    for li in result.line_items:
        writer.writerow(
            [
                "item",
                li.room,
                li.sku,
                li.name,
                li.unit,
                li.quantity,
                li.waste_factor,
                li.effective_quantity,
                li.material_cost,
                li.labor_cost,
                li.subtotal,
                "",
                "",
            ]
        )
    for rm in result.rooms:
        writer.writerow(
            [
                "room",
                rm.room,
                "",
                "",
                rm.area_unit,
                rm.item_count,
                "",
                "",
                rm.material_cost,
                rm.labor_cost,
                rm.subtotal,
                rm.area,
                "" if rm.cost_per_area is None else rm.cost_per_area,
            ]
        )
    for missing in result.missing_skus:
        writer.writerow(
            [
                "missing_sku",
                missing.get("room", ""),
                missing.get("sku", ""),
                missing.get("name", ""),
                missing.get("unit", ""),
                missing.get("quantity", ""),
                "",
                "",
                "",
                "",
                "",
                "",
                "",
            ]
        )
    writer.writerow(
        [
            "summary",
            "TOTAL",
            "",
            f"tax={result.tax_amount};contingency={result.contingency_amount};grand_total={result.grand_total}",
            result.currency,
            len(result.line_items),
            "",
            "",
            result.material_total,
            result.labor_total,
            result.grand_total,
            "",
            "",
        ]
    )
    return buf.getvalue()


def format_estimate_markdown(result: EstimateResult) -> str:
    cur = result.currency
    lines: list[str] = ["# PlanCost Budget Estimate", ""]

    lines.append("## Cost Summary")
    lines.append("")
    lines.append("| Metric | Amount |")
    lines.append("| --- | ---: |")
    lines.append(f"| Material Total | {_fmt_money(result.material_total, cur)} |")
    lines.append(f"| Labor Total | {_fmt_money(result.labor_total, cur)} |")
    lines.append(f"| Subtotal | {_fmt_money(result.subtotal, cur)} |")
    lines.append(f"| Tax ({result.tax_rate * 100:.2f}%) | {_fmt_money(result.tax_amount, cur)} |")
    lines.append(
        f"| Contingency ({result.contingency_rate * 100:.2f}%) | {_fmt_money(result.contingency_amount, cur)} |"
    )
    lines.append(f"| **Grand Total** | **{_fmt_money(result.grand_total, cur)}** |")

    if result.budget is not None:
        status = "OVERRUN" if result.budget_overrun else "WITHIN BUDGET"
        variance = result.budget_variance if result.budget_variance is not None else 0.0
        lines.append(f"| Budget Limit | {_fmt_money(result.budget, cur)} |")
        lines.append(f"| Budget Variance ({status}) | {_fmt_delta(variance, cur)} |")
    lines.append("")

    if result.rooms:
        lines.append("## Per-Room Breakdown")
        lines.append("")
        lines.append("| Room | Area | Items | Material | Labor | Subtotal | Cost/Area |")
        lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")
        for rm in result.rooms:
            area_str = f"{rm.area:g} {rm.area_unit}" if rm.area > 0 else "-"
            cpa_str = _fmt_money(rm.cost_per_area, cur) if rm.cost_per_area is not None else "-"
            lines.append(
                f"| {rm.room} | {area_str} | {rm.item_count} | "
                f"{_fmt_money(rm.material_cost, cur)} | {_fmt_money(rm.labor_cost, cur)} | "
                f"{_fmt_money(rm.subtotal, cur)} | {cpa_str} |"
            )
        lines.append("")

    if result.line_items:
        lines.append("## Itemized Breakdown")
        lines.append("")
        lines.append(
            "| Room | SKU | Name | Qty | Waste | Eff. Qty | Material | Labor | Subtotal |"
        )
        lines.append("| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |")
        for li in result.line_items:
            lines.append(
                f"| {li.room} | {li.sku} | {li.name} | "
                f"{li.quantity:g} {li.unit} | {li.waste_factor * 100:.1f}% | "
                f"{li.effective_quantity:g} | {_fmt_money(li.material_cost, cur)} | "
                f"{_fmt_money(li.labor_cost, cur)} | {_fmt_money(li.subtotal, cur)} |"
            )
        lines.append("")

    if result.missing_skus:
        lines.append("## Missing Catalog SKUs")
        lines.append("")
        lines.append("| Room | SKU | Quantity | Unit | Name |")
        lines.append("| --- | --- | ---: | --- | --- |")
        for m in result.missing_skus:
            lines.append(
                f"| {m.get('room', '')} | {m.get('sku', '')} | "
                f"{m.get('quantity', 0)} | {m.get('unit', '')} | {m.get('name', '')} |"
            )
        lines.append("")

    return "\n".join(lines)


def format_estimate(result: EstimateResult, fmt: str, csv_view: str = "all") -> str:
    fmt_lower = fmt.lower()
    if fmt_lower == "json":
        return format_estimate_json(result)
    if fmt_lower == "csv":
        return format_estimate_csv(result, view=csv_view)
    if fmt_lower in ("md", "markdown"):
        return format_estimate_markdown(result)
    raise ValueError(f"Unsupported output format: {fmt!r}")


def format_comparison_json(comp: ComparisonResult) -> str:
    return json.dumps(comp.to_dict(), indent=2) + "\n"


def format_comparison_csv(comp: ComparisonResult) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(
        [
            "record_type",
            "room",
            "sku",
            "name",
            "quote_a",
            "quote_b",
            "delta",
            "pct_change",
        ]
    )
    for metric, vals in comp.summary_deltas.items():
        writer.writerow(
            [
                "summary",
                "",
                "",
                metric,
                vals["quote_a"],
                vals["quote_b"],
                vals["delta"],
                "" if vals["pct_change"] is None else vals["pct_change"],
            ]
        )
    for rd in comp.room_deltas:
        writer.writerow(
            [
                "room",
                rd["room"],
                "",
                rd["room"],
                rd["quote_a_subtotal"],
                rd["quote_b_subtotal"],
                rd["delta"],
                "" if rd["pct_change"] is None else rd["pct_change"],
            ]
        )
    for idelta in comp.item_deltas:
        writer.writerow(
            [
                "item",
                idelta["room"],
                idelta["sku"],
                idelta["name"],
                idelta["quote_a_subtotal"],
                idelta["quote_b_subtotal"],
                idelta["delta"],
                "" if idelta["pct_change"] is None else idelta["pct_change"],
            ]
        )
    return buf.getvalue()


def format_comparison_markdown(comp: ComparisonResult) -> str:
    cur = comp.currency
    lines: list[str] = [
        f"# PlanCost Quote Comparison ({comp.quote_a_label} vs {comp.quote_b_label})",
        "",
        "## Summary Deltas",
        "",
        f"| Metric | {comp.quote_a_label} | {comp.quote_b_label} | Delta | % Change |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for metric, vals in comp.summary_deltas.items():
        pct = f"{vals['pct_change']:+.2f}%" if vals["pct_change"] is not None else "-"
        lines.append(
            f"| {metric} | {_fmt_money(float(vals['quote_a'] or 0), cur)} | "
            f"{_fmt_money(float(vals['quote_b'] or 0), cur)} | "
            f"{_fmt_delta(float(vals['delta'] or 0), cur)} | {pct} |"
        )
    lines.append("")

    if comp.room_deltas:
        lines.append("## Per-Room Cost Deltas")
        lines.append("")
        lines.append(
            f"| Room | {comp.quote_a_label} | {comp.quote_b_label} | Delta | % Change |"
        )
        lines.append("| --- | ---: | ---: | ---: | ---: |")
        for rd in comp.room_deltas:
            pct = f"{rd['pct_change']:+.2f}%" if rd["pct_change"] is not None else "-"
            lines.append(
                f"| {rd['room']} | {_fmt_money(rd['quote_a_subtotal'], cur)} | "
                f"{_fmt_money(rd['quote_b_subtotal'], cur)} | "
                f"{_fmt_delta(rd['delta'], cur)} | {pct} |"
            )
        lines.append("")

    if comp.item_deltas:
        lines.append("## Itemized Cost Deltas")
        lines.append("")
        lines.append(
            f"| Room | SKU | Name | Qty Delta | {comp.quote_a_label} | {comp.quote_b_label} | Delta | % Change |"
        )
        lines.append("| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |")
        for it in comp.item_deltas:
            pct = f"{it['pct_change']:+.2f}%" if it["pct_change"] is not None else "-"
            qty_delta_str = f"{it['qty_delta']:+g}"
            lines.append(
                f"| {it['room']} | {it['sku']} | {it['name']} | {qty_delta_str} | "
                f"{_fmt_money(it['quote_a_subtotal'], cur)} | "
                f"{_fmt_money(it['quote_b_subtotal'], cur)} | "
                f"{_fmt_delta(it['delta'], cur)} | {pct} |"
            )
        lines.append("")

    return "\n".join(lines)


def format_comparison(comp: ComparisonResult, fmt: str) -> str:
    fmt_lower = fmt.lower()
    if fmt_lower == "json":
        return format_comparison_json(comp)
    if fmt_lower == "csv":
        return format_comparison_csv(comp)
    if fmt_lower in ("md", "markdown"):
        return format_comparison_markdown(comp)
    raise ValueError(f"Unsupported output format: {fmt!r}")
