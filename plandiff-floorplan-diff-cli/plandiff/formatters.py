"""Deterministic JSON, Markdown, and color-coded SVG diff formatters."""

from __future__ import annotations

import json
from xml.sax.saxutils import escape

from .diff import DiffResult, EntityDiff
from .schema import ENTITY_CATEGORIES, NormalizedEntity

# Color palette for SVG diff overlay
STATUS_COLORS: dict[str, tuple[str, str]] = {
    "added": ("#16a34a", "#22c55e"),
    "removed": ("#dc2626", "#ef4444"),
    "moved": ("#d97706", "#f59e0b"),
    "resized": ("#2563eb", "#3b82f6"),
    "moved_and_resized": ("#2563eb", "#3b82f6"),
    "modified": ("#0d9488", "#14b8a6"),
    "unchanged": ("#94a3b8", "#cbd5e1"),
}


def format_json(result: DiffResult) -> str:
    """Return a deterministic JSON representation of the diff."""
    return json.dumps(result.to_dict(), indent=2, sort_keys=True) + "\n"


def _fmt_signed(val: float, unit: str) -> str:
    if abs(val) < 1e-6:
        return f"0.000 {unit}"
    sign = "+" if val > 0 else ""
    return f"{sign}{val:.3f} {unit}"


def format_markdown(result: DiffResult) -> str:
    """Return a human-readable Markdown summary report."""
    lines: list[str] = []
    title_a = result.plan_a.title or "Revision A"
    title_b = result.plan_b.title or "Revision B"
    lines.append(f"# PlanDiff Summary: {title_a} -> {title_b}")
    lines.append("")
    lines.append(
        f"- **Units**: `{result.plan_a.units}` -> `{result.plan_b.units}` (normalized to `m`)"
    )

    area = result.summary["room_area_m2"]
    wlen = result.summary["wall_length_m"]
    lines.append(
        f"- **Total Room Area**: {area['before']:.3f} m² -> {area['after']:.3f} m² ({_fmt_signed(area['delta'], 'm²')})"
    )
    lines.append(
        f"- **Total Wall Length**: {wlen['before']:.3f} m -> {wlen['after']:.3f} m ({_fmt_signed(wlen['delta'], 'm')})"
    )
    lines.append("")

    lines.append("## Summary by Category")
    lines.append("")
    lines.append("| Category | Before | After | Added | Removed | Moved | Resized | Moved+Resized | Modified | Unchanged |")
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for cat in ENTITY_CATEGORIES:
        c = result.summary["counts"][cat]
        lines.append(
            f"| {cat} | {c['total_before']} | {c['total_after']} | {c['added']} | {c['removed']} | "
            f"{c['moved']} | {c['resized']} | {c['moved_and_resized']} | {c['modified']} | {c['unchanged']} |"
        )
    lines.append("")

    changed_any = False
    for cat in ENTITY_CATEGORIES:
        changed = [ed for ed in result.categories[cat] if ed.status != "unchanged"]
        if not changed:
            continue
        changed_any = True
        lines.append(f"## {cat.capitalize()} Changes")
        lines.append("")
        lines.append("| ID | Label | Status | Move (dx, dy) | Size Delta (dW, dH / dL) | Area Delta |")
        lines.append("| --- | --- | --- | --- | --- | ---: |")
        for ed in changed:
            ent = ed.after or ed.before
            label = ent.label if ent else ed.id
            move_str = (
                f"({_fmt_signed(ed.dx, 'm')}, {_fmt_signed(ed.dy, 'm')})"
                if ed.moved
                else "-"
            )
            if cat == "walls":
                size_str = _fmt_signed(ed.d_length, "m") if abs(ed.d_length) > 1e-6 else "-"
            elif abs(ed.d_width) > 1e-6 or abs(ed.d_height) > 1e-6:
                size_str = f"({_fmt_signed(ed.d_width, 'm')}, {_fmt_signed(ed.d_height, 'm')})"
            else:
                size_str = "-"
            area_str = _fmt_signed(ed.d_area, "m²") if abs(ed.d_area) > 1e-6 else "-"
            lines.append(f"| `{ed.id}` | {label} | `{ed.status}` | {move_str} | {size_str} | {area_str} |")
        lines.append("")

    if not changed_any:
        lines.append("_No geometric or property changes detected._")
        lines.append("")

    if result.regressions:
        lines.append("## Regression Checks: FAILED")
        lines.append("")
        for reg in result.regressions:
            lines.append(f"- **{reg.rule}**: {reg.message}")
        lines.append("")
    else:
        lines.append("## Regression Checks: PASSED")
        lines.append("")

    return "\n".join(lines)


