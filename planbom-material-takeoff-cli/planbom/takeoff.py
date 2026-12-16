"""Material takeoff calculations for normalized 2D floorplans."""

from __future__ import annotations

from collections import defaultdict
from typing import Optional

from .models import Floorplan, RoomTakeoff, TakeoffSummary


def compute_takeoff(
    plan: Floorplan,
    *,
    ceiling_height_m: Optional[float] = None,
    door_height_m: Optional[float] = None,
    window_height_m: Optional[float] = None,
    waste_pct: Optional[float] = None,
    wall_sides: Optional[int] = None,
) -> TakeoffSummary:
    """Compute flooring, wall paint, baseboard, and fixture/opening takeoffs."""
    eff_ceiling_h = ceiling_height_m if ceiling_height_m is not None else plan.params.ceiling_height_m
    eff_door_h = door_height_m if door_height_m is not None else plan.params.door_height_m
    eff_window_h = window_height_m if window_height_m is not None else plan.params.window_height_m
    eff_wall_sides = wall_sides if wall_sides is not None else plan.params.wall_sides

    room_takeoffs: list[RoomTakeoff] = []
    total_net_flooring = 0.0
    total_waste_flooring = 0.0
    total_flooring = 0.0

    for room in plan.rooms:
        room_waste = (
            waste_pct
            if waste_pct is not None
            else (room.waste_pct if room.waste_pct is not None else plan.params.waste_pct)
        )
        waste_area = room.area_m2 * (room_waste / 100.0)
        room_total = room.area_m2 + waste_area

        room_takeoffs.append(
            RoomTakeoff(
                id=room.id,
                name=room.name,
                floor_material=room.floor_material,
                net_area_m2=round(room.area_m2, 4),
                waste_pct=round(room_waste, 4),
                waste_area_m2=round(waste_area, 4),
                total_flooring_m2=round(room_total, 4),
                perimeter_m=round(room.perimeter_m, 4),
            )
        )
        total_net_flooring += room.area_m2
        total_waste_flooring += waste_area
        total_flooring += room_total

    # Gross wall area: prefer explicit walls if present; otherwise derive from room perimeters.
    if plan.walls:
        gross_wall_area = sum(
            w.length_m
            * (w.height_m if w.height_m is not None else eff_ceiling_h)
            * (wall_sides if wall_sides is not None else w.sides)
            for w in plan.walls
        )
    else:
        gross_wall_area = sum(
            r.perimeter_m
            * (r.ceiling_height_m if r.ceiling_height_m is not None else eff_ceiling_h)
            * eff_wall_sides
            for r in plan.rooms
        )

    door_opening_area = sum(
        d.width_m * (d.height_m if d.height_m is not None else eff_door_h) * d.count
        for d in plan.doors
    )
    window_opening_area = sum(
        w.width_m * (w.height_m if w.height_m is not None else eff_window_h) * w.count
        for w in plan.windows
    )
    net_wall_paint = max(0.0, gross_wall_area - door_opening_area - window_opening_area)

    # Baseboard length: room perimeters when rooms exist, else wall lengths, minus door widths.
    if plan.rooms:
        gross_perimeter = sum(r.perimeter_m for r in plan.rooms)
    else:
        gross_perimeter = sum(w.length_m for w in plan.walls)

    door_width_deduction = sum(d.width_m * d.count for d in plan.doors)
    net_baseboard = max(0.0, gross_perimeter - door_width_deduction)

    door_breakdown: dict[str, int] = defaultdict(int)
    for d in plan.doors:
        door_breakdown[d.material] += d.count

    window_breakdown: dict[str, int] = defaultdict(int)
    for w in plan.windows:
        window_breakdown[w.material] += w.count

    fixture_breakdown: dict[str, int] = defaultdict(int)
    for f in plan.furniture:
        fixture_breakdown[f.name] += f.count

    return TakeoffSummary(
        title=plan.title,
        source_units=plan.source_units,
        rooms=room_takeoffs,
        total_net_flooring_m2=round(total_net_flooring, 4),
        total_waste_flooring_m2=round(total_waste_flooring, 4),
        total_flooring_m2=round(total_flooring, 4),
        gross_wall_area_m2=round(gross_wall_area, 4),
        door_opening_area_m2=round(door_opening_area, 4),
        window_opening_area_m2=round(window_opening_area, 4),
        net_wall_paint_m2=round(net_wall_paint, 4),
        gross_perimeter_m=round(gross_perimeter, 4),
        door_width_deduction_m=round(door_width_deduction, 4),
        net_baseboard_m=round(net_baseboard, 4),
        door_count=sum(door_breakdown.values()),
        window_count=sum(window_breakdown.values()),
        fixture_count=sum(fixture_breakdown.values()),
        door_breakdown=dict(door_breakdown),
        window_breakdown=dict(window_breakdown),
        fixture_breakdown=dict(fixture_breakdown),
    )
