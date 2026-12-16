"""Annotated SVG renderer for 2D floorplans, door swings, furniture, and violations."""

from __future__ import annotations

from xml.sax.saxutils import escape

from .models import Layout, Opening, Violation

_ROOM_FILLS: dict[str, str] = {
    "living": "#f8f9fa",
    "bedroom": "#f1f5f9",
    "kitchen": "#fef9c3",
    "bathroom": "#e0f2fe",
    "dining": "#fce7f3",
    "hallway": "#f3f4f6",
    "office": "#ede9fe",
}


def _sx(x: float, ox: float, scale: float, pad: float) -> float:
    return pad + (x - ox) * scale


def _sy(y: float, oy: float, scale: float, pad: float) -> float:
    return pad + (y - oy) * scale


def _render_door_swing(opening: Opening, ox: float, oy: float, scale: float, pad: float) -> list[str]:
    lines: list[str] = []
    x1, y1, x2, y2 = opening.opening_line()
    px1, py1 = _sx(x1, ox, scale, pad), _sy(y1, oy, scale, pad)
    px2, py2 = _sx(x2, ox, scale, pad), _sy(y2, oy, scale, pad)

    if opening.kind.lower() != "door":
        # Window
        lines.append(
            f'<line x1="{px1:.1f}" y1="{py1:.1f}" x2="{px2:.1f}" y2="{py2:.1f}" '
            f'stroke="#0284c7" stroke-width="4" />'
        )
        return lines

    # Doorway gap line
    lines.append(
        f'<line x1="{px1:.1f}" y1="{py1:.1f}" x2="{px2:.1f}" y2="{py2:.1f}" '
        f'stroke="#ffffff" stroke-width="5" />'
    )

    swing = opening.swing_rect()
    if swing is None:
        lines.append(
            f'<line x1="{px1:.1f}" y1="{py1:.1f}" x2="{px2:.1f}" y2="{py2:.1f}" '
            f'stroke="#475569" stroke-width="2" stroke-dasharray="4,3" />'
        )
        return lines

    r = opening.width * scale
    s = opening.swing.lower()
    if opening.orientation == "horizontal":
        hx, hy = px1, py1
        if s in ("south", "down", "inward"):
            lx, ly = hx, hy + r
            ex, ey = px2, py2
            d = f"M {lx:.1f} {ly:.1f} A {r:.1f} {r:.1f} 0 0 0 {ex:.1f} {ey:.1f}"
        else:
            lx, ly = hx, hy - r
            ex, ey = px2, py2
            d = f"M {lx:.1f} {ly:.1f} A {r:.1f} {r:.1f} 0 0 1 {ex:.1f} {ey:.1f}"
    else:
        hx, hy = px1, py1
        if s in ("east", "right", "inward"):
            lx, ly = hx + r, hy
            ex, ey = px2, py2
            d = f"M {lx:.1f} {ly:.1f} A {r:.1f} {r:.1f} 0 0 1 {ex:.1f} {ey:.1f}"
        else:
            lx, ly = hx - r, hy
            ex, ey = px2, py2
            d = f"M {lx:.1f} {ly:.1f} A {r:.1f} {r:.1f} 0 0 0 {ex:.1f} {ey:.1f}"

    lines.append(
        f'<path d="M {hx:.1f} {hy:.1f} L {lx:.1f} {ly:.1f} '
        f'A {r:.1f} {r:.1f} 0 0 {"1" if "0 0 1" in d else "0"} {ex:.1f} {ey:.1f} Z" '
        f'fill="#94a3b8" fill-opacity="0.18" stroke="none" />'
    )
    lines.append(
        f'<line x1="{hx:.1f}" y1="{hy:.1f}" x2="{lx:.1f}" y2="{ly:.1f}" '
        f'stroke="#334155" stroke-width="2" />'
    )
    lines.append(
        f'<path d="{d}" fill="none" stroke="#64748b" stroke-width="1.5" stroke-dasharray="4,3" />'
    )
    return lines


