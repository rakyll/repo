"""Geometry, daylight (WFR), solar orientation, and HVAC BTU/h load calculations."""

from __future__ import annotations

import math
from typing import Iterable

from planload.errors import ValidationError
from planload.models import (
    FloorplanSpec,
    PlanLoadReport,
    Point,
    RoomResult,
    RoomSpec,
    WallSpec,
    WindowMetrics,
    WindowSpec,
)
from planload.parser import UNIT_TO_METERS

WATTS_TO_BTUH = 3.412141633
SQM_TO_SQFT = 10.7639104167

CARDINAL_TO_AZIMUTH: dict[str, float] = {
    "N": 0.0,
    "NORTH": 0.0,
    "NE": 45.0,
    "NORTHEAST": 45.0,
    "E": 90.0,
    "EAST": 90.0,
    "SE": 135.0,
    "SOUTHEAST": 135.0,
    "S": 180.0,
    "SOUTH": 180.0,
    "SW": 225.0,
    "SOUTHWEST": 225.0,
    "W": 270.0,
    "WEST": 270.0,
    "NW": 315.0,
    "NORTHWEST": 315.0,
}


def polygon_area(points: tuple[Point, ...]) -> float:
    """Compute polygon area in plan units^2 using the Shoelace formula."""
    n = len(points)
    if n < 3:
        return 0.0
    total = 0.0
    for i in range(n):
        p1 = points[i]
        p2 = points[(i + 1) % n]
        total += p1.x * p2.y - p2.x * p1.y
    return abs(total) * 0.5


def polygon_perimeter(points: tuple[Point, ...]) -> float:
    """Compute polygon perimeter in plan units."""
    n = len(points)
    if n < 2:
        return 0.0
    total = 0.0
    for i in range(n):
        p1 = points[i]
        p2 = points[(i + 1) % n]
        total += math.hypot(p2.x - p1.x, p2.y - p1.y)
    return total


def polygon_centroid(points: tuple[Point, ...]) -> Point:
    """Compute polygon centroid (falls back to vertex mean for zero-area polygons)."""
    n = len(points)
    signed_area = 0.0
    cx = 0.0
    cy = 0.0
    for i in range(n):
        p1 = points[i]
        p2 = points[(i + 1) % n]
        cross = p1.x * p2.y - p2.x * p1.y
        signed_area += cross
        cx += (p1.x + p2.x) * cross
        cy += (p1.y + p2.y) * cross
    signed_area *= 0.5
    if abs(signed_area) < 1e-9:
        return Point(sum(p.x for p in points) / n, sum(p.y for p in points) / n)
    factor = 1.0 / (6.0 * signed_area)
    return Point(cx * factor, cy * factor)


def point_in_polygon(pt: Point, points: tuple[Point, ...]) -> bool:
    """Ray-casting point-in-polygon test."""
    inside = False
    n = len(points)
    j = n - 1
    for i in range(n):
        xi, yi = points[i].x, points[i].y
        xj, yj = points[j].x, points[j].y
        intersects = ((yi > pt.y) != (yj > pt.y)) and (
            pt.x < (xj - xi) * (pt.y - yi) / ((yj - yi) if (yj - yi) != 0 else 1e-12) + xi
        )
        if intersects:
            inside = not inside
        j = i
    return inside


def _point_to_segment_distance(pt: Point, a: Point, b: Point) -> float:
    dx = b.x - a.x
    dy = b.y - a.y
    len_sq = dx * dx + dy * dy
    if len_sq <= 1e-12:
        return math.hypot(pt.x - a.x, pt.y - a.y)
    t = max(0.0, min(1.0, ((pt.x - a.x) * dx + (pt.y - a.y) * dy) / len_sq))
    proj_x = a.x + t * dx
    proj_y = a.y + t * dy
    return math.hypot(pt.x - proj_x, pt.y - proj_y)


def _distance_to_polygon(pt: Point, points: tuple[Point, ...]) -> float:
    if point_in_polygon(pt, points):
        return 0.0
    n = len(points)
    return min(_point_to_segment_distance(pt, points[i], points[(i + 1) % n]) for i in range(n))


def azimuth_to_cardinal(azimuth_deg: float) -> str:
    az = azimuth_deg % 360.0
    if az >= 315.0 or az < 45.0:
        return "N"
    if az < 135.0:
        return "E"
    if az < 225.0:
        return "S"
    return "W"


def solar_orientation_factor(azimuth_deg: float) -> float:
    """Return directional solar irradiance multiplier (0..1) for compass azimuth."""
    az = azimuth_deg % 360.0
    if az < 90.0:
        return 0.25 + (0.70 - 0.25) * (az / 90.0)
    if az < 180.0:
        return 0.70 + (0.85 - 0.70) * ((az - 90.0) / 90.0)
    if az < 270.0:
        return 0.85 + (0.70 - 0.85) * ((az - 180.0) / 90.0)
    return 0.70 + (0.25 - 0.70) * ((az - 270.0) / 90.0)


