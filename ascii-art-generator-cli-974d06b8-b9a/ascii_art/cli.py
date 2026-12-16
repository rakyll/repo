"""Unified command-line interface for the ASCII Art Generator."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Sequence

from ascii_art import __version__
from ascii_art.banner import FONTS, list_fonts, render_banner
from ascii_art.gallery import (
    list_artworks,
    list_categories,
    render_artwork,
    render_gallery,
)
from ascii_art.image_converter import (
    ConversionOptions,
    image_to_ascii,
    list_ramps,
)
from ascii_art.image_io import ImageDecodeError


def _write_output(content: str, output_path: str | None) -> None:
    if output_path:
        dest = Path(output_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content + "\n", encoding="utf-8")
    else:
        print(content)


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level argument parser for the CLI."""
    parser = argparse.ArgumentParser(
        prog="ascii-art",
        description=(
            "Self-contained ASCII Art Generator CLI: convert PNG/JPEG images, "
            "render multi-font text banners, and browse the curated 10-artwork gallery."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # --- image subcommand ---
    img_parser = subparsers.add_parser(
        "image",
        help="Convert a PNG or baseline JPEG image to ASCII art.",
    )
    img_parser.add_argument(
        "path",
        nargs="?",
        help="Path to the input PNG or JPEG image.",
    )
    img_parser.add_argument(
        "-w",
        "--width",
        type=int,
        default=80,
        help="Output width in characters (default: 80).",
    )
    img_parser.add_argument(
        "-a",
        "--aspect-ratio",
        type=float,
        default=0.5,
        help="Vertical aspect-ratio correction factor (default: 0.5).",
    )
    img_parser.add_argument(
        "-r",
        "--ramp",
        default="standard",
        help="Built-in ramp preset name or custom character ramp string (default: standard).",
    )
    img_parser.add_argument(
        "-i",
        "--invert",
        action="store_true",
        help="Invert brightness mapping.",
    )
    img_parser.add_argument(
        "--list-ramps",
        action="store_true",
        help="List built-in character ramp presets and exit.",
    )
    img_parser.add_argument(
        "-o",
        "--output",
        help="Write generated ASCII art to a file instead of stdout.",
    )

    # --- banner subcommand ---
    banner_parser = subparsers.add_parser(
        "banner",
        help="Render text into a multi-line ASCII banner.",
    )
    banner_parser.add_argument(
        "text",
        nargs="?",
        help="Text to render as an ASCII banner.",
    )
    banner_parser.add_argument(
        "-f",
        "--font",
        default="block",
        choices=tuple(FONTS.keys()),
        help="Built-in banner font (default: block).",
    )
    banner_parser.add_argument(
        "-s",
        "--spacing",
        type=int,
        default=1,
        help="Spaces between characters (default: 1).",
    )
    banner_parser.add_argument(
        "--list-fonts",
        action="store_true",
        help="List built-in banner fonts and exit.",
    )
    banner_parser.add_argument(
        "-o",
        "--output",
        help="Write generated banner to a file instead of stdout.",
    )

    # --- gallery subcommand ---
    gallery_parser = subparsers.add_parser(
        "gallery",
        help="Browse or display the curated pack of 10 original ASCII artworks.",
    )
    gallery_parser.add_argument(
        "--list",
        action="store_true",
        help="List available artworks with metadata (default if no action is given).",
    )
    gallery_parser.add_argument(
        "--show",
        metavar="ID_OR_INDEX",
        help="Display a specific artwork by id (e.g. rocket) or 1-based index (1..10).",
    )
    gallery_parser.add_argument(
        "--all",
        action="store_true",
        help="Display all artworks (optionally filtered by --category).",
    )
    gallery_parser.add_argument(
        "-c",
        "--category",
        help="Filter artworks by category.",
    )
    gallery_parser.add_argument(
        "--no-header",
        action="store_true",
        help="Omit title/metadata header when displaying artwork(s).",
    )
    gallery_parser.add_argument(
        "-o",
        "--output",
        help="Write gallery output to a file instead of stdout.",
    )

    return parser


def _handle_image(args: argparse.Namespace) -> int:
    if args.list_ramps:
        lines = [f"{name:10s} {chars!r}" for name, chars in list_ramps().items()]
        _write_output("\n".join(lines), args.output)
        return 0

    if not args.path:
        print("error: image path is required unless --list-ramps is specified.", file=sys.stderr)
        return 2

    options = ConversionOptions(
        width=args.width,
        aspect_ratio=args.aspect_ratio,
        ramp=args.ramp,
        invert=args.invert,
    )
    ascii_art = image_to_ascii(args.path, options=options)
    _write_output(ascii_art, args.output)
    return 0


def _handle_banner(args: argparse.Namespace) -> int:
    if args.list_fonts:
        lines = [
            f"{font.name:8s} (height={font.height}) - {font.description}"
            for font in list_fonts()
        ]
        _write_output("\n".join(lines), args.output)
        return 0

    if args.text is None:
        print("error: banner text is required unless --list-fonts is specified.", file=sys.stderr)
        return 2

    rendered = render_banner(args.text, font=args.font, spacing=args.spacing)
    _write_output(rendered, args.output)
    return 0


def _handle_gallery(args: argparse.Namespace) -> int:
    include_header = not args.no_header

    if args.show is not None:
        rendered = render_artwork(args.show, include_header=include_header)
        _write_output(rendered, args.output)
        return 0

    if args.all:
        rendered = render_gallery(category=args.category, include_header=include_header)
        _write_output(rendered, args.output)
        return 0

    # Default or --list
    items = list_artworks(category=args.category)
    if not items:
        categories = ", ".join(list_categories())
        raise KeyError(
            f"No artworks found for category '{args.category}'. Available categories: {categories}"
        )

    lines = []
    for idx, art in enumerate(items, start=1):
        lines.append(
            f"{idx:2d}. {art.id:12s} | {art.title:18s} | {art.category:12s} | "
            f"{art.width}x{art.height} | {art.description}"
        )
    _write_output("\n".join(lines), args.output)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "image":
            return _handle_image(args)
        if args.command == "banner":
            return _handle_banner(args)
        if args.command == "gallery":
            return _handle_gallery(args)
        parser.error(f"Unknown command: {args.command}")
        return 2
    except (FileNotFoundError, ImageDecodeError, ValueError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
