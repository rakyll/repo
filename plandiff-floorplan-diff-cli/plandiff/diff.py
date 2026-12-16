"""Unit-aware diff engine and regression checks for 2D house layouts."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from .schema import ENTITY_CATEGORIES, FloorPlan, NormalizedEntity

EPS = 1e-6


def _r(value: float) -> float:
    """Round float to 6 decimal places to eliminate unit-conversion noise."""
    rounded = round(value, 6)
    return 0.0 if rounded == 0.0 else rounded


def _rect_gap(a: NormalizedEntity, b: NormalizedEntity) -> float:
    """Minimum Euclidean distance between two axis-aligned bounding boxes."""
    dx = max(0.0, a.x - (b.x + b.width), b.x - (a.x + a.width))
    dy = max(0.0, a.y - (b.y + b.height), b.y - (a.y + a.height))
    return math.hypot(dx, dy)


def _entity_snapshot(ent: NormalizedEntity) -> dict[str, Any]:
    snap: dict[str, Any] = {
        "id": ent.id,
        "label": ent.label,
        "shape": ent.shape,
        "x": _r(ent.x),
        "y": _r(ent.y),
        "width": _r(ent.width),
        "height": _r(ent.height),
        "length": _r(ent.length),
        "area": _r(ent.area),
        "cx": _r(ent.cx),
        "cy": _r(ent.cy),
    }
    if ent.thickness > 0:
        snap["thickness"] = _r(ent.thickness)
    if ent.shape == "line" and ent.x1 is not None:
        snap["x1"] = _r(ent.x1)
        snap["y1"] = _r(ent.y1 or 0.0)
        snap["x2"] = _r(ent.x2 or 0.0)
        snap["y2"] = _r(ent.y2 or 0.0)
    if ent.shape == "polygon" and ent.points:
        snap["points"] = [[_r(px), _r(py)] for px, py in ent.points]
    if ent.properties:
        snap["properties"] = ent.properties
    return snap


def _compare_properties(a: dict[str, Any], b: dict[str, Any]) -> dict[str, dict[str, Any]]:
    changes: dict[str, dict[str, Any]] = {}
    all_keys = sorted(set(a.keys()) | set(b.keys()))
    for key in all_keys:
        va = a.get(key)
        vb = b.get(key)
        if va != vb:
            changes[key] = {"before": va, "after": vb}
    return changes


def _detect_motion_and_resize(a: NormalizedEntity, b: NormalizedEntity) -> tuple[bool, bool]:
    """Determine whether an entity moved and/or resized."""
    if a.shape == "line" and b.shape == "line":
        resized = (
            abs(b.length - a.length) > EPS
            or abs(b.thickness - a.thickness) > EPS
        )
        p1_same = abs((b.x1 or 0.0) - (a.x1 or 0.0)) <= EPS and abs((b.y1 or 0.0) - (a.y1 or 0.0)) <= EPS
        p2_same = abs((b.x2 or 0.0) - (a.x2 or 0.0)) <= EPS and abs((b.y2 or 0.0) - (a.y2 or 0.0)) <= EPS
        center_same = abs(b.cx - a.cx) <= EPS and abs(b.cy - a.cy) <= EPS
        if resized:
            # Anchored resize if one endpoint or center stayed fixed
            moved = not (p1_same or p2_same or center_same)
        else:
            moved = not (p1_same and p2_same)
        return moved, resized

    if a.shape == "polygon" and b.shape == "polygon":
        dx = b.cx - a.cx
        dy = b.cy - a.cy
        moved = math.hypot(dx, dy) > EPS
        if len(a.points) != len(b.points):
            resized = True
        else:
            # Check if b's points equal a's points translated by (dx, dy)
            resized = any(
                abs((bp[0] - dx) - ap[0]) > EPS or abs((bp[1] - dy) - ap[1]) > EPS
                for ap, bp in zip(a.points, b.points)
            )
            if not resized:
                resized = abs(b.area - a.area) > EPS
        return moved, resized

    # Rect or mixed shape
    resized = (
        a.shape != b.shape
        or abs(b.width - a.width) > EPS
        or abs(b.height - a.height) > EPS
        or abs(b.area - a.area) > EPS
        or abs(b.thickness - a.thickness) > EPS
    )
    anchor_same = abs(b.x - a.x) <= EPS and abs(b.y - a.y) <= EPS
    center_same = abs(b.cx - a.cx) <= EPS and abs(b.cy - a.cy) <= EPS
    if resized:
        moved = not (anchor_same or center_same)
    else:
        moved = not (anchor_same and center_same)
    return moved, resized


@dataclass(frozen=True)
class EntityDiff:
    """Diff record for a single entity matched by id."""

    id: str
    category: str
    status: str  # added, removed, moved, resized, moved_and_resized, modified, unchanged
    moved: bool
    resized: bool
    properties_changed: bool
    dx: float
    dy: float
    distance: float
    d_width: float
    d_height: float
    d_length: float
    d_area: float
    before: NormalizedEntity | None
    after: NormalizedEntity | None
    property_changes: dict[str, dict[str, Any]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "category": self.category,
            "status": self.status,
            "moved": self.moved,
            "resized": self.resized,
            "properties_changed": self.properties_changed,
            "deltas": {
                "dx": _r(self.dx),
                "dy": _r(self.dy),
                "distance": _r(self.distance),
                "d_width": _r(self.d_width),
                "d_height": _r(self.d_height),
                "d_length": _r(self.d_length),
                "d_area": _r(self.d_area),
            },
            "property_changes": self.property_changes,
            "before": _entity_snapshot(self.before) if self.before else None,
            "after": _entity_snapshot(self.after) if self.after else None,
        }


@dataclass(frozen=True)
class RegressionConfig:
    """Optional area-budget and clearance thresholds (in meters / m^2)."""

    min_total_area: float | None = None
    max_total_area: float | None = None
    max_area_loss: float | None = None
    min_room_area: float | None = None
    min_clearance: float | None = None


@dataclass(frozen=True)
class RegressionViolation:
    """A single regression check failure."""

    rule: str
    message: str
    actual: float
    threshold: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule": self.rule,
            "message": self.message,
            "actual": _r(self.actual),
            "threshold": _r(self.threshold),
        }


@dataclass(frozen=True)
class DiffResult:
    """Complete diff between two FloorPlan revisions."""

    plan_a: FloorPlan
    plan_b: FloorPlan
    categories: dict[str, list[EntityDiff]]
    summary: dict[str, Any]
    regressions: list[RegressionViolation] = field(default_factory=list)

    @property
    def has_regressions(self) -> bool:
        return len(self.regressions) > 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "units": "m",
            "metadata": {
                "before": {
                    "title": self.plan_a.title,
                    "units": self.plan_a.units,
                    "scale": self.plan_a.scale,
                    "width_m": _r(self.plan_a.width) if self.plan_a.width is not None else None,
                    "height_m": _r(self.plan_a.height) if self.plan_a.height is not None else None,
                },
                "after": {
                    "title": self.plan_b.title,
                    "units": self.plan_b.units,
                    "scale": self.plan_b.scale,
                    "width_m": _r(self.plan_b.width) if self.plan_b.width is not None else None,
                    "height_m": _r(self.plan_b.height) if self.plan_b.height is not None else None,
                },
            },
            "summary": self.summary,
            "entities": {
                cat: [ed.to_dict() for ed in diffs]
                for cat, diffs in self.categories.items()
            },
            "regressions": [r.to_dict() for r in self.regressions],
        }


def evaluate_regressions(
    plan_a: FloorPlan,
    plan_b: FloorPlan,
    config: RegressionConfig | None,
) -> list[RegressionViolation]:
    """Check area-budget and clearance thresholds on plan_b relative to plan_a."""
    if config is None:
        return []
    violations: list[RegressionViolation] = []

    area_before = sum(r.area for r in plan_a.rooms.values())
    area_after = sum(r.area for r in plan_b.rooms.values())
    area_loss = area_before - area_after

    if config.min_total_area is not None and area_after < config.min_total_area - EPS:
        violations.append(
            RegressionViolation(
                rule="min_total_area",
                message=f"Total room area {area_after:.3f} m^2 is below minimum {config.min_total_area:.3f} m^2",
                actual=area_after,
                threshold=config.min_total_area,
            )
        )
    if config.max_total_area is not None and area_after > config.max_total_area + EPS:
        violations.append(
            RegressionViolation(
                rule="max_total_area",
                message=f"Total room area {area_after:.3f} m^2 exceeds maximum {config.max_total_area:.3f} m^2",
                actual=area_after,
                threshold=config.max_total_area,
            )
        )
    if config.max_area_loss is not None and area_loss > config.max_area_loss + EPS:
        violations.append(
            RegressionViolation(
                rule="max_area_loss",
                message=f"Room area loss {area_loss:.3f} m^2 exceeds allowed {config.max_area_loss:.3f} m^2",
                actual=area_loss,
                threshold=config.max_area_loss,
            )
        )
    if config.min_room_area is not None:
        for rid in sorted(plan_b.rooms):
            room = plan_b.rooms[rid]
            if room.area < config.min_room_area - EPS:
                violations.append(
                    RegressionViolation(
                        rule="min_room_area",
                        message=f"Room '{rid}' ({room.label}) area {room.area:.3f} m^2 is below minimum {config.min_room_area:.3f} m^2",
                        actual=room.area,
                        threshold=config.min_room_area,
                    )
                )
    if config.min_clearance is not None:
        for did in sorted(plan_b.doors):
            door = plan_b.doors[did]
            if door.width < config.min_clearance - EPS:
                violations.append(
                    RegressionViolation(
                        rule="min_clearance",
                        message=f"Door '{did}' width {door.width:.3f} m is below minimum clearance {config.min_clearance:.3f} m",
                        actual=door.width,
                        threshold=config.min_clearance,
                    )
                )
        furn_ids = sorted(plan_b.furniture)
        for i, fid1 in enumerate(furn_ids):
            f1 = plan_b.furniture[fid1]
            for fid2 in furn_ids[i + 1 :]:
                f2 = plan_b.furniture[fid2]
                gap = _rect_gap(f1, f2)
                if gap < config.min_clearance - EPS:
                    violations.append(
                        RegressionViolation(
                            rule="min_clearance",
                            message=f"Clearance between furniture '{fid1}' and '{fid2}' is {gap:.3f} m (min {config.min_clearance:.3f} m)",
                            actual=gap,
                            threshold=config.min_clearance,
                        )
                    )
    return violations


def diff_plans(
    plan_a: FloorPlan,
    plan_b: FloorPlan,
    *,
    regression_config: RegressionConfig | None = None,
) -> DiffResult:
    """Compute a deterministic, unit-aware diff between two FloorPlans."""
    categories: dict[str, list[EntityDiff]] = {}
    category_counts: dict[str, dict[str, int]] = {}

    for cat in ENTITY_CATEGORIES:
        map_a = plan_a.by_category(cat)
        map_b = plan_b.by_category(cat)
        all_ids = sorted(set(map_a.keys()) | set(map_b.keys()))
        diffs: list[EntityDiff] = []
        counts = {
            "added": 0,
            "removed": 0,
            "moved": 0,
            "resized": 0,
            "moved_and_resized": 0,
            "modified": 0,
            "unchanged": 0,
            "total_before": len(map_a),
            "total_after": len(map_b),
        }

        for eid in all_ids:
            a = map_a.get(eid)
            b = map_b.get(eid)
            if a is None and b is not None:
                status = "added"
                ed = EntityDiff(
                    id=eid,
                    category=cat,
                    status=status,
                    moved=False,
                    resized=False,
                    properties_changed=False,
                    dx=0.0,
                    dy=0.0,
                    distance=0.0,
                    d_width=b.width,
                    d_height=b.height,
                    d_length=b.length,
                    d_area=b.area,
                    before=None,
                    after=b,
                )
            elif a is not None and b is None:
                status = "removed"
                ed = EntityDiff(
                    id=eid,
                    category=cat,
                    status=status,
                    moved=False,
                    resized=False,
                    properties_changed=False,
                    dx=0.0,
                    dy=0.0,
                    distance=0.0,
                    d_width=-a.width,
                    d_height=-a.height,
                    d_length=-a.length,
                    d_area=-a.area,
                    before=a,
                    after=None,
                )
            else:
                assert a is not None and b is not None
                moved, resized = _detect_motion_and_resize(a, b)
                prop_changes = _compare_properties(a.properties, b.properties)
                props_changed = len(prop_changes) > 0
                if moved and resized:
                    status = "moved_and_resized"
                elif moved:
                    status = "moved"
                elif resized:
                    status = "resized"
                elif props_changed:
                    status = "modified"
                else:
                    status = "unchanged"

                dx = b.cx - a.cx
                dy = b.cy - a.cy
                ed = EntityDiff(
                    id=eid,
                    category=cat,
                    status=status,
                    moved=moved,
                    resized=resized,
                    properties_changed=props_changed,
                    dx=dx,
                    dy=dy,
                    distance=math.hypot(dx, dy),
                    d_width=b.width - a.width,
                    d_height=b.height - a.height,
                    d_length=b.length - a.length,
                    d_area=b.area - a.area,
                    before=a,
                    after=b,
                    property_changes=prop_changes,
                )
            counts[status] += 1
            diffs.append(ed)

        categories[cat] = diffs
        category_counts[cat] = counts

    room_area_before = sum(r.area for r in plan_a.rooms.values())
    room_area_after = sum(r.area for r in plan_b.rooms.values())
    wall_len_before = sum(w.length for w in plan_a.walls.values())
    wall_len_after = sum(w.length for w in plan_b.walls.values())

    regressions = evaluate_regressions(plan_a, plan_b, regression_config)

    summary = {
        "counts": category_counts,
        "room_area_m2": {
            "before": _r(room_area_before),
            "after": _r(room_area_after),
            "delta": _r(room_area_after - room_area_before),
        },
        "wall_length_m": {
            "before": _r(wall_len_before),
            "after": _r(wall_len_after),
            "delta": _r(wall_len_after - wall_len_before),
        },
        "has_changes": any(
            ed.status != "unchanged"
            for diffs in categories.values()
            for ed in diffs
        ),
        "regression_count": len(regressions),
    }

    return DiffResult(
        plan_a=plan_a,
        plan_b=plan_b,
        categories=categories,
        summary=summary,
        regressions=regressions,
    )