def _resolve_window_room(
    win: WindowSpec,
    rooms: tuple[RoomSpec, ...],
    wall_map: dict[str, WallSpec],
) -> RoomSpec:
    room_map = {r.id: r for r in rooms}
    if win.room_id is not None and win.room_id in room_map:
        return room_map[win.room_id]
    if win.wall_id is not None and win.wall_id in wall_map:
        wall = wall_map[win.wall_id]
        if wall.room_id is not None and wall.room_id in room_map:
            return room_map[wall.room_id]
    pt = Point(win.x, win.y)
    return min(rooms, key=lambda r: _distance_to_polygon(pt, r.points))


def _resolve_window_azimuth(
    win: WindowSpec,
    room: RoomSpec,
    wall_map: dict[str, WallSpec],
    north_angle: float,
) -> float:
    if win.orientation is not None:
        if isinstance(win.orientation, (int, float)):
            return float(win.orientation) % 360.0
        key = str(win.orientation).strip().upper()
        if key in CARDINAL_TO_AZIMUTH:
            return CARDINAL_TO_AZIMUTH[key]
        try:
            return float(key) % 360.0
        except ValueError as exc:
            raise ValidationError(f"Window '{win.id}' has invalid orientation '{win.orientation}'.") from exc

    centroid = polygon_centroid(room.points)
    if win.wall_id is not None and win.wall_id in wall_map:
        wall = wall_map[win.wall_id]
        wx = wall.end.x - wall.start.x
        wy = wall.end.y - wall.start.y
        nx, ny = -wy, wx
        mid_x = (wall.start.x + wall.end.x) * 0.5
        mid_y = (wall.start.y + wall.end.y) * 0.5
        if nx * (mid_x - centroid.x) + ny * (mid_y - centroid.y) < 0:
            nx, ny = -nx, -ny
        if abs(nx) > 1e-9 or abs(ny) > 1e-9:
            plan_bearing = math.degrees(math.atan2(nx, -ny)) % 360.0
            return (plan_bearing - north_angle) % 360.0

    dx = win.x - centroid.x
    dy = win.y - centroid.y
    if abs(dx) < 1e-9 and abs(dy) < 1e-9:
        return (180.0 - north_angle) % 360.0
    plan_bearing = math.degrees(math.atan2(dx, -dy)) % 360.0
    return (plan_bearing - north_angle) % 360.0


def _room_exterior_wall_length_m(
    room: RoomSpec,
    perimeter_m: float,
    walls: Iterable[WallSpec],
    unit_scale_m: float,
    total_rooms: int,
) -> float:
    room_walls = [w for w in walls if w.room_id == room.id]
    if room_walls:
        ext_len = sum(
            math.hypot(w.end.x - w.start.x, w.end.y - w.start.y) * unit_scale_m
            for w in room_walls
            if w.is_exterior
        )
        return ext_len
    return perimeter_m if total_rooms == 1 else perimeter_m * 0.5


