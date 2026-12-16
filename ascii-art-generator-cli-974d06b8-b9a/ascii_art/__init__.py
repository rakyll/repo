"""Self-contained ASCII Art Generator CLI package."""

__version__ = "0.1.0"

from ascii_art.banner import FONTS, list_fonts, render_banner
from ascii_art.gallery import ARTWORKS, get_artwork, list_artworks, render_artwork
from ascii_art.image_converter import (
    RAMPS,
    ConversionOptions,
    convert_image_to_ascii,
    image_to_ascii,
)
from ascii_art.image_io import ImageData, ImageDecodeError, load_image

__all__ = [
    "__version__",
    "ARTWORKS",
    "ConversionOptions",
    "FONTS",
    "ImageData",
    "ImageDecodeError",
    "RAMPS",
    "convert_image_to_ascii",
    "get_artwork",
    "image_to_ascii",
    "list_artworks",
    "list_fonts",
    "load_image",
    "render_artwork",
    "render_banner",
]
