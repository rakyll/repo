"""BOM report formatters for JSON, CSV, and Markdown outputs."""

from __future__ import annotations

import csv
import io
import json
from typing import Any

from .models import BOMReport


def report_to_dict(report: BOMReport) -> dict[str, Any]:
    """Convert a BOMReport into a JSON-serializable dictionary."""
    t = report.takeoff
    return {
        "title": t.title,
        "source_units": t.source_units,
        "currency": report.currency,
        "summary": {
            "total_net_flooring_m2": t.total_net_flooring_m2,
            "total_waste_flooring_m2": t.total_waste_flooring_m2,
            "total_flooring_m2": t.total_flooring_m2,
            "gross_wall_area_m2": t.gross_wall_area_m2,
            "door_opening_area_m2": t.door_opening_area_m2,
            "window_opening_area_m2": t.window_opening_area_m2,
            "net_wall_paint_m2": t.net_wall_paint_m2,
            "gross_perimeter_m": t.gross_perimeter_m,
            "door_width_deduction_m": t.door_width_deduction_m,
            "net_baseboard_m": t.net_baseboard_m,
            "door_count": t.door_count,
            "window_count": t.window_count,
            "fixture_count": t.fixture_count,
        },
        "rooms": [
            {
                "id": r.id,
                "name": r.name,
                "floor_material": r.floor_material,
                "net_area_m2": r.net_area_m2,
                "waste_pct": r.waste_pct,
                "waste_area_m2": r.waste_area_m2,
                "total_flooring_m2": r.total_flooring_m2,
                "perimeter_m": r.perimeter_m,
            }
            for r in t.rooms
        ],
        "openings_and_fixtures": {
            "doors": t.door_breakdown,
            "windows": t.window_breakdown,
            "fixtures": t.fixture_breakdown,
        },
        "bom": [
            {
                "sku": item.sku,
                "category": item.category,
                "description": item.description,
                "quantity": item.quantity,
                "unit": item.unit,
                "unit_price": item.unit_price,
                "line_total": item.line_total,
            }
            for item in report.line_items
        ],
        "grand_total": report.grand_total,
    }


def format_json(report: BOMReport) -> str:
    """Render BOMReport as pretty-printed JSON."""
    return json.dumps(report_to_dict(report), indent=2) + "\n"


def format_csv(report: BOMReport) -> str:
    """Render BOMReport line items and grand total as CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(
        ["sku", "category", "description", "quantity", "unit", "unit_price", "line_total", "currency"]
    )
    for item in report.line_items:
        writer.writerow(
            [
                item.sku,
                item.category,
                item.description,
                f"{item.quantity:.4f}".rstrip("0").rstrip(".") if "." in f"{item.quantity:.4f}" else str(item.quantity),
                item.unit,
                f"{item.unit_price:.2f}",
                f"{item.line_total:.2f}",
                report.currency,
            ]
        )
    writer.writerow(["TOTAL", "", "Grand Total", "", "", "", f"{report.grand_total:.2f}", report.currency])
    return buf.getvalue()


def format_markdown(report: BOMReport) -> str:
    """Render BOMReport as a Markdown document."""
    t = report.takeoff
    lines: list[str] = [
        f"# Bill of Materials: {t.title}",
        "",
        f"- **Source Units:** `{t.source_units}` (normalized to metric `m` / `m2`)",
        f"- **Currency:** `{report.currency}`",
        f"- **Total Flooring (incl. waste):** {t.total_flooring_m2:.2f} m2 (net {t.total_net_flooring_m2:.2f} m2)",
        f"- **Net Wall Paint Area:** {t.net_wall_paint_m2:.2f} m2 (gross {t.gross_wall_area_m2:.2f} m2 - openings {t.door_opening_area_m2 + t.window_opening_area_m2:.2f} m2)",
        f"- **Net Baseboard Length:** {t.net_baseboard_m:.2f} m (perimeter {t.gross_perimeter_m:.2f} m - doors {t.door_width_deduction_m:.2f} m)",
        f"- **Openings & Fixtures:** {t.door_count} doors, {t.window_count} windows, {t.fixture_count} fixtures",
        "",
    ]

    if t.rooms:
        lines.extend(
            [
                "## Room Flooring Takeoff",
                "",
                "| Room | Material | Net Area (m2) | Waste % | Waste (m2) | Total Flooring (m2) | Perimeter (m) |",
                "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        for r in t.rooms:
            lines.append(
                f"| {r.name} | {r.floor_material} | {r.net_area_m2:.2f} | {r.waste_pct:.1f}% | "
                f"{r.waste_area_m2:.2f} | {r.total_flooring_m2:.2f} | {r.perimeter_m:.2f} |"
            )
        lines.append("")

    lines.extend(
        [
            "## Itemized Bill of Materials",
            "",
            f"| SKU | Category | Description | Quantity | Unit | Unit Price ({report.currency}) | Line Total ({report.currency}) |",
            "| --- | --- | --- | ---: | --- | ---: | ---: |",
        ]
    )
    for item in report.line_items:
        lines.append(
            f"| {item.sku} | {item.category} | {item.description} | {item.quantity:.2f} | "
            f"{item.unit} | {item.unit_price:.2f} | {item.line_total:.2f} |"
        )
    lines.extend(
        [
            f"| **TOTAL** | | **Grand Total** | | | | **{report.grand_total:.2f}** |",
            "",
        ]
    )
    return "\n".join(lines)


def render_report(report: BOMReport, fmt: str) -> str:
    """Render a BOMReport in the requested format ('json', 'csv', 'md', 'markdown')."""
    normalized = fmt.strip().lower()
    if normalized == "json":
        return format_json(report)
    if normalized == "csv":
        return format_csv(report)
    if normalized in {"md", "markdown"}:
        return format_markdown(report)
    raise ValueError(f"Unsupported output format {fmt!r}; expected json, csv, or md")
