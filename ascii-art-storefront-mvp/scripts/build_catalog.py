#!/usr/bin/env python3
"""Generate the 15 curated UTF-8 ASCII art pieces and catalog/manifest.json."""

from __future__ import annotations

import json
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PIECES_DIR = ROOT / "catalog" / "pieces"
MANIFEST_PATH = ROOT / "catalog" / "manifest.json"


def display_width(text: str) -> int:
    width = 0
    for ch in text:
        if unicodedata.combining(ch):
            continue
        if unicodedata.east_asian_width(ch) in ("W", "F"):
            width += 2
        else:
            width += 1
    return width


def pad_line(text: str, width: int = 80, fill: str = " ") -> str:
    w = display_width(text)
    if w > width:
        raise ValueError(f"Line exceeds {width} columns ({w}): {text!r}")
    return text + (fill * (width - w))


def frame_art(title: str, body_lines: list[str], inner_width: int = 76) -> str:
    """Wrap body lines in a clean 80-column double-line box frame."""
    top = "╔" + ("═" * (inner_width + 2)) + "╗"
    header_text = f" {title} "
    pad_total = (inner_width + 2) - display_width(header_text)
    left_pad = pad_total // 2
    right_pad = pad_total - left_pad
    header = "║" + (" " * left_pad) + header_text + (" " * right_pad) + "║"
    sep = "╠" + ("═" * (inner_width + 2)) + "╣"
    framed = [top, header, sep]
    for line in body_lines:
        w = display_width(line)
        if w > inner_width:
            raise ValueError(f"Body line exceeds {inner_width} cols ({w}): {line!r}")
        framed.append("║ " + line + (" " * (inner_width - w)) + " ║")
    bottom = "╚" + ("═" * (inner_width + 2)) + "╝"
    framed.append(bottom)
    return "\n".join(framed) + "\n"


