"""TermChart: Zero-dependency terminal data plotter."""

from termchart.parser import ParsedDataset, Series, parse_data, parse_file, parse_text
from termchart.renderers import render_bar, render_line, render_sparkline
from termchart.scaler import (
    AxisScale,
    compute_scale,
    format_tick,
    map_to_pixels,
    normalize_value,
)

__all__ = [
    "AxisScale",
    "ParsedDataset",
    "Series",
    "compute_scale",
    "format_tick",
    "map_to_pixels",
    "normalize_value",
    "parse_data",
    "parse_file",
    "parse_text",
    "render_bar",
    "render_line",
    "render_sparkline",
]

__version__ = "0.1.0"