def _entity_bounds(ent: NormalizedEntity) -> tuple[float, float, float, float]:
    if ent.shape == "line" and ent.x1 is not None:
        xs = [ent.x1, ent.x2 or ent.x1]
        ys = [ent.y1 or 0.0, ent.y2 or 0.0]
        return min(xs), min(ys), max(xs), max(ys)
    if ent.shape == "polygon" and ent.points:
        xs = [p[0] for p in ent.points]
        ys = [p[1] for p in ent.points]
        return min(xs), min(ys), max(xs), max(ys)
    return ent.x, ent.y, ent.x + ent.width, ent.y + ent.height


def _compute_bounds(result: DiffResult) -> tuple[float, float, float, float]:
    min_x = float("inf")
    min_y = float("inf")
    max_x = float("-inf")
    max_y = float("-inf")

    for plan in (result.plan_a, result.plan_b):
        if plan.width is not None and plan.height is not None:
            min_x = min(min_x, 0.0)
            min_y = min(min_y, 0.0)
            max_x = max(max_x, plan.width)
            max_y = max(max_y, plan.height)

    for cat in ENTITY_CATEGORIES:
        for ed in result.categories[cat]:
            for ent in (ed.before, ed.after):
                if ent is not None:
                    x0, y0, x1, y1 = _entity_bounds(ent)
                    min_x = min(min_x, x0)
                    min_y = min(min_y, y0)
                    max_x = max(max_x, x1)
                    max_y = max(max_y, y1)

    if min_x == float("inf"):
        return 0.0, 0.0, 10.0, 10.0
    if max_x - min_x < 1e-3:
        max_x = min_x + 1.0
    if max_y - min_y < 1e-3:
        max_y = min_y + 1.0
    return min_x, min_y, max_x, max_y


def _render_entity_shape(
    ent: NormalizedEntity,
    *,
    stroke: str,
    fill: str,
    fill_opacity: float,
    stroke_width: float,
    dashed: bool = False,
    px_per_m: float,
) -> str:
    dash_attr = ' stroke-dasharray="6,4"' if dashed else ""
    if ent.shape == "line" and ent.x1 is not None:
        x1 = ent.x1 * px_per_m
        y1 = (ent.y1 or 0.0) * px_per_m
        x2 = (ent.x2 or 0.0) * px_per_m
        y2 = (ent.y2 or 0.0) * px_per_m
        sw = max(stroke_width, ent.thickness * px_per_m if ent.thickness > 0 else stroke_width * 1.5)
        return (
            f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" '
            f'stroke="{stroke}" stroke-width="{sw:.2f}" stroke-linecap="round"{dash_attr} />'
        )
    if ent.shape == "polygon" and ent.points:
        pts_str = " ".join(f"{px * px_per_m:.2f},{py * px_per_m:.2f}" for px, py in ent.points)
        return (
            f'<polygon points="{pts_str}" stroke="{stroke}" stroke-width="{stroke_width:.2f}" '
            f'fill="{fill}" fill-opacity="{fill_opacity:.2f}"{dash_attr} />'
        )
    x = ent.x * px_per_m
    y = ent.y * px_per_m
    w = max(ent.width * px_per_m, 2.0)
    h = max(ent.height * px_per_m, 2.0)
    return (
        f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" '
        f'stroke="{stroke}" stroke-width="{stroke_width:.2f}" '
        f'fill="{fill}" fill-opacity="{fill_opacity:.2f}"{dash_attr} />'
    )


