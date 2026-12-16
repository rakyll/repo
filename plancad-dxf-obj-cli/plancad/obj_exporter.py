"""3D Wavefront OBJ exporter for PlanCAD with extruded walls and 3D openings."""

from __future__ import annotations

import re
from typing import Union

from .errors import ExportError
from .models import Door, Floorplan, Point2D, Wall, Window

_EPS = 1e-6


def _sanitize_name(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", name.strip())
    return cleaned or "unnamed"


def _fmt(val: float) -> str:
    return f"{val:.6f}"


class _ObjBuilder:
    def __init__(self, header_comment: str) -> None:
        self.lines: list[str] = [f"# {header_comment}"]
        self.vertex_count = 0
        self.face_count = 0
        self.object_count = 0

    def add_group(self, group_name: str) -> None:
        self.lines.append(f"g {_sanitize_name(group_name)}")

    def add_object(self, object_name: str) -> None:
        self.lines.append(f"o {_sanitize_name(object_name)}")
        self.object_count += 1

    def add_vertex(self, x: float, y: float, z: float) -> int:
        self.lines.append(f"v {_fmt(x)} {_fmt(y)} {_fmt(z)}")
        self.vertex_count += 1
        return self.vertex_count

    def add_face(self, indices: list[int]) -> None:
        idx_str = " ".join(str(i) for i in indices)
        self.lines.append(f"f {idx_str}")
        self.face_count += 1

    def add_box(
        self,
        wall: Wall,
        start_offset: float,
        end_offset: float,
        z_bottom: float,
        z_top: float,
    ) -> None:
        if end_offset - start_offset <= _EPS or z_top - z_bottom <= _EPS:
            return
        p_start = wall.point_at(start_offset)
        p_end = wall.point_at(end_offset)
        nx, ny = wall.normal
        half_t = wall.thickness * 0.5

        # 4 base corners in CCW order when viewed from +Z
        b0 = Point2D(p_start.x - nx * half_t, p_start.y - ny * half_t)
        b1 = Point2D(p_end.x - nx * half_t, p_end.y - ny * half_t)
        b2 = Point2D(p_end.x + nx * half_t, p_end.y + ny * half_t)
        b3 = Point2D(p_start.x + nx * half_t, p_start.y + ny * half_t)

        v0 = self.add_vertex(b0.x, b0.y, z_bottom)
        v1 = self.add_vertex(b1.x, b1.y, z_bottom)
        v2 = self.add_vertex(b2.x, b2.y, z_bottom)
        v3 = self.add_vertex(b3.x, b3.y, z_bottom)

        v4 = self.add_vertex(b0.x, b0.y, z_top)
        v5 = self.add_vertex(b1.x, b1.y, z_top)
        v6 = self.add_vertex(b2.x, b2.y, z_top)
        v7 = self.add_vertex(b3.x, b3.y, z_top)

        # Bottom (-Z), Top (+Z), and 4 side faces with outward CCW normals
        self.add_face([v0, v3, v2, v1])
        self.add_face([v4, v5, v6, v7])
        self.add_face([v0, v1, v5, v4])
        self.add_face([v1, v2, v6, v5])
        self.add_face([v2, v3, v7, v6])
        self.add_face([v3, v0, v4, v7])


def export_obj_with_stats(
    floorplan: Floorplan,
    wall_height: float = 2.8,
) -> tuple[str, dict[str, int]]:
    """Export a Floorplan to 3D Wavefront OBJ and return (obj_content, mesh_stats)."""
    if wall_height <= 0:
        raise ExportError(f"wall_height must be positive, got {wall_height}")

    builder = _ObjBuilder(f"PlanCAD 3D OBJ Export - {floorplan.title}")

    # Room floor polygons
    if floorplan.rooms:
        builder.add_group("rooms")
        for room in floorplan.rooms:
            builder.add_object(f"room_{room.id}")
            verts = [
                builder.add_vertex(pt.x, pt.y, room.floor_elevation)
                for pt in room.points
            ]
            builder.add_face(verts)

    # Group openings by host wall
    openings_by_wall: dict[str, list[Union[Door, Window]]] = {}
    for door in floorplan.doors:
        openings_by_wall.setdefault(door.wall_id, []).append(door)
    for window in floorplan.windows:
        openings_by_wall.setdefault(window.wall_id, []).append(window)

    # Extruded walls with 3D sill/lintel opening segmentation
    if floorplan.walls:
        builder.add_group("walls")
        for wall in floorplan.walls:
            builder.add_object(f"wall_{wall.id}")
            eff_height = wall.height if wall.height is not None else wall_height
            wall_ops = sorted(
                openings_by_wall.get(wall.id, []),
                key=lambda op: op.offset or 0.0,
            )

            cursor = 0.0
            for op in wall_ops:
                op_start = op.offset or 0.0
                op_end = op_start + op.width

                # Full-height solid wall segment before this opening
                if op_start - cursor > _EPS:
                    builder.add_box(wall, cursor, op_start, 0.0, eff_height)

                # Sill below opening
                sill_top = min(op.sill_height, eff_height)
                if sill_top > _EPS:
                    builder.add_box(wall, op_start, op_end, 0.0, sill_top)

                # Lintel above opening
                lintel_bottom = min(op.sill_height + op.height, eff_height)
                if eff_height - lintel_bottom > _EPS:
                    builder.add_box(wall, op_start, op_end, lintel_bottom, eff_height)

                cursor = max(cursor, op_end)

            # Remaining full-height solid wall segment after last opening
            if wall.length - cursor > _EPS:
                builder.add_box(wall, cursor, wall.length, 0.0, eff_height)

    stats = {
        "vertices": builder.vertex_count,
        "faces": builder.face_count,
        "objects": builder.object_count,
    }
    return "\n".join(builder.lines) + "\n", stats


def export_obj(floorplan: Floorplan, wall_height: float = 2.8) -> str:
    """Export a Floorplan to 3D Wavefront OBJ."""
    content, _ = export_obj_with_stats(floorplan, wall_height=wall_height)
    return content
