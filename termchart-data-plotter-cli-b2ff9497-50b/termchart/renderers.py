"""Deterministic pure-function terminal chart renderers."""

from __future__ import annotations

import math
from typing import Sequence

from termchart.parser import Series
from termchart.scaler import compute_scale, format_tick, map_to_pixels, normalize_value

SPARK_BLOCKS = "▁▂▃▄▅▆▇█"
_BAR_FRACTIONS = ("", "▏", "▎", "▍", "▌", "▋", "▊", "▉")

# Braille dot bitmasks indexed by [dy][dx] for a 2x4 cell (top-to-bottom, left-to-right).
_BRAILLE_DOTS = (
    (0x01, 0x08),
    (0x02, 0x10),
    (0x04, 0x20),
    (0x40, 0x80),
)
_BRAILLE_BASE = 0x2800


def _clean_values(values: Sequence[float]) -> list[float]:
    cleaned: list[float] = []
    for v in values:
        fv = float(v)
        if not math.isfinite(fv):
            raise ValueError(f"Non-finite value in series: {v!r}")
        cleaned.append(fv)
    return cleaned


def _downsample(values: Sequence[float], target_len: int) -> list[float]:
    """Deterministically downsample values to target_len by bucket averaging."""
    n = len(values)
    if target_len <= 0 or n <= target_len:
        return list(values)
    if target_len == 1:
        return [sum(values) / n]

    result: list[float] = []
    for i in range(target_len):
        start = int(math.floor(i * n / target_len))
        end = int(math.floor((i + 1) * n / target_len))
        if end <= start:
            end = min(n, start + 1)
        bucket = values[start:end]
        result.append(sum(bucket) / len(bucket))
    return result


def _format_bar_fill(ratio: float, bar_width: int) -> str:
    if bar_width <= 0:
        return ""
    clamped = max(0.0, min(1.0, ratio))
    eighths = int(round(clamped * bar_width * 8))
    full = eighths // 8
    rem = eighths % 8
    if full >= bar_width:
        return "█" * bar_width
    bar = "█" * full
    if rem > 0:
        bar += _BAR_FRACTIONS[rem]
    return bar


def render_bar(
    values: Sequence[float],
    labels: Sequence[str] | None = None,
    width: int = 50,
    title: str | None = None,
    legend: str | None = None,
    show_values: bool = True,
) -> str:
    """Render a deterministic horizontal terminal bar chart."""
    cleaned = _clean_values(values)
    lines: list[str] = []
    if title:
        lines.append(title)

    if not cleaned:
        lines.append("(empty)")
        if legend:
            lines.append(f"Legend: {legend}")
        return "\n".join(lines)

    resolved_labels = (
        [str(lbl) for lbl in labels]
        if labels is not None
        else [str(i + 1) for i in range(len(cleaned))]
    )
    if len(resolved_labels) != len(cleaned):
        raise ValueError(
            f"Label count ({len(resolved_labels)}) does not match value count ({len(cleaned)})"
        )

    scale = compute_scale(cleaned, include_zero=True)
    val_strs = [format_tick(v) for v in cleaned]
    max_lbl_w = max((len(lbl) for lbl in resolved_labels), default=1)
    max_val_w = max((len(vs) for vs in val_strs), default=1) if show_values else 0

    overhead = max_lbl_w + 3 + (max_val_w + 1 if show_values else 0)
    bar_width = max(10, width - overhead)

    for lbl, val, val_str in zip(resolved_labels, cleaned, val_strs):
        if scale.is_constant:
            ratio = 0.5 if val == 0.0 else 1.0
        else:
            ratio = normalize_value(val, scale, clamp=True)
        bar = _format_bar_fill(ratio, bar_width)
        if show_values:
            lines.append(f"{lbl.ljust(max_lbl_w)} │ {bar.ljust(bar_width)} {val_str.rjust(max_val_w)}")
        else:
            lines.append(f"{lbl.ljust(max_lbl_w)} │ {bar}")

    if legend:
        lines.append(f"Legend: █ {legend}")
    return "\n".join(lines)


def _bresenham(x0: int, y0: int, x1: int, y1: int) -> list[tuple[int, int]]:
    points: list[tuple[int, int]] = []
    dx = abs(x1 - x0)
    dy = abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx - dy

    x, y = x0, y0
    while True:
        points.append((x, y))
        if x == x1 and y == y1:
            break
        e2 = 2 * err
        if e2 > -dy:
            err -= dy
            x += sx
        if e2 < dx:
            err += dx
            y += sy
    return points