CATALOG_DEFS = [
    {
        "id": "01-orbital-observatory",
        "slug": "orbital-observatory",
        "title": "Orbital Observatory",
        "category": "print",
        "category_label": "Monospace Print",
        "price_personal": 14,
        "price_commercial": 38,
        "price_extended": 95,
        "tags": ["space", "architecture", "celestial", "80-col"],
        "description": "A domed observatory beneath concentric orbital rings and starfields.",
        "art": frame_art(
            "ORBITAL OBSERVATORY  //  EDITION 01",
            [
                "        ✦              .       *         .              ✧           ",
                "    .        *    ╭──────────────────────────╮      .        *      ",
                "        .      ╭──╯   .    ✦        .        ╰──╮       .           ",
                "   ✧          ╱        .       *        ✧        ╲           .      ",
                "             ╱     ╭────────────────────────╮     ╲                 ",
                "      .     │     ╱      ░░░░░░░░░░░░░░      ╲     │      *         ",
                "            │    │     ░░▒▒▓▓██████▓▓▒▒░░     │    │                ",
                "            │    │    ░▒▓██████████████▓▒░    │    │   ╭──────╮     ",
                "            │    │   ░▒▓███  /══════\\  ██▓▒░  │    │  ╱  ══  ╱      ",
                "            │     ╲  ░▒▓██  /  /██\\  \\  ██▓▒░╱     │ ╱  ══  ╱       ",
                "             ╲     ╰─░▒▓██  \\  \\██/  /  ██▓▒─╯    ╱ ╱______╱        ",
                "              ╲       ░▒▓███  \\══════/  ██▓▒░    ╱                  ",
                "               ╰───────░▒▓██████████████▓▒░─────╯                   ",
                "                   ┌────────────────────────┐                       ",
                "               ┌───┴────────────────────────┴───┐                   ",
                "          ┌────┴────────────────────────────────┴────┐              ",
                "    ══════╧══════════════════════════════════════════╧══════        ",
                "     ░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░         ",
            ],
        ),
    },
    {
        "id": "02-cyber-torii",
        "slug": "cyber-torii",
        "title": "Cyber Torii",
        "category": "print",
        "category_label": "Monospace Print",
        "price_personal": 14,
        "price_commercial": 38,
        "price_extended": 95,
        "tags": ["cyberpunk", "architecture", "rain", "japan"],
        "description": "Neon-lit torii gate standing in digital rain with mirrored water reflections.",
        "art": frame_art(
            "CYBER TORII  //  SECTOR 09",
            [
                "  │   ╷     │    ╷   │     ╷    │     ╷   │    ╷     │    ╷   │     ",
                "  ╵   │  ╔══╧════╧═══╧═════╧════╧═════╧═══╧════╧══╗  │    │   ╵     ",
                "      ╵  ╚══╦════════════════════════════════╦══╝  ╵    ╵         ",
                "  ╷         ║    ┌──────────────────────┐    ║         ╷     │      ",
                "  │   ╔═════╩════╧══════════════════════╧════╩═════╗   │     ╵      ",
                "  ╵   ╚═════╦════════════════════════════════╦═════╝   ╵            ",
                "            ║   [◈]                    [◈]   ║            ╷         ",
                "     │      ║                                ║      │     │         ",
                "     ╵      ║           ╭────────╮           ║      ╵               ",
                "            ║           │ ▓▓▓▓▓▓ │           ║            ╷         ",
                "   ╷        ║           │ ▒▒▒▒▒▒ │           ║     │      │         ",
                "   │        ║           │ ░░░░░░ │           ║     ╵                ",
                "  ──────────╨───────────┴────────┴───────────╨──────────────────    ",
                "  ≈≈≈≈≈≈≈≈≈≈│≈≈≈≈≈≈≈≈≈≈≈│≈≈≈≈≈≈≈≈│≈≈≈≈≈≈≈≈≈≈≈│≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈    ",
                "   ≈  ≈  ≈  ┆  ≈  ≈  ≈  ┆  ░░░░  ┆  ≈  ≈  ≈  ┆  ≈  ≈  ≈  ≈  ≈  ≈     ",
                "    ≈   ≈   ┆   ≈   ≈   ┆  ▒▒▒▒  ┆   ≈   ≈   ┆   ≈   ≈   ≈   ≈      ",
            ],
        ),
    },
    {
        "id": "03-brutalist-monolith",
        "slug": "brutalist-monolith",
        "title": "Brutalist Monolith",
        "category": "print",
        "category_label": "Monospace Print",
        "price_personal": 16,
        "price_commercial": 42,
        "price_extended": 110,
        "tags": ["brutalist", "concrete", "geometry", "monolith"],
        "description": "Cantilevered concrete towers cast in sharp sunlit and shadowed block tones.",
        "art": frame_art(
            "BRUTALIST MONOLITH  //  PLATE III",
            [
                "                    ┌──────────────────────────┐                    ",
                "                    │████████████████████▒▒▒▒▒▒│                    ",
                "                    │████████████████████▒▒▒▒▒▒│                    ",
                "            ┌───────┴────────────────────┴─────┴────────┐           ",
                "            │██████████████████████████████████▒▒▒▒▒▒▒▒▒│           ",
                "            │████  ┌──┐  ┌──┐  ┌──┐  ┌──┐  ████▒▒▒▒▒▒▒▒▒│           ",
                "            │████  └──┘  └──┘  └──┘  └──┘  ████▒▒▒▒▒▒▒▒▒│           ",
                "            └───────┬──────────────────────────┬────────┘           ",
                "                    │████████████████████▒▒▒▒▒▒│                    ",
                "                    │███  ┌────┐  ┌────┐ ▒▒▒▒▒▒│                    ",
                "                    │███  │░░░░│  │░░░░│ ▒▒▒▒▒▒│                    ",
                "                    │███  └────┘  └────┘ ▒▒▒▒▒▒│                    ",
                "                    │████████████████████▒▒▒▒▒▒│                    ",
                "        ┌───────────┴────────────────────┴──────────────┐           ",
                "        │▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓│           ",
                "        │▓▓▓▓▓▓▓▓▓▓▓▓▓▓  [  E N T R Y  ]  ▓▓▓▓▓▓▓▓▓▓▓▓▓▓│           ",
                "  ══════╧═══════════════════════════════════════════════╧══════     ",
            ],
        ),
    },
    {
        "id": "04-terminal-bonsai",
        "slug": "terminal-bonsai",
        "title": "Terminal Bonsai",
        "category": "print",
        "category_label": "Monospace Print",
        "price_personal": 14,
        "price_commercial": 38,
        "price_extended": 95,
        "tags": ["botanical", "zen", "organic", "minimal"],
        "description": "Windswept miniature pine rendered in shaded foliage clusters and ceramic pot.",
        "art": frame_art(
            "TERMINAL BONSAI  //  STILLNESS",
            [
                "                      .  * ░▒▓███▓▒░ * .                            ",
                "                  . ░▒▓█████████████████▓▒░                         ",
                "         . ░▒▓███▓▒░  ░░▒▓███████████▓▒░░  . ░▒▓██▓▒░               ",
                "       ░▒▓██████████▓▒░   ╰─╮  │  ╭─╯   ░▒▓███████████▓▒░           ",
                "       ░░▒▓████████▓▒░░     ╰──┼──╯     ░░▒▓█████████▓▒░░           ",
                "            ╰───╮              │           ╭────╯                   ",
                "                ╰──────╮       │     ╭─────╯                        ",
                "                       ╰───────┼─────╯                              ",
                "                               │ ╲         .                        ",
                "                              ╱│  ╲            ·                    ",
                "                             ╱ │   ╲     ·                          ",
                "                            ╱  │    ╲                               ",
                "                    ╔══════╧═══╧═════╧══════╗                       ",
                "                    ║ ▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓ ║                       ",
                "                    ╚══╤═════════════════╤══╝                       ",
                "                       ╧                 ╧                          ",
            ],
        ),
    },
    {
        "id": "05-deep-sea-bathysphere",
        "slug": "deep-sea-bathysphere",
        "title": "Deep Sea Bathysphere",
        "category": "print",
        "category_label": "Monospace Print",
        "price_personal": 15,
        "price_commercial": 40,
        "price_extended": 100,
        "tags": ["ocean", "sci-fi", "sonar", "abyss"],
        "description": "Tethered abyssal diving bell scanning the trench with sonar rings.",
        "art": frame_art(
            "DEEP SEA BATHYSPHERE  //  4200M",
            [
                "                                  ║                                 ",
                "       °                          ║                        ·        ",
                "            ·           ╭─────────╨─────────╮                       ",
                "                       ╱   ┌─────────────┐   ╲         °            ",
                "          °           │   ╱  ░░▒▒▓▓▓▒▒░░  ╲   │                     ",
                "                      │  │  ░▒▓███████▓▒░  │  │    ◄))><            ",
                "                      │  │  ░▒▓███████▓▒░  │  │                     ",
                "           ◄))><      │   ╲  ░░▒▒▓▓▓▒▒░░  ╱   │         ·           ",
                "                       ╲   └─────────────┘   ╱                      ",
                "                        ╰─────────┬─────────╯                       ",
                "                          ╱  ╱    │    ╲  ╲                         ",
                "                         ╱  ╱     ▼     ╲  ╲                        ",
                "                        ·  ·   ( (●) )   ·  ·                       ",
                "                              ( (   ) )                             ",
                "       ╭─╮                   ( (     ) )                  ╭───╮     ",
                "  ─────╯ ╰──────╮       ╭───────────────────╮       ╭─────╯   ╰───  ",
                "  ▓▓▓▓▓▓▓▓▓▓▓▓▓▓╰───────╯▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓╰───────╯▓▓▓▓▓▓▓▓▓▓▓▓▓  ",
            ],
        ),
    },
    {
        "id": "06-synthwave-horizon",
        "slug": "synthwave-horizon",
        "title": "Synthwave Horizon",
        "category": "print",
        "category_label": "Monospace Print",
        "price_personal": 16,
        "price_commercial": 42,
        "price_extended": 110,
        "tags": ["retro", "synthwave", "grid", "sunset"],
        "description": "Scanline sun setting behind twin peaks above an infinite perspective grid.",
        "art": frame_art(
            "SYNTHWAVE HORIZON  //  1984",
            [
                "        ✦               ╭───────────────╮               ✧           ",
                "                      ╭─┴───────────────┴─╮                         ",
                "                     ╱█████████████████████╲                        ",
                "                    ╱───────────────────────╲                       ",
                "                   │▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓│                      ",
                "                   │─────────────────────────│                      ",
                "            ╱╲     │▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒│     ╱╲               ",
                "           ╱  ╲    │─────────────────────────│    ╱  ╲  ╱╲          ",
                "      ╱╲  ╱    ╲   │░░░░░░░░░░░░░░░░░░░░░░░░░│   ╱    ╲╱  ╲         ",
                "  ───╱──╲╱──────╲──┴─────────────────────────┴──╱──────────╲──────  ",
                "    ╱    │      ╱       │       │       │       ╲      │    ╲       ",
                "   ╱─────┼─────╱────────┼───────┼───────┼────────╲─────┼─────╲      ",
                "  ╱      │    ╱         │       │       │         ╲    │      ╲     ",
                " ╱───────┼───╱──────────┼───────┼───────┼──────────╲───┼───────╲    ",
                "╱        │  ╱           │       │       │           ╲  │        ╲   ",
                "─────────┴─╱────────────┴───────┴───────┴────────────╲─┴─────────   ",
            ],
        ),
    },
    {
        "id": "07-clockwork-astrolabe",
        "slug": "clockwork-astrolabe",
        "title": "Clockwork Astrolabe",
        "category": "print",
        "category_label": "Monospace Print",
        "price_personal": 16,
        "price_commercial": 42,
        "price_extended": 110,
        "tags": ["clockwork", "astronomy", "brass", "instrument"],
        "description": "Precision celestial dial with interlocking gears and meridian arcs.",
        "art": frame_art(
            "CLOCKWORK ASTROLABE  //  CALIBRATED",
            [
                "                              ╭───╮                                 ",
                "                              │ ◎ │                                 ",
                "                          ╭───┴───┴───╮                             ",
                "                      ╭───╯  ✦  │  ✦  ╰───╮                         ",
                "                    ╭─╯   ╭─────┼─────╮   ╰─╮                       ",
                "                   ╱    ╭─╯  ╲  │  ╱  ╰─╮    ╲                      ",
                "                  │    ╱    ╭───┴───╮    ╲    │                     ",
                "                  │───┼────│   ◉   │────┼───│                      ",
                "                  │    ╲    ╰───┬───╯    ╱    │                     ",
                "                   ╲    ╰─╮  ╱  │  ╲  ╭─╯    ╱                      ",
                "                    ╰─╮   ╰─────┼─────╯   ╭─╯                       ",
                "                      ╰───╮  ✧  │  ✧  ╭───╯                         ",
                "                  ┌──┐    ╰───────────╯    ┌──┐                     ",
                "                ──┤◎ ├───┐             ┌───┤ ◎├──                   ",
                "                  └──┘   └─────────────┘   └──┘                     ",
                "                      [ XII · III · VI · IX ]                       ",
            ],
        ),
    },
    {
        "id": "08-alpine-switchback",
        "slug": "alpine-switchback",
        "title": "Alpine Switchback",
        "category": "print",
        "category_label": "Monospace Print",
        "price_personal": 14,
        "price_commercial": 38,
        "price_extended": 95,
        "tags": ["mountain", "landscape", "trail", "nature"],
        "description": "Jagged ridge line with timberline pines and a winding switchback ascent.",
        "art": frame_art(
            "ALPINE SWITCHBACK  //  ELEV 3120M",
            [
                "                                ╱╲                                  ",
                "                ╱╲             ╱▓▓╲           ╱╲                    ",
                "               ╱▓▓╲     ╱╲    ╱▓▓▓▓╲         ╱▓▓╲                   ",
                "              ╱▓▓▓▓╲   ╱▓▓╲  ╱▓▓▓▓▓▓╲  ╱╲   ╱▓▓▓▓╲                  ",
                "             ╱▓▓▓▓▓▓╲ ╱▓▓▓▓╲╱▓▓▓▓▓▓▓▓╲╱▓▓╲ ╱▓▓▓▓▓▓╲                 ",
                "      ▲     ╱░░░░░░░░╲░░░░░░╲░░░░░░░░░╲░░░╲╱░░░░░░░╲     ▲          ",
                "     ▲▲▲   ╱          ╲      ╲         ╲   ╲        ╲   ▲▲▲         ",
                "    ▲▲▲▲▲              ╲──────╲         ╲───╲          ▲▲▲▲▲        ",
                "      │                ╱       ╲────────────╯            │          ",
                "                      ╱                                             ",
                "         ▲           ╰────────────────────╮       ▲                 ",
                "        ▲▲▲                               │      ▲▲▲                ",
                "       ▲▲▲▲▲         ╭────────────────────╯     ▲▲▲▲▲               ",
                "         │           │                            │                 ",
                "  ───────────────────┴────────────────────────────────────────────  ",
                "   ░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░   ",
            ],
        ),
    },
    {
        "id": "09-quantum-lattice",
        "slug": "quantum-lattice",
        "title": "Quantum Lattice",
        "category": "print",
        "category_label": "Monospace Print",
        "price_personal": 15,
        "price_commercial": 40,
        "price_extended": 100,
        "tags": ["isometric", "math", "lattice", "abstract"],
        "description": "Isometric 3D node matrix illustrating coupled lattice states.",
        "art": frame_art(
            "QUANTUM LATTICE  //  STATE VECTOR",
            [
                "                         ◉───────────────◉                          ",
                "                        ╱│              ╱│                          ",
                "                       ╱ │             ╱ │                          ",
                "                      ◉───────────────◉  │                          ",
                "                      │  │     ◇      │  │                          ",
                "               ◉──────┼────────◉──────┼──◉──────◉                   ",
                "              ╱│      │ ╱     ╱│      │ ╱      ╱│                   ",
                "             ╱ │      ◉──────╱─┼──────◉       ╱ │                   ",
                "            ◉───────────────◉  │      │      ◉  │                   ",
                "            │  │      │     │  │  ◈   │      │  │                   ",
                "            │  ◉──────┼─────┼──◉──────┼──────┼──◉                   ",
                "            │ ╱       │     │ ╱       │      │ ╱                    ",
                "            │╱        │     │╱        │      │╱                     ",
                "            ◉───────────────◉─────────┼──────◉                      ",
                "                      │    ╱          │ ╱                           ",
                "                      ◉───────────────◉                             ",
            ],
        ),
    },
    {
        "id": "10-midnight-locomotive",
        "slug": "midnight-locomotive",
        "title": "Midnight Locomotive",
        "category": "print",
        "category_label": "Monospace Print",
        "price_personal": 16,
        "price_commercial": 42,
        "price_extended": 110,
        "tags": ["train", "night", "bridge", "vintage"],
        "description": "Steam express crossing a steel trestle viaduct under a crescent moon.",
        "art": frame_art(
            "MIDNIGHT LOCOMOTIVE  //  00:42",
            [
                "     ☾          .        ░░▒▒▓▓▓▒▒░░       .              ✦         ",
                "                     ░░▒▒▓▓▓▒▒░░                                    ",
                "                  ░░▒▒▓▓▒▒░                                         ",
                "                 ╭─╮                                                ",
                "                 │ │   ┌───────────┐   ┌──────────────┐             ",
                "          ╭──────┴─┴───┴───────────┴───┴──────────────┴───╮         ",
                "         ╱▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓│  [▓▓]  [▓▓]  [▓▓]  │         ",
                "        ╞════════════════════════════╧════════════════════╡         ",
                "          (◎)─(◎)───(◎)─(◎)           (◎)─(◎)      (◎)─(◎)          ",
                "  ═══════╧════════════════════════════════════════════════╧═══════  ",
                "   │ ╲ ╱ │   │ ╲ ╱ │   │ ╲ ╱ │   │ ╲ ╱ │   │ ╲ ╱ │   │ ╲ ╱ │   │    ",
                "   │  X  │   │  X  │   │  X  │   │  X  │   │  X  │   │  X  │   │    ",
                "   │ ╱ ╲ │   │ ╱ ╲ │   │ ╱ ╲ │   │ ╱ ╲ │   │ ╱ ╲ │   │ ╱ ╲ │   │    ",
                "  ═╧═════╧═══╧═════╧═══╧═════╧═══╧═════╧═══╧═════╧═══╧═════╧═══╧══  ",
                "   ≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈≈   ",
            ],
        ),
    },
    {
        "id": "11-pack-cli-banners",
        "slug": "pack-cli-banners",
        "title": "CLI Banner & Header Pack",
        "category": "pack",
        "category_label": "Themed Digital Pack",
        "price_personal": 22,
        "price_commercial": 58,
        "price_extended": 145,
        "tags": ["pack", "cli", "banners", "badges"],
        "description": "12 modular terminal headers, status badges, and double-line section dividers.",
        "art": frame_art(
            "PACK 01  //  CLI BANNERS & STATUS BADGES",
            [
                "  ┌──────────────────────────────────────────────────────────────────────┐  ",
                "  │ ▓▓▓▓  SYSTEM READY  //  BUILD 4.2.0  //  [ PASS ]  [ 80-COL UTF-8 ]  │  ",
                "  └──────────────────────────────────────────────────────────────────────┘  ",
                "                                                                            ",
                "  ╔═══════════════════════════╗  ╭─────────────────────────╮  ┌──────────┐  ",
                "  ║ ◆ DEPLOYMENT: PRODUCTION  ║  │ ◉ LATENCY: 12ms         │  │ ✓ 100%   │  ",
                "  ╚═══════════════════════════╝  ╰─────────────────────────╯  └──────────┘  ",
                "                                                                            ",
                "  ═══════════╡ SECTION 01: TELEMETRY ╞════════════════════════════════════  ",
                "  ───────────┤ CPU [██████████░░] 82%  │  MEM [██████░░░░░░] 51% ├────────  ",
                "                                                                            ",
                "  ▶ INCLUDED: 12 Banner Templates · 8 Progress Bars · 16 Status Pills       ",
            ],
        ),
    },
    {
        "id": "12-pack-ui-wireframes",
        "slug": "pack-ui-wireframes",
        "title": "TUI Wireframe Kit",
        "category": "pack",
        "category_label": "Themed Digital Pack",
        "price_personal": 24,
        "price_commercial": 64,
        "price_extended": 160,
        "tags": ["pack", "tui", "wireframe", "dashboard"],
        "description": "Split-pane terminal UI layouts, modals, tables, and navigation rails.",
        "art": frame_art(
            "PACK 02  //  TUI WIREFRAME KIT",
            [
                "  ┌──────────────┬──────────────────────────────────────────────────────┐  ",
                "  │ NAVIGATION   │ WORKSPACE  /  OVERVIEW                               │  ",
                "  ├──────────────┼──────────────────────────────────────────────────────┤  ",
                "  │ ▸ Dashboard  │ ┌────────────────────┐  ┌──────────────────────────┐ │  ",
                "  │   Catalog    │ │ ACTIVE NODES       │  │ THROUGHPUT (REQ/S)       │ │  ",
                "  │   Exports    │ │ ● node-01   99.9%  │  │ ▁▂▃▅▆█▇▆▅▆▇██▆▅▃▂▁▂▃▅▆█  │ │  ",
                "  │   Settings   │ │ ● node-02   98.4%  │  │ Peak: 1,420  Avg: 940    │ │  ",
                "  │              │ └────────────────────┘  └──────────────────────────┘ │  ",
                "  │ [?] Help     │ ┌──────────────────────────────────────────────────┐ │  ",
                "  │ [Q] Quit     │ │ [Confirm]   [Cancel]              ESC to dismiss │ │  ",
                "  └──────────────┴──────────────────────────────────────────────────────┘  ",
                "  ▶ INCLUDED: 8 App Shells · 10 Modal Dialogs · 6 Sparkline Widgets         ",
            ],
        ),
    },
    {
        "id": "13-pack-dungeon-tiles",
        "slug": "pack-dungeon-tiles",
        "title": "Roguelike Dungeon Tileset",
        "category": "pack",
        "category_label": "Themed Digital Pack",
        "price_personal": 20,
        "price_commercial": 54,
        "price_extended": 135,
        "tags": ["pack", "roguelike", "games", "tileset"],
        "description": "Box-drawn chambers, corridors, secret doors, torches, and chest sprites.",
        "art": frame_art(
            "PACK 03  //  ROGUELIKE DUNGEON TILESET",
            [
                "  ┌─────────┐        ┌───────────────┐        ┌──────────────────────┐  ",
                "  │ · · · · │        │ · ✦ · · · ✦ · │        │ · · · · · · · · · ·  │  ",
                "  │ · [Ω] · ├────────┤ · · ┌───┐ · · ├────────┤ ·  @  · · ·  D  · · ·  │  ",
                "  │ · · · · │        │ · · │ $ │ · · │        │ · · · · · · · · · ·  │  ",
                "  └────┬────┘        │ · · └───┘ · · │        └──────────┬───────────┘  ",
                "       │             └───────────────┘                   │              ",
                "       │   LEGEND:  @ Hero  D Dragon  $ Chest  ✦ Torch   │              ",
                "       └─────────────────────────────────────────────────┘              ",
                "                                                                        ",
                "  WALLS: ╔═╗║╚╝  ┌─┐│└┘  DOORS: ┼ ╪ ╬  STAIRS: > <  TRAPS: ^ * ~        ",
                "  ▶ INCLUDED: 24 Modular Rooms · 40 Item Glyphs · 6 Biome Palettes        ",
            ],
        ),
    },
    {
        "id": "14-pack-celestial-glyphs",
        "slug": "pack-celestial-glyphs",
        "title": "Celestial & Astrological Glyphs",
        "category": "pack",
        "category_label": "Themed Digital Pack",
        "price_personal": 22,
        "price_commercial": 58,
        "price_extended": 145,
        "tags": ["pack", "celestial", "moon", "constellation"],
        "description": "Lunar cycle sequences, star medallions, and constellation chart frames.",
        "art": frame_art(
            "PACK 04  //  CELESTIAL & LUNAR GLYPHS",
            [
                "      ○        ◔        ◐        ◕        ●        ◕        ◐        ◔  ",
                "     NEW     WAXING   FIRST    GIBBOUS   FULL    WANING   LAST    CRES  ",
                "                                                                        ",
                "          ✦───✧               ╭─────╮               ✧───★               ",
                "         ╱     ╲              │ ☾ ☀ │              ╱     ╲              ",
                "        ★       ✦             ╰──┬──╯             ✦       ✧             ",
                "         ╲     ╱                 │                 ╲     ╱              ",
                "          ✧───★            ──────┼──────            ★───✦               ",
                "                                 │                                      ",
                "  COMPASS:  N ▲  E ▶  S ▼  W ◀   │   ORBITAL: ◉ ◎ ○ ·  ✦ ✧ ★ ☆          ",
                "  ▶ INCLUDED: 8 Lunar Phases · 12 Star Medallions · 4 Sky Chart Borders   ",
            ],
        ),
    },
    {
        "id": "15-pack-botanical-borders",
        "slug": "pack-botanical-borders",
        "title": "Botanical Frame & Border Pack",
        "category": "pack",
        "category_label": "Themed Digital Pack",
        "price_personal": 20,
        "price_commercial": 54,
        "price_extended": 135,
        "tags": ["pack", "botanical", "borders", "ornament"],
        "description": "Ornate corner flourishes, vine dividers, and editorial monograph frames.",
        "art": frame_art(
            "PACK 05  //  BOTANICAL FRAMES & BORDERS",
            [
                "  ╭─✿──────────────────────────────────────────────────────────────✿─╮  ",
                "  │ ╲                                                              ╱ │  ",
                "  │  ╰─✦   E D I T O R I A L   M O N O G R A P H   F R A M E S   ✦─╯  │  ",
                "  │ ╱                                                              ╲ │  ",
                "  ╰─✿──────────────────────────────────────────────────────────────✿─╯  ",
                "                                                                        ",
                "  DIVIDERS:                                                             ",
                "  ═══════ ✦ ✿ ✦ ═══════          ────────── ❧ ──────────                ",
                "  ────── ❖ · ❖ · ❖ ──────          ········· ❀ ❀ ❀ ·········            ",
                "                                                                        ",
                "  ▶ INCLUDED: 16 Corner Flourishes · 20 Vine Dividers · 10 Bookplates     ",
            ],
        ),
    },
]


