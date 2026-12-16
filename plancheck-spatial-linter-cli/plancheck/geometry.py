"""2D axis-aligned geometry helpers for PlanCheck."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class Rect:
    """Axis-aligned 2D rectangle."""

    x: float
    y: float
    width: float
    height: float

    @property
    def x2(self) -> float:
        return self.x + self.width

    @property
    def y2(self) -> float:
        return self.y + self.height

    @property
    def area(self) -> float:
        return max(0.0, self.width) * max(0.0, self.height)

    @property
    def center(self) -> tuple[float, float]:
        return (self.x + self.width / 2.0, self.y + self.height / 2.0)

    def expanded(self, margin: float) -> "Rect":
        return Rect(
            x=self.x - margin,
            y=self.y - margin,
            width=self.width + 2.0 * margin,
            height=self.height + 2.0 * margin,
        )

    def to_dict(self) -> dict[str, float]:
        return {
            "x": round(self.x, 4),
            "y": round(self.y, 4),
            "width": round(self.width, 4),
            "height": round(self.height, 4),
        }


def intersection(a: Rect, b: Rect, eps: float = 1e-9) -> Optional[Rect]:
    """Return the positive-area intersection rectangle of *a* and *b*, or None."""
    ix1 = max(a.x, b.x)
    iy1 = max(a.y, b.y)
    ix2 = min(a.x2, b.x2)
    iy2 = min(a.y2, b.y2)
    if ix2 - ix1 > eps and iy2 - iy1 > eps:
        return Rect(x=ix1, y=iy1, width=ix2 - ix1, height=iy2 - iy1)
    return None


def contains(outer: Rect, inner: Rect, eps: float = 1e-9) -> bool:
    """Return True if *inner* lies completely within *outer* (inclusive of edges)."""
    return (
        inner.x >= outer.x - eps
        and inner.y >= outer.y - eps
        and inner.x2 <= outer.x2 + eps
        and inner.y2 <= outer.y2 + eps
    )


def rect_distance(a: Rect, b: Rect) -> float:
    """Return minimum Euclidean distance between two axis-aligned rectangles.

    Returns 0.0 when rectangles overlap or touch at an edge/corner.
    """
    dx = max(0.0, a.x - b.x2, b.x - a.x2)
    dy = max(0.0, a.y - b.y2, b.y - a.y2)
    return math.hypot(dx, dy)


def pinch_point(a: Rect, b: Rect) -> tuple[float, float]:
    """Return a representative (x, y) coordinate of the closest gap between *a* and *b*."""
    if a.x2 <= b.x:
        px = (a.x2 + b.x) / 2.0
    elif b.x2 <= a.x:
        px = (b.x2 + a.x) / 2.0
    else:
        px = (max(a.x, b.x) + min(a.x2, b.x2)) / 2.0

    if a.y2 <= b.y:
        py = (a.y2 + b.y) / 2.0
    elif b.y2 <= a.y:
        py = (b.y2 + a.y) / 2.0
    else:
        py = (max(a.y, b.y) + min(a.y2, b.y2)) / 2.0

    return (round(px, 4), round(py, 4))
