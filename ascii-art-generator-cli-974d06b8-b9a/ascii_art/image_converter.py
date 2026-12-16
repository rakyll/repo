"""Convert decoded PNG/JPEG images into deterministic ASCII art."""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from ascii_art.image_io import ImageData, load_image

RAMPS: dict[str, str] = {
    "standard": "@%#*+=-:. ",
    "detailed": (
        "$@B%8&WM#*oahkbdpqwmZO0QLCJUYXzcvunxrjft/\\|()1{}[]?-_+~<>i!lI;:,\"^`'. "
    ),
    "simple": "#@*+=-:. ",
    "minimal": "@#*+:. ",
    "binary": "# ",
}


@dataclass(frozen=True)
class ConversionOptions:
    """Configuration for image-to-ASCII conversion."""

    width: int = 80
    aspect_ratio: float = 0.5
    ramp: str = "standard"
    invert: bool = False

    def __post_init__(self) -> None:
        if self.width <= 0:
            raise ValueError("Output width must be a positive integer.")
        if self.aspect_ratio <= 0:
            raise ValueError("Aspect ratio must be positive.")
        resolve_ramp(self.ramp, invert=self.invert)


def resolve_ramp(ramp: str, invert: bool = False) -> str:
    """Resolve a preset ramp name or custom character ramp string."""
    chars = RAMPS.get(ramp, ramp)
    if len(chars) < 2:
        raise ValueError("Character ramp must contain at least 2 characters.")
    return chars[::-1] if invert else chars


def list_ramps() -> dict[str, str]:
    """Return a copy of the built-in character ramp presets."""
    return dict(RAMPS)


def _luminance(rgb: tuple[int, int, int]) -> float:
    r, g, b = rgb
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def convert_image_to_ascii(
    image: ImageData,
    options: ConversionOptions | None = None,
    **overrides: Any,
) -> str:
    """Convert an ImageData object to a multi-line ASCII art string."""
    opts = options or ConversionOptions()
    if overrides:
        opts = replace(opts, **overrides)

    ramp_chars = resolve_ramp(opts.ramp, invert=opts.invert)
    ramp_last = len(ramp_chars) - 1

    out_width = opts.width
    out_height = max(1, int(round(image.height * (out_width / image.width) * opts.aspect_ratio)))

    # Precompute luminance grid for fast box-averaged sampling.
    lum_grid = [_luminance(px) for px in image.pixels]
    src_w = image.width
    src_h = image.height

    lines: list[str] = []
    for oy in range(out_height):
        y0 = (oy * src_h) / out_height
        y1 = ((oy + 1) * src_h) / out_height
        iy0 = max(0, int(y0))
        iy1 = min(src_h, max(iy0 + 1, int(round(y1)) if y1 > iy0 + 1 else iy0 + 1))
        if iy1 <= iy0:
            iy1 = min(src_h, iy0 + 1)

        row_chars: list[str] = []
        for ox in range(out_width):
            x0 = (ox * src_w) / out_width
            x1 = ((ox + 1) * src_w) / out_width
            ix0 = max(0, int(x0))
            ix1 = min(src_w, max(ix0 + 1, int(round(x1)) if x1 > ix0 + 1 else ix0 + 1))
            if ix1 <= ix0:
                ix1 = min(src_w, ix0 + 1)

            total = 0.0
            count = 0
            for sy in range(iy0, iy1):
                row_off = sy * src_w
                for sx in range(ix0, ix1):
                    total += lum_grid[row_off + sx]
                    count += 1

            avg_lum = total / count if count else 0.0
            idx = int(round((avg_lum / 255.0) * ramp_last))
            if idx < 0:
                idx = 0
            elif idx > ramp_last:
                idx = ramp_last
            row_chars.append(ramp_chars[idx])
        lines.append("".join(row_chars))

    return "\n".join(lines)


def image_to_ascii(
    path: str | Path,
    options: ConversionOptions | None = None,
    **overrides: Any,
) -> str:
    """Load a PNG or JPEG file from disk and convert it to ASCII art."""
    image = load_image(path)
    return convert_image_to_ascii(image, options=options, **overrides)