def render_line(
    data: Sequence[float] | Sequence[Series],
    labels: Sequence[str] | None = None,
    width: int = 60,
    height: int = 12,
    title: str | None = None,
    legend: str | None = None,
) -> str:
    """Render a deterministic Braille line plot (Unicode U+2800-U+28FF)."""
    if height < 2:
        raise ValueError(f"height must be >= 2, got {height}")
    if width < 10:
        raise ValueError(f"width must be >= 10, got {width}")

    # Normalize input into a list of Series
    series_list: list[Series] = []
    if len(data) == 0:
        series_list = []
    elif isinstance(data[0], Series):
        for s in data:  # type: ignore[union-attr]
            cleaned = tuple(_clean_values(s.values))
            if cleaned:
                series_list.append(Series(name=s.name, labels=s.labels, values=cleaned))
    else:
        cleaned = tuple(_clean_values(data))  # type: ignore[arg-type]
        if cleaned:
            lbls = (
                tuple(str(l) for l in labels)
                if labels is not None
                else tuple(str(i + 1) for i in range(len(cleaned)))
            )
            series_list.append(Series(name="value", labels=lbls, values=cleaned))

    lines: list[str] = []
    if title:
        lines.append(title)

    if not series_list:
        lines.append("(empty)")
        if legend:
            lines.append(f"Legend: {legend}")
        return "\n".join(lines)

    all_values = [v for s in series_list for v in s.values]
    scale = compute_scale(all_values, max_ticks=min(5, height), include_zero=False)

    top_tick = format_tick(scale.axis_max, scale.step)
    mid_val = (scale.axis_min + scale.axis_max) / 2.0
    mid_tick = format_tick(mid_val, scale.step)
    bot_tick = format_tick(scale.axis_min, scale.step)
    y_label_w = max(len(top_tick), len(mid_tick), len(bot_tick))

    plot_cols = max(8, width - y_label_w - 2)
    px_w = plot_cols * 2
    px_h = height * 4

    grid = [[0 for _ in range(plot_cols)] for _ in range(height)]

    def set_pixel(px: int, py: int) -> None:
        if 0 <= px < px_w and 0 <= py < px_h:
            cell_x = px // 2
            cell_y = py // 4
            dx = px % 2
            dy = py % 4
            grid[cell_y][cell_x] |= _BRAILLE_DOTS[dy][dx]

    for s in series_list:
        vals = s.values
        if len(vals) > px_w:
            vals = tuple(_downsample(vals, px_w))

        if len(vals) == 1:
            px = px_w // 2
            # Invert y so higher values are near top (row 0)
            py_from_bottom = map_to_pixels(vals[0], scale, px_h)
            py = (px_h - 1) - py_from_bottom
            set_pixel(px, py)
        else:
            coords: list[tuple[int, int]] = []
            for idx, v in enumerate(vals):
                px = int(round(idx * (px_w - 1) / (len(vals) - 1)))
                py_from_bottom = map_to_pixels(v, scale, px_h)
                py = (px_h - 1) - py_from_bottom
                coords.append((px, py))

            for i in range(len(coords) - 1):
                x0, y0 = coords[i]
                x1, y1 = coords[i + 1]
                for bx, by in _bresenham(x0, y0, x1, y1):
                    set_pixel(bx, by)

    mid_row = height // 2
    for row in range(height):
        if row == 0:
            y_lbl = top_tick.rjust(y_label_w)
        elif row == mid_row:
            y_lbl = mid_tick.rjust(y_label_w)
        elif row == height - 1:
            y_lbl = bot_tick.rjust(y_label_w)
        else:
            y_lbl = " " * y_label_w

        braille_row = "".join(chr(_BRAILLE_BASE + cell) for cell in grid[row])
        lines.append(f"{y_lbl} │{braille_row}")

    lines.append(f"{' ' * y_label_w} └{'─' * plot_cols}")

    x_labels = list(labels) if labels is not None else list(series_list[0].labels)
    if x_labels:
        left_lbl = x_labels[0]
        right_lbl = x_labels[-1]
        if len(x_labels) == 1:
            x_axis_line = f"{' ' * (y_label_w + 2)}{left_lbl}"
        elif len(left_lbl) + len(right_lbl) + 1 <= plot_cols:
            gap = plot_cols - len(left_lbl) - len(right_lbl)
            x_axis_line = f"{' ' * (y_label_w + 2)}{left_lbl}{' ' * gap}{right_lbl}"
        else:
            x_axis_line = f"{' ' * (y_label_w + 2)}{left_lbl[:plot_cols]}"
        lines.append(x_axis_line)

    if legend:
        lines.append(f"Legend: {legend}")
    elif len(series_list) > 1:
        names = ", ".join(s.name for s in series_list)
        lines.append(f"Legend: {names}")

    return "\n".join(lines)


def render_sparkline(
    values: Sequence[float],
    width: int | None = None,
    label: str | None = None,
    legend: str | None = None,
) -> str:
    """Render a deterministic single-line Unicode block sparkline."""
    cleaned = _clean_values(values)
    if not cleaned:
        body = "(empty)"
    else:
        series = (
            _downsample(cleaned, width)
            if width is not None and width > 0 and len(cleaned) > width
            else cleaned
        )
        min_v = min(series)
        max_v = max(series)
        if max_v == min_v:
            # Constant or single-point series renders at mid-level block.
            body = SPARK_BLOCKS[3] * len(series)
        else:
            span = max_v - min_v
            chars: list[str] = []
            for val in series:
                idx = round(((val - min_v) / span) * (len(SPARK_BLOCKS) - 1))
                idx = max(0, min(len(SPARK_BLOCKS) - 1, idx))
                chars.append(SPARK_BLOCKS[idx])
            body = "".join(chars)

    out = f"{label}: {body}" if label else body
    if legend:
        out = f"{out} [{legend}]"
    return out