def render_svg(
    layout: Layout,
    violations: list[Violation] | None = None,
    scale: float = 60.0,
    padding: float = 40.0,
) -> str:
    """Render the floorplan layout, furniture, door swings, and violation callouts as SVG."""
    violations = violations or []
    ox, oy = layout.bounds.x, layout.bounds.y
    plan_w = layout.bounds.width * scale
    plan_h = layout.bounds.height * scale
    footer_h = (28 + len(violations) * 18) if violations else 0
    svg_w = plan_w + 2 * padding
    svg_h = plan_h + 2 * padding + footer_h

    violating_ids = {vid for v in violations for vid in v.item_ids}

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{svg_w:.0f}" height="{svg_h:.0f}" '
        f'viewBox="0 0 {svg_w:.0f} {svg_h:.0f}" font-family="system-ui, -apple-system, sans-serif">',
        f'<rect x="0" y="0" width="{svg_w:.0f}" height="{svg_h:.0f}" fill="#ffffff" />',
        # Layout bounds
        f'<rect x="{padding:.1f}" y="{padding:.1f}" width="{plan_w:.1f}" height="{plan_h:.1f}" '
        f'fill="#ffffff" stroke="#0f172a" stroke-width="3" />',
    ]

    # Rooms
    for room in layout.rooms:
        rx = _sx(room.rect.x, ox, scale, padding)
        ry = _sy(room.rect.y, oy, scale, padding)
        rw = room.rect.width * scale
        rh = room.rect.height * scale
        fill = _ROOM_FILLS.get(room.room_type, "#f8fafc")
        parts.append(
            f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{rw:.1f}" height="{rh:.1f}" '
            f'fill="{fill}" stroke="#334155" stroke-width="2" />'
        )
        parts.append(
            f'<text x="{rx + 8:.1f}" y="{ry + 18:.1f}" font-size="12" font-weight="600" '
            f'fill="#334155">{escape(room.name)} ({escape(room.room_type)})</text>'
        )

    # Openings
    for opening in layout.openings:
        parts.extend(_render_door_swing(opening, ox, oy, scale, padding))

    # Furniture
    for item in layout.furniture:
        r = item.rect
        fx = _sx(r.x, ox, scale, padding)
        fy = _sy(r.y, oy, scale, padding)
        fw = r.width * scale
        fh = r.height * scale
        is_bad = item.id in violating_ids
        stroke = "#dc2626" if is_bad else "#1e293b"
        sw = "2.5" if is_bad else "1.5"
        parts.append(
            f'<rect x="{fx:.1f}" y="{fy:.1f}" width="{fw:.1f}" height="{fh:.1f}" rx="4" '
            f'fill="{escape(item.color)}" fill-opacity="0.85" stroke="{stroke}" stroke-width="{sw}" />'
        )
        parts.append(
            f'<text x="{fx + fw / 2:.1f}" y="{fy + fh / 2 + 4:.1f}" font-size="11" '
            f'text-anchor="middle" fill="#0f172a">{escape(item.name)}</text>'
        )

    # Violation callouts
    for idx, v in enumerate(violations, start=1):
        if v.rect is not None:
            vx = _sx(v.rect.x, ox, scale, padding)
            vy = _sy(v.rect.y, oy, scale, padding)
            vw = max(12.0, v.rect.width * scale)
            vh = max(12.0, v.rect.height * scale)
            parts.append(
                f'<rect x="{vx:.1f}" y="{vy:.1f}" width="{vw:.1f}" height="{vh:.1f}" '
                f'fill="#ef4444" fill-opacity="0.16" stroke="#dc2626" stroke-width="2" '
                f'stroke-dasharray="5,3" />'
            )
            parts.append(
                f'<circle cx="{vx + 10:.1f}" cy="{vy + 10:.1f}" r="9" fill="#dc2626" />'
            )
            parts.append(
                f'<text x="{vx + 10:.1f}" y="{vy + 14:.1f}" font-size="10" font-weight="700" '
                f'text-anchor="middle" fill="#ffffff">{idx}</text>'
            )

    if violations:
        ly = padding + plan_h + 24
        parts.append(
            f'<text x="{padding:.1f}" y="{ly:.1f}" font-size="13" font-weight="700" fill="#dc2626">'
            f'Clearance Violations ({len(violations)}):</text>'
        )
        for idx, v in enumerate(violations, start=1):
            parts.append(
                f'<text x="{padding:.1f}" y="{ly + idx * 18:.1f}" font-size="11" fill="#1e293b">'
                f'{idx}. [{escape(v.code)}] {escape(v.message)}</text>'
            )

    parts.append("</svg>")
    return "\n".join(parts) + "\n"