def format_svg(result: DiffResult) -> str:
    """Return a deterministic color-coded SVG diff overlay with legend."""
    min_x, min_y, max_x, max_y = _compute_bounds(result)
    span = max(max_x - min_x, max_y - min_y)
    px_per_m = 600.0 / span  # normalize viewport to ~600px major axis

    pad = 40.0
    legend_h = 56.0
    vx = min_x * px_per_m - pad
    vy = min_y * px_per_m - pad
    vw = (max_x - min_x) * px_per_m + pad * 2
    vh = (max_y - min_y) * px_per_m + pad * 2 + legend_h

    title = escape(f"PlanDiff: {result.plan_a.title or 'Before'} -> {result.plan_b.title or 'After'}")

    out: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vx:.2f} {vy:.2f} {vw:.2f} {vh:.2f}" width="{vw:.0f}" height="{vh:.0f}">',
        f"  <title>{title}</title>",
        "  <defs>",
        '    <marker id="plandiff-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">',
        '      <path d="M 0 1 L 10 5 L 0 9 z" fill="#d97706" />',
        "    </marker>",
        "  </defs>",
        f'  <rect x="{vx:.2f}" y="{vy:.2f}" width="{vw:.2f}" height="{vh:.2f}" fill="#ffffff" />',
    ]

    for cat in ENTITY_CATEGORIES:
        out.append(f'  <g id="layer-{cat}">')
        for ed in result.categories[cat]:
            stroke, fill = STATUS_COLORS[ed.status]
            base_opacity = 0.16 if cat == "rooms" else (0.35 if ed.status != "unchanged" else 0.18)
            sw = 2.0 if ed.status != "unchanged" else 1.2

            if ed.status == "removed" and ed.before is not None:
                out.append(
                    "    "
                    + _render_entity_shape(
                        ed.before,
                        stroke=stroke,
                        fill=fill,
                        fill_opacity=base_opacity,
                        stroke_width=sw,
                        dashed=True,
                        px_per_m=px_per_m,
                    )
                )
            elif ed.status == "added" and ed.after is not None:
                out.append(
                    "    "
                    + _render_entity_shape(
                        ed.after,
                        stroke=stroke,
                        fill=fill,
                        fill_opacity=base_opacity,
                        stroke_width=sw,
                        dashed=False,
                        px_per_m=px_per_m,
                    )
                )
            else:
                if ed.before is not None and ed.status in ("moved", "resized", "moved_and_resized"):
                    out.append(
                        "    "
                        + _render_entity_shape(
                            ed.before,
                            stroke=stroke,
                            fill=fill,
                            fill_opacity=0.06,
                            stroke_width=1.2,
                            dashed=True,
                            px_per_m=px_per_m,
                        )
                    )
                if ed.after is not None:
                    out.append(
                        "    "
                        + _render_entity_shape(
                            ed.after,
                            stroke=stroke,
                            fill=fill,
                            fill_opacity=base_opacity,
                            stroke_width=sw,
                            dashed=False,
                            px_per_m=px_per_m,
                        )
                    )
                if ed.moved and ed.before is not None and ed.after is not None:
                    ax = ed.before.cx * px_per_m
                    ay = ed.before.cy * px_per_m
                    bx = ed.after.cx * px_per_m
                    by = ed.after.cy * px_per_m
                    out.append(
                        f'    <line x1="{ax:.2f}" y1="{ay:.2f}" x2="{bx:.2f}" y2="{by:.2f}" '
                        f'stroke="#d97706" stroke-width="1.5" marker-end="url(#plandiff-arrow)" />'
                    )

            target_ent = ed.after or ed.before
            if cat == "rooms" and target_ent is not None:
                lx = target_ent.cx * px_per_m
                ly = target_ent.cy * px_per_m
                label_txt = escape(f"{target_ent.label} ({ed.status})")
                out.append(
                    f'    <text x="{lx:.2f}" y="{ly:.2f}" font-family="sans-serif" font-size="11" '
                    f'text-anchor="middle" dominant-baseline="middle" fill="#1e293b">{label_txt}</text>'
                )
        out.append("  </g>")

    # Legend at bottom
    ly = vy + vh - legend_h + 10.0
    lx = vx + 16.0
    legend_items = [
        ("Added", STATUS_COLORS["added"][0]),
        ("Removed", STATUS_COLORS["removed"][0]),
        ("Moved", STATUS_COLORS["moved"][0]),
        ("Resized", STATUS_COLORS["resized"][0]),
        ("Modified", STATUS_COLORS["modified"][0]),
        ("Unchanged", STATUS_COLORS["unchanged"][0]),
    ]
    out.append('  <g id="legend" font-family="sans-serif" font-size="11" fill="#1e293b">')
    out.append(
        f'    <rect x="{vx + 8:.2f}" y="{ly - 4:.2f}" width="{vw - 16:.2f}" height="36" '
        f'rx="4" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1" />'
    )
    cursor_x = lx
    for name, color in legend_items:
        out.append(
            f'    <rect x="{cursor_x:.2f}" y="{ly + 6:.2f}" width="12" height="12" rx="2" fill="{color}" />'
        )
        out.append(
            f'    <text x="{cursor_x + 17:.2f}" y="{ly + 16:.2f}">{escape(name)}</text>'
        )
        cursor_x += 92.0
    out.append("  </g>")
    out.append("</svg>\n")
    return "\n".join(out)
