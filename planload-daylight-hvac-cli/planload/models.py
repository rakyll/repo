"""Data models for floorplan specifications and daylight/HVAC calculations."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Point:
    x: float
    y: float


@dataclass(frozen=True)
class ClimateConfig:
    heating_delta_t_c: float = 20.0
    cooling_delta_t_c: float = 10.0
    solar_irradiance_w_m2: float = 600.0
    infiltration_ach: float = 0.5
    wall_u_value: float = 0.45
    window_u_value: float = 2.8
    window_shgc: float = 0.60
    roof_u_value: float = 0.25


@dataclass(frozen=True)
class RoomSpec:
    id: str
    name: str
    points: tuple[Point, ...]
    ceiling_height_m: float = 2.7
    occupancy: int = 1
    equipment_watts: float = 50.0
    u_value_wall: float | None = None
    u_value_window: float | None = None
    shgc: float | None = None
    min_wfr: float | None = None


@dataclass(frozen=True)
class WallSpec:
    id: str
    start: Point
    end: Point
    is_exterior: bool = True
    room_id: str | None = None
    u_value: float | None = None


@dataclass(frozen=True)
class WindowSpec:
    id: str
    x: float
    y: float
    width: float
    height_m: float = 1.2
    sill_height_m: float = 0.9
    orientation: str | float | None = None
    wall_id: str | None = None
    room_id: str | None = None
    shgc: float | None = None
    u_value: float | None = None


@dataclass(frozen=True)
class FloorplanSpec:
    name: str
    units: str
    scale: float
    north_angle: float
    rooms: tuple[RoomSpec, ...]
    walls: tuple[WallSpec, ...] = ()
    windows: tuple[WindowSpec, ...] = ()
    climate: ClimateConfig = field(default_factory=ClimateConfig)


@dataclass(frozen=True)
class WindowMetrics:
    id: str
    room_id: str
    x: float
    y: float
    width_m: float
    height_m: float
    area_m2: float
    azimuth_deg: float
    cardinal_orientation: str
    solar_gain_w: float
    solar_gain_btuh: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "room_id": self.room_id,
            "area_m2": round(self.area_m2, 4),
            "azimuth_deg": round(self.azimuth_deg, 2),
            "cardinal_orientation": self.cardinal_orientation,
            "solar_gain_w": round(self.solar_gain_w, 2),
            "solar_gain_btuh": round(self.solar_gain_btuh, 2),
        }


@dataclass(frozen=True)
class RoomResult:
    room_id: str
    name: str
    floor_area_m2: float
    floor_area_sqft: float
    perimeter_m: float
    volume_m3: float
    exterior_wall_area_m2: float
    window_area_m2: float
    window_count: int
    wfr: float
    min_wfr_threshold: float
    is_under_lit: bool
    daylight_status: str
    solar_exposure_btuh: dict[str, float]
    solar_gain_btuh: float
    heating_load_btuh: float
    cooling_load_btuh: float
    peak_load_btuh: float
    windows: tuple[WindowMetrics, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "room_id": self.room_id,
            "name": self.name,
            "floor_area_m2": round(self.floor_area_m2, 4),
            "floor_area_sqft": round(self.floor_area_sqft, 2),
            "perimeter_m": round(self.perimeter_m, 4),
            "volume_m3": round(self.volume_m3, 4),
            "exterior_wall_area_m2": round(self.exterior_wall_area_m2, 4),
            "window_area_m2": round(self.window_area_m2, 4),
            "window_count": self.window_count,
            "wfr": round(self.wfr, 4),
            "min_wfr_threshold": round(self.min_wfr_threshold, 4),
            "is_under_lit": self.is_under_lit,
            "daylight_status": self.daylight_status,
            "solar_exposure_btuh": {k: round(v, 2) for k, v in self.solar_exposure_btuh.items()},
            "solar_gain_btuh": round(self.solar_gain_btuh, 2),
            "heating_load_btuh": round(self.heating_load_btuh, 2),
            "cooling_load_btuh": round(self.cooling_load_btuh, 2),
            "peak_load_btuh": round(self.peak_load_btuh, 2),
            "windows": [w.to_dict() for w in self.windows],
        }


@dataclass(frozen=True)
class PlanLoadReport:
    plan_name: str
    units: str
    scale: float
    north_angle: float
    min_wfr: float
    total_floor_area_m2: float
    total_window_area_m2: float
    overall_wfr: float
    total_solar_gain_btuh: float
    total_heating_load_btuh: float
    total_cooling_load_btuh: float
    under_lit_room_ids: tuple[str, ...]
    rooms: tuple[RoomResult, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "plan_name": self.plan_name,
            "units": self.units,
            "scale": self.scale,
            "north_angle": round(self.north_angle, 2),
            "min_wfr": round(self.min_wfr, 4),
            "summary": {
                "room_count": len(self.rooms),
                "under_lit_count": len(self.under_lit_room_ids),
                "under_lit_room_ids": list(self.under_lit_room_ids),
                "total_floor_area_m2": round(self.total_floor_area_m2, 4),
                "total_window_area_m2": round(self.total_window_area_m2, 4),
                "overall_wfr": round(self.overall_wfr, 4),
                "total_solar_gain_btuh": round(self.total_solar_gain_btuh, 2),
                "total_heating_load_btuh": round(self.total_heating_load_btuh, 2),
                "total_cooling_load_btuh": round(self.total_cooling_load_btuh, 2),
            },
            "rooms": [r.to_dict() for r in self.rooms],
        }
