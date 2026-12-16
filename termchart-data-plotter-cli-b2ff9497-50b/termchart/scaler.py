"""Deterministic auto-scaling and axis tick calculation."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class AxisScale:
    """Resolved axis bounds and tick marks for a numeric series."""

    data_min: float
    data_max: float
    axis_min: float
    axis_max: float
    step: float
    ticks: tuple[float, ...]
    is_empty: bool = False
    is_constant: bool = False

    @property
    def span(self) -> float:
        return self.axis_max - self.axis_min


def _clean_float(value: float, decimals: int = 10) -> float:
    cleaned = round(value, decimals)
    if abs(cleaned) < 1e-12:
        return 0.0
    return cleaned


def _step_decimals(step: float) -> int:
    if step <= 0.0:
        return 6
    exp = math.floor(math.log10(step))
    return max(0, min(10, -exp + 2))


def _nice_num(value: float, round_result: bool) -> float:
    if value <= 0.0:
        return 1.0
    exponent = math.floor(math.log10(value))
    fraction = value / (10.0 ** exponent)
    if round_result:
        if fraction < 1.5:
            nice = 1.0
        elif fraction < 3.0:
            nice = 2.0
        elif fraction < 7.0:
            nice = 5.0
        else:
            nice = 10.0
    else:
        if fraction <= 1.0:
            nice = 1.0
        elif fraction <= 2.0:
            nice = 2.0
        elif fraction <= 5.0:
            nice = 5.0
        else:
            nice = 10.0
    return nice * (10.0 ** exponent)


def compute_scale(
    values: Iterable[float],
    max_ticks: int = 5,
    include_zero: bool = False,
) -> AxisScale:
    """Compute deterministic nice axis bounds and ticks for numeric values."""
    if max_ticks < 2:
        raise ValueError(f"max_ticks must be >= 2, got {max_ticks}")

    pts = [float(v) for v in values]
    for v in pts:
        if not math.isfinite(v):
            raise ValueError(f"Cannot scale non-finite value: {v!r}")

    if not pts:
        return AxisScale(
            data_min=0.0,
            data_max=0.0,
            axis_min=0.0,
            axis_max=1.0,
            step=0.5,
            ticks=(0.0, 0.5, 1.0),
            is_empty=True,
            is_constant=True,
        )

    data_min = min(pts)
    data_max = max(pts)

    if data_min == data_max:
        v = data_min
        if include_zero:
            if v == 0.0:
                lo, hi = 0.0, 1.0
            elif v > 0.0:
                lo, hi = 0.0, v
            else:
                lo, hi = v, 0.0
        else:
            pad = max(1.0, abs(v) * 0.1)
            lo, hi = v - pad, v + pad
        is_constant = True
    else:
        lo = min(0.0, data_min) if include_zero else data_min
        hi = max(0.0, data_max) if include_zero else data_max
        is_constant = False

    raw_range = _nice_num(hi - lo, round_result=False)
    step = _nice_num(raw_range / (max_ticks - 1), round_result=True)
    decimals = _step_decimals(step)

    axis_min = _clean_float(math.floor(lo / step) * step, decimals)
    axis_max = _clean_float(math.ceil(hi / step) * step, decimals)
    if axis_max <= axis_min:
        axis_max = _clean_float(axis_min + step, decimals)

    ticks_list: list[float] = []
    cur = axis_min
    limit = axis_max + step * 0.5
    while cur <= limit:
        ticks_list.append(_clean_float(cur, decimals))
        cur += step
        if len(ticks_list) > max_ticks + 10:
            break

    return AxisScale(
        data_min=data_min,
        data_max=data_max,
        axis_min=axis_min,
        axis_max=axis_max,
        step=_clean_float(step, decimals),
        ticks=tuple(ticks_list),
        is_empty=False,
        is_constant=is_constant,
    )


def normalize_value(value: float, scale: AxisScale, clamp: bool = True) -> float:
    """Normalize a numeric value into [0.0, 1.0] relative to an AxisScale."""
    if not math.isfinite(value):
        raise ValueError(f"Cannot normalize non-finite value: {value!r}")
    span = scale.span
    if span <= 0.0:
        return 0.5
    ratio = (value - scale.axis_min) / span
    if clamp:
        return max(0.0, min(1.0, ratio))
    return ratio


def map_to_pixels(value: float, scale: AxisScale, size: int) -> int:
    """Map a numeric value to a deterministic integer index in [0, size - 1]."""
    if size <= 0:
        raise ValueError(f"size must be > 0, got {size}")
    if size == 1:
        return 0
    norm = normalize_value(value, scale, clamp=True)
    idx = int(round(norm * (size - 1)))
    return max(0, min(size - 1, idx))


def format_tick(value: float, step: float | None = None) -> str:
    """Format a tick value cleanly without trailing '.0' or float noise."""
    if abs(value) < 1e-12:
        value = 0.0
    if step is not None and step > 0.0:
        decimals = _step_decimals(step)
        value = _clean_float(value, decimals)
    if float(value).is_integer():
        return str(int(round(value)))
    return f"{value:g}"