def analyze_floorplan(
    spec: FloorplanSpec,
    *,
    min_wfr: float = 0.10,
    north_angle_override: float | None = None,
) -> PlanLoadReport:
    """Compute room-by-room WFR, solar orientation gains, and HVAC heating/cooling loads."""
    if min_wfr < 0:
        raise ValidationError(f"min_wfr must be >= 0, got {min_wfr}.")

    north_angle = (spec.north_angle if north_angle_override is None else north_angle_override) % 360.0
    unit_scale_m = spec.scale * UNIT_TO_METERS[spec.units]
    area_scale_m2 = unit_scale_m * unit_scale_m
    wall_map = {w.id: w for w in spec.walls}
    climate = spec.climate

    windows_by_room: dict[str, list[WindowSpec]] = {r.id: [] for r in spec.rooms}
    for win in spec.windows:
        target_room = _resolve_window_room(win, spec.rooms, wall_map)
        windows_by_room[target_room.id].append(win)

    room_results: list[RoomResult] = []
    under_lit_ids: list[str] = []

    for room in spec.rooms:
        raw_area = polygon_area(room.points)
        floor_area_m2 = raw_area * area_scale_m2
        if floor_area_m2 <= 0:
            raise ValidationError(f"Room '{room.id}' has zero or degenerate floor area.")
        floor_area_sqft = floor_area_m2 * SQM_TO_SQFT
        perimeter_m = polygon_perimeter(room.points) * unit_scale_m
        volume_m3 = floor_area_m2 * room.ceiling_height_m
        ext_wall_len_m = _room_exterior_wall_length_m(
            room, perimeter_m, spec.walls, unit_scale_m, len(spec.rooms)
        )

        u_wall = room.u_value_wall if room.u_value_wall is not None else climate.wall_u_value
        u_win_default = room.u_value_window if room.u_value_window is not None else climate.window_u_value
        shgc_default = room.shgc if room.shgc is not None else climate.window_shgc

        solar_by_dir: dict[str, float] = {"N": 0.0, "E": 0.0, "S": 0.0, "W": 0.0}
        win_metrics_list: list[WindowMetrics] = []
        total_win_area_m2 = 0.0
        total_win_cond_w_per_k = 0.0
        total_solar_gain_w = 0.0

        for win in windows_by_room[room.id]:
            width_m = win.width * unit_scale_m
            win_area_m2 = width_m * win.height_m
            azimuth = _resolve_window_azimuth(win, room, wall_map, north_angle)
            cardinal = azimuth_to_cardinal(azimuth)
            shgc = win.shgc if win.shgc is not None else shgc_default
            u_win = win.u_value if win.u_value is not None else u_win_default
            factor = solar_orientation_factor(azimuth)

            solar_w = win_area_m2 * climate.solar_irradiance_w_m2 * shgc * factor
            solar_btuh = solar_w * WATTS_TO_BTUH

            total_win_area_m2 += win_area_m2
            total_win_cond_w_per_k += win_area_m2 * u_win
            total_solar_gain_w += solar_w
            solar_by_dir[cardinal] += solar_btuh

            win_metrics_list.append(
                WindowMetrics(
                    id=win.id,
                    room_id=room.id,
                    x=win.x,
                    y=win.y,
                    width_m=width_m,
                    height_m=win.height_m,
                    area_m2=win_area_m2,
                    azimuth_deg=azimuth,
                    cardinal_orientation=cardinal,
                    solar_gain_w=solar_w,
                    solar_gain_btuh=solar_btuh,
                )
            )

        gross_ext_wall_area_m2 = ext_wall_len_m * room.ceiling_height_m
        net_ext_wall_area_m2 = max(0.0, gross_ext_wall_area_m2 - total_win_area_m2)

        # Heating load (conduction + infiltration)
        envelope_ua_w_per_k = (
            net_ext_wall_area_m2 * u_wall
            + total_win_cond_w_per_k
            + floor_area_m2 * climate.roof_u_value
        )
        infiltration_w_per_k = 0.33 * climate.infiltration_ach * volume_m3
        heating_w = (envelope_ua_w_per_k + infiltration_w_per_k) * climate.heating_delta_t_c
        heating_btuh = heating_w * WATTS_TO_BTUH

        # Cooling load (conduction + infiltration + solar + internal gains)
        internal_w = room.occupancy * 100.0 + room.equipment_watts
        cooling_w = (
            (envelope_ua_w_per_k + infiltration_w_per_k) * climate.cooling_delta_t_c
            + total_solar_gain_w
            + internal_w
        )
        cooling_btuh = cooling_w * WATTS_TO_BTUH

        wfr = total_win_area_m2 / floor_area_m2
        threshold = room.min_wfr if room.min_wfr is not None else min_wfr
        is_under_lit = wfr < threshold
        if is_under_lit:
            under_lit_ids.append(room.id)

        room_results.append(
            RoomResult(
                room_id=room.id,
                name=room.name,
                floor_area_m2=floor_area_m2,
                floor_area_sqft=floor_area_sqft,
                perimeter_m=perimeter_m,
                volume_m3=volume_m3,
                exterior_wall_area_m2=net_ext_wall_area_m2,
                window_area_m2=total_win_area_m2,
                window_count=len(win_metrics_list),
                wfr=wfr,
                min_wfr_threshold=threshold,
                is_under_lit=is_under_lit,
                daylight_status="UNDER-LIT" if is_under_lit else "PASS",
                solar_exposure_btuh=solar_by_dir,
                solar_gain_btuh=total_solar_gain_w * WATTS_TO_BTUH,
                heating_load_btuh=heating_btuh,
                cooling_load_btuh=cooling_btuh,
                peak_load_btuh=max(heating_btuh, cooling_btuh),
                windows=tuple(win_metrics_list),
            )
        )

    total_floor = sum(r.floor_area_m2 for r in room_results)
    total_win = sum(r.window_area_m2 for r in room_results)
    overall_wfr = (total_win / total_floor) if total_floor > 0 else 0.0

    return PlanLoadReport(
        plan_name=spec.name,
        units=spec.units,
        scale=spec.scale,
        north_angle=north_angle,
        min_wfr=min_wfr,
        total_floor_area_m2=total_floor,
        total_window_area_m2=total_win,
        overall_wfr=overall_wfr,
        total_solar_gain_btuh=sum(r.solar_gain_btuh for r in room_results),
        total_heating_load_btuh=sum(r.heating_load_btuh for r in room_results),
        total_cooling_load_btuh=sum(r.cooling_load_btuh for r in room_results),
        under_lit_room_ids=tuple(under_lit_ids),
        rooms=tuple(room_results),
    )