def main() -> None:
    PIECES_DIR.mkdir(parents=True, exist_ok=True)
    manifest_items = []

    for item in CATALOG_DEFS:
        art = item["art"]
        lines = art.rstrip("\n").split("\n")
        rows = len(lines)
        cols = max(display_width(line) for line in lines)
        if cols > 80:
            raise ValueError(f"{item['id']} exceeds 80 columns: {cols}")

        txt_rel = f"catalog/pieces/{item['id']}.txt"
        txt_path = ROOT / txt_rel
        txt_path.write_text(art, encoding="utf-8")

        manifest_items.append(
            {
                "id": item["id"],
                "slug": item["slug"],
                "title": item["title"],
                "category": item["category"],
                "category_label": item["category_label"],
                "description": item["description"],
                "tags": item["tags"],
                "rows": rows,
                "cols": cols,
                "pricing": {
                    "personal": item["price_personal"],
                    "commercial": item["price_commercial"],
                    "extended": item["price_extended"],
                },
                "assets": {
                    "txt": txt_rel,
                    "svg": f"exports/svg/{item['id']}.svg",
                    "png": f"exports/png/{item['id']}.png",
                    "zip": f"exports/zip/{item['id']}.zip",
                },
            }
        )

    manifest = {
        "storefront": "MONOGRAPH // ASCII Art Storefront",
        "version": "1.0.0",
        "encoding": "utf-8",
        "max_columns": 80,
        "licensing_tiers": [
            {
                "id": "personal",
                "name": "Personal License",
                "anchor": "licensing.html#personal",
                "summary": "Single-seat personal prints, desktop wallpapers, and non-commercial dotfiles.",
            },
            {
                "id": "commercial",
                "name": "Commercial License",
                "anchor": "licensing.html#commercial",
                "summary": "Up to 10 seats, commercial apps, websites, editorial publications, and client work.",
            },
            {
                "id": "extended",
                "name": "Extended License",
                "anchor": "licensing.html#extended",
                "summary": "Unlimited seats, physical merchandise runs, and redistribution in templates/themes.",
            },
        ],
        "counts": {
            "total": len(manifest_items),
            "prints": sum(1 for x in manifest_items if x["category"] == "print"),
            "packs": sum(1 for x in manifest_items if x["category"] == "pack"),
        },
        "items": manifest_items,
    }

    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {len(manifest_items)} pieces and {MANIFEST_PATH}")


if __name__ == "__main__":
    main()
