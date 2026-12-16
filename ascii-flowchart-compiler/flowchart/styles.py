"""UTF-8 box-drawing style definitions and text wrapping helpers."""

import textwrap
from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class BoxStyle:
    name: str
    top_left: str
    top_right: str
    bottom_left: str
    bottom_right: str
    horizontal: str
    vertical: str


BOX_STYLES: Dict[str, BoxStyle] = {
    "single": BoxStyle(
        name="single",
        top_left="┌",
        top_right="┐",
        bottom_left="└",
        bottom_right="┘",
        horizontal="─",
        vertical="│",
    ),
    "double": BoxStyle(
        name="double",
        top_left="╔",
        top_right="╗",
        bottom_left="╚",
        bottom_right="╝",
        horizontal="═",
        vertical="║",
    ),
    "rounded": BoxStyle(
        name="rounded",
        top_left="╭",
        top_right="╮",
        bottom_left="╰",
        bottom_right="╯",
        horizontal="─",
        vertical="│",
    ),
}

VALID_STYLES = tuple(BOX_STYLES.keys())
VALID_DIRECTIONS = ("TB", "LR")


def wrap_label(label: str, max_width: int) -> List[str]:
    """Wrap a node label to fit within max_width, preserving explicit newlines."""
    if max_width < 1:
        max_width = 1
    lines: List[str] = []
    raw_lines = label.splitlines() if label else [""]
    if not raw_lines:
        raw_lines = [""]
    for raw in raw_lines:
        if not raw.strip():
            lines.append("")
            continue
        wrapped = textwrap.wrap(
            raw,
            width=max_width,
            break_long_words=True,
            break_on_hyphens=True,
            replace_whitespace=False,
        )
        lines.extend(wrapped if wrapped else [""])
    return lines if lines else [""]
