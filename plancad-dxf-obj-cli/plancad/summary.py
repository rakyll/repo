"""Geometry summary generator for PlanCAD."""

from __future__ import annotations

from typing import Any

from .models import Floorplan, Point2D


def _compute_bounding_box(floorplan: Floorplan, wall_height: float) -> dict[str, float]:
    xs: list[float] = []
    ys: list[float] = []
    zs: list[float] = [0.0]

    for room in floorplan.rooms:
        zs.append(room.floor_elevation)
        for pt in room.points:
            xs.append(pt.x)
            ys.append(pt.y)

    for wall in floorplan.walls:
        nx, ny = wall.normal
        half_t = wall.thickness * 0.5
        for base in (wall.start, wall.end):
            for sign in (-1.0, 1.0):
                p = Point2D(base.x + sign * nx * half_t, base.y + sign * ny * half_t)
                xs.append(p.x)
                ys.append(p.y)
        zs.append(wall.height if wall.height is not None else wall_height)

    if not xs or not ys:
        return {
            "min_x": 0.0,
            "min_y": 0.0,
            "min_z": 0.0,
            "max_x": 0.0,
            "max_y": 0.0,
            "max_z": 0.0,
            "width": 0.0,
            "depth": 0.0,
            "height": 0.0,
        }

    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    min_z, max_z = min(zs), max(zs)
    return {
        "min_x": round(min_x, 6),
        "min_y": round(min_y, 6),
        "min_z": round(min_z, 6),
        "max_x": round(max_x, 6),
        "max_y": round(max_y, 6),
        "max_z": round(max_z, 6),
        "width": round(max_x - min_x, 6),
        "depth": round(max_y - min_y, 6),
        "height": round(max_z - min_z, 6),
    }


def build_geometry_summary(
    floorplan: Floorplan,
    export_format: str,
    wall_height: float,
    export_stats: dict[str, int],
) -> dict[str, Any]:
    """Build a JSON-serializable geometry summary dictionary."""
    bbox = _compute_bounding_box(floorplan, wall_height)
    total_room_area = round(sum(r.area for r in floorplan.rooms), 6)
    total_wall_length = round(sum(w.length for w in floorplan.walls), 6)
    wall_thicknesses = [w.thickness for w in floorplan.walls]

    door_dims = [
        {
            "id": d.id,
            "wall_id": d.wall_id,
            "width": round(d.width, 6),
            "height": round(d.height, 6),
            "sill_height": round(d.sill_height, 6),
        }
        for d in floorplan.doors
    ]
    window_dims = [
        {
            "id": w.id,
            "wall_id": w.wall_id,
            "width": round(w.width, 6),
            "height": round(w.height, 6),
            "sill_height": round(w.sill_height, 6),
        }
        for w in floorplan.windows
    ]

    summary: dict[str, Any] = {
        "title": floorplan.title,
        "units": floorplan.units,
        "format": export_format,
        "wall_height": round(wall_height, 6),
        "counts": {
            "rooms": len(floorplan.rooms),
            "walls": len(floorplan.walls),
            "doors": len(floorplan.doors),
            "windows": len(floorplan.windows),
        },
        "bounding_box": bbox,
        "dimensions": {
            "total_room_area": total_room_area,
            "total_wall_length": total_wall_length,
            "wall_thickness_min": round(min(wall_thicknesses), 6) if wall_thicknesses else 0.0,
            "wall_thickness_max": round(max(wall_thicknesses), 6) if wall_thicknesses else 0.0,
            "total_opening_width": round(
                sum(d.width for d in floorplan.doors) + sum(w.width for w in floorplan.windows),
                6,
            ),
            "doors": door_dims,
            "windows": window_dims,
        },
    }

    if export_format == "dxf":
        summary["dxf_entities"] = dict(export_stats)
    elif export_format == "obj":
        summary["obj_mesh"] = dict(export_stats)

    return summary
