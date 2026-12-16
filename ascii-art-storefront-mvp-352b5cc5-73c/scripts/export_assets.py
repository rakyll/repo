#!/usr/bin/env python3
"""Pure-Python 3.11 stdlib exporter for print-ready SVG, 300 DPI PNG, and ZIP bundles."""

from __future__ import annotations

import argparse
import html
import json
import struct
import unicodedata
import zipfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MANIFEST = ROOT / "catalog" / "manifest.json"
DEFAULT_OUT = ROOT / "exports"

# 300 DPI in pixels per meter: 300 / 0.0254 = 11811.0236 -> 11811
PPM_300_DPI = 11811

BG_COLOR = (15, 17, 21)       # #0f1115
PANEL_COLOR = (22, 26, 33)    # #161a21
BORDER_COLOR = (46, 54, 68)   # #2e3644
FG_COLOR = (232, 236, 244)    # #e8ecf4
ACCENT_COLOR = (125, 211, 252)  # #7dd3fc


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


def png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def encode_png_rgb(width: int, height: int, rgb_rows: list[bytearray]) -> bytes:
    signature = b"\x89PNG\r\n\x1a\n"
    # IHDR: width, height, bit_depth=8, color_type=2 (RGB), compression=0, filter=0, interlace=0
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    # pHYs: 11811 x 11811 px/meter, unit=1 (meter) => 300 DPI
    phys = struct.pack(">IIB", PPM_300_DPI, PPM_300_DPI, 1)

    raw = bytearray()
    for row in rgb_rows:
        raw.append(0)  # filter type 0 (None)
        raw.extend(row)
    idat = zlib.compress(bytes(raw), level=6)

    return b"".join(
        [
            signature,
            png_chunk(b"IHDR", ihdr),
            png_chunk(b"pHYs", phys),
            png_chunk(b"IDAT", idat),
            png_chunk(b"IEND", b""),
        ]
    )


def draw_rect(
    rows: list[bytearray],
    x0: int,
    y0: int,
    w: int,
    h: int,
    color: tuple[int, int, int],
) -> None:
    img_h = len(rows)
    img_w = len(rows[0]) // 3
    x1 = min(img_w, max(0, x0 + w))
    y1 = min(img_h, max(0, y0 + h))
    x0 = max(0, x0)
    y0 = max(0, y0)
    r, g, b = color
    for y in range(y0, y1):
        row = rows[y]
        for x in range(x0, x1):
            idx = x * 3
            row[idx] = r
            row[idx + 1] = g
            row[idx + 2] = b


def blend_color(c1: tuple[int, int, int], c2: tuple[int, int, int], alpha: float) -> tuple[int, int, int]:
    return (
        int(c1[0] * (1.0 - alpha) + c2[0] * alpha),
        int(c1[1] * (1.0 - alpha) + c2[1] * alpha),
        int(c1[2] * (1.0 - alpha) + c2[2] * alpha),
    )


def render_char_cell(
    rows: list[bytearray],
    cx: int,
    cy: int,
    cw: int,
    ch_h: int,
    char: str,
) -> None:
    if char == " ":
        return

    mx = cx + cw // 2
    my = cy + ch_h // 2
    t = max(2, cw // 8)

    # Block elements
    if char == "█":
        draw_rect(rows, cx, cy, cw, ch_h, FG_COLOR)
        return
    if char == "▓":
        draw_rect(rows, cx, cy, cw, ch_h, blend_color(PANEL_COLOR, FG_COLOR, 0.72))
        return
    if char == "▒":
        draw_rect(rows, cx, cy, cw, ch_h, blend_color(PANEL_COLOR, FG_COLOR, 0.45))
        return
    if char == "░":
        draw_rect(rows, cx, cy, cw, ch_h, blend_color(PANEL_COLOR, FG_COLOR, 0.22))
        return
    if char in "▁▂▃▅▆▇":
        frac = {"▁": 0.15, "▂": 0.28, "▃": 0.42, "▅": 0.65, "▆": 0.78, "▇": 0.90}[char]
        bh = max(2, int(ch_h * frac))
        draw_rect(rows, cx + 1, cy + ch_h - bh, cw - 2, bh, ACCENT_COLOR)
        return

    # Single & curved box-drawing
    if char in "─═":
        draw_rect(rows, cx, my - t // 2, cw, t, ACCENT_COLOR if char == "═" else FG_COLOR)
        if char == "═":
            draw_rect(rows, cx, my - t - 1, cw, max(1, t // 2), ACCENT_COLOR)
            draw_rect(rows, cx, my + t, cw, max(1, t // 2), ACCENT_COLOR)
        return
    if char in "│║┆":
        draw_rect(rows, mx - t // 2, cy, t, ch_h, ACCENT_COLOR if char == "║" else FG_COLOR)
        return
    if char in "┌╭╔":
        c = ACCENT_COLOR if char == "╔" else FG_COLOR
        draw_rect(rows, mx, my - t // 2, cw - (mx - cx), t, c)
        draw_rect(rows, mx - t // 2, my, t, ch_h - (my - cy), c)
        return
    if char in "┐╮╗":
        c = ACCENT_COLOR if char == "╗" else FG_COLOR
        draw_rect(rows, cx, my - t // 2, mx - cx + t // 2, t, c)
        draw_rect(rows, mx - t // 2, my, t, ch_h - (my - cy), c)
        return
    if char in "└╰╚":
        c = ACCENT_COLOR if char == "╚" else FG_COLOR
        draw_rect(rows, mx, my - t // 2, cw - (mx - cx), t, c)
        draw_rect(rows, mx - t // 2, cy, t, my - cy + t // 2, c)
        return
    if char in "┘╯╝":
        c = ACCENT_COLOR if char == "╝" else FG_COLOR
        draw_rect(rows, cx, my - t // 2, mx - cx + t // 2, t, c)
        draw_rect(rows, mx - t // 2, cy, t, my - cy + t // 2, c)
        return
    if char in "├╠╞":
        c = ACCENT_COLOR if char in "╠╞" else FG_COLOR
        draw_rect(rows, mx - t // 2, cy, t, ch_h, c)
        draw_rect(rows, mx, my - t // 2, cw - (mx - cx), t, c)
        return
    if char in "┤╣╡":
        c = ACCENT_COLOR if char in "╣╡" else FG_COLOR
        draw_rect(rows, mx - t // 2, cy, t, ch_h, c)
        draw_rect(rows, cx, my - t // 2, mx - cx + t // 2, t, c)
        return
    if char in "┬╦":
        c = ACCENT_COLOR if char == "╦" else FG_COLOR
        draw_rect(rows, cx, my - t // 2, cw, t, c)
        draw_rect(rows, mx - t // 2, my, t, ch_h - (my - cy), c)
        return
    if char in "┴╩╧╨":
        c = ACCENT_COLOR if char in "╩╧╨" else FG_COLOR
        draw_rect(rows, cx, my - t // 2, cw, t, c)
        draw_rect(rows, mx - t // 2, cy, t, my - cy + t // 2, c)
        return
    if char in "┼╬╪":
        c = ACCENT_COLOR if char in "╬╪" else FG_COLOR
        draw_rect(rows, cx, my - t // 2, cw, t, c)
        draw_rect(rows, mx - t // 2, cy, t, ch_h, c)
        return

    # Diagonals
    if char in "/╱":
        for step in range(ch_h):
            px = cx + cw - 2 - int((step / max(1, ch_h - 1)) * (cw - 4))
            draw_rect(rows, px, cy + step, t, 1, FG_COLOR)
        return
    if char in "\\╲":
        for step in range(ch_h):
            px = cx + 2 + int((step / max(1, ch_h - 1)) * (cw - 4))
            draw_rect(rows, px, cy + step, t, 1, FG_COLOR)
        return

    # Stars, circles, accents, and general glyphs: crisp geometric glyph stamp
    if char in "✦✧★☆●◉◎◈◆◇●▲△▼▽":
        r = max(3, min(cw, ch_h) // 3)
        draw_rect(rows, mx - r, my - r, r * 2, r * 2, ACCENT_COLOR)
        return
    if char in "·.°○":
        draw_rect(rows, mx - 2, my - 2, 4, 4, FG_COLOR)
        return

    # Fallback readable glyph bar for alphanumeric/punctuation
    seed = ord(char)
    bh = max(4, (ch_h * 2) // 3)
    bw = max(4, cw - 4)
    draw_rect(rows, cx + 2, cy + (ch_h - bh) // 2, bw, max(2, bh // 3), FG_COLOR)
    if seed % 2 == 0:
        draw_rect(rows, cx + 2, cy + ch_h // 2, bw, max(2, bh // 3), FG_COLOR)
    else:
        draw_rect(rows, mx - 1, cy + (ch_h - bh) // 2, 3, bh, FG_COLOR)


def build_png_bytes(lines: list[str]) -> bytes:
    cols = 80
    num_rows = max(1, len(lines))
    cell_w = 16
    cell_h = 28
    margin_x = 64
    margin_y = 64

    width = cols * cell_w + margin_x * 2  # 1408 px (>= 1200)
    height = max(560, num_rows * cell_h + margin_y * 2)  # >= 500 px

    # Initialize background buffer
    bg_row = bytearray([BG_COLOR[0], BG_COLOR[1], BG_COLOR[2]] * width)
    rows = [bytearray(bg_row) for _ in range(height)]

    # Draw subtle framed card panel
    draw_rect(rows, margin_x - 16, margin_y - 16, width - (margin_x - 16) * 2, height - (margin_y - 16) * 2, PANEL_COLOR)

    start_y = (height - num_rows * cell_h) // 2
    for r_idx, line in enumerate(lines):
        cy = start_y + r_idx * cell_h
        col_cursor = 0
        for ch in line:
            if unicodedata.combining(ch):
                continue
            w_units = 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
            if col_cursor + w_units > cols:
                break
            cx = margin_x + col_cursor * cell_w
            render_char_cell(rows, cx, cy, cell_w * w_units, cell_h, ch)
            col_cursor += w_units

    return encode_png_rgb(width, height, rows)


def build_svg_text(item: dict, lines: list[str]) -> str:
    font_size = 14
    line_height = 20
    char_width = 8.4
    pad_x = 32
    pad_y = 36
    view_w = round(80 * char_width + pad_x * 2, 2)
    view_h = round(len(lines) * line_height + pad_y * 2 + 24, 2)

    # Physical print dimensions in mm at ~96-100px/25.4mm scale (print-ready A4-ish width)
    mm_w = round(view_w * 0.264583, 2)
    mm_h = round(view_h * 0.264583, 2)

    text_elements = []
    for idx, line in enumerate(lines):
        y = pad_y + idx * line_height
        escaped = html.escape(line, quote=False)
        text_elements.append(
            f'  <text x="{pad_x}" y="{y}" xml:space="preserve">{escaped}</text>'
        )

    footer_y = view_h - 14
    title_escaped = html.escape(f"{item['title']} // {item['category_label']} // 80-COL UTF-8")
    svg_lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{mm_w}mm" height="{mm_h}mm" '
            f'viewBox="0 0 {view_w} {view_h}">'
        ),
        "  <style>",
        "    .bg { fill: #0f1115; }",
        "    .panel { fill: #161a21; stroke: #2e3644; stroke-width: 1; }",
        f'    text {{ font-family: "JetBrains Mono", "Fira Code", "SFMono-Regular", Consolas, monospace; font-size: {font_size}px; fill: #e8ecf4; }}',
        '    .meta { font-size: 10px; fill: #7dd3fc; }',
        "  </style>",
        f'  <rect class="bg" x="0" y="0" width="{view_w}" height="{view_h}" />',
        f'  <rect class="panel" x="12" y="12" width="{view_w - 24}" height="{view_h - 24}" rx="6" />',
        *text_elements,
        f'  <text class="meta" x="{pad_x}" y="{footer_y}">{title_escaped}</text>',
        "</svg>",
        "",
    ]
    return "\n".join(svg_lines)


def build_license_txt(item: dict) -> str:
    return (
        f"MONOGRAPH // ASCII Art Storefront License\n"
        f"==========================================\n\n"
        f"Piece ID:   {item['id']}\n"
        f"Title:      {item['title']}\n"
        f"Category:   {item['category_label']}\n"
        f"Dimensions: {item['cols']} columns x {item['rows']} rows (UTF-8)\n\n"
        f"Licensing Tiers:\n"
        f"- Personal (${item['pricing']['personal']}): Single-seat personal prints, wallpapers, and non-commercial dotfiles.\n"
        f"- Commercial (${item['pricing']['commercial']}): Up to 10 seats, commercial apps, websites, editorial & client work.\n"
        f"- Extended (${item['pricing']['extended']}): Unlimited seats, physical merchandise runs, and template redistribution.\n\n"
        f"Included Files:\n"
        f"- {item['id']}.txt (UTF-8 80-column source)\n"
        f"- {item['id']}.svg (Print-ready vector SVG)\n"
        f"- {item['id']}.png (Print-ready 300 DPI PNG)\n"
        f"- LICENSE.txt\n"
    )


def export_all(manifest_path: Path, out_dir: Path) -> int:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    svg_dir = out_dir / "svg"
    png_dir = out_dir / "png"
    zip_dir = out_dir / "zip"
    svg_dir.mkdir(parents=True, exist_ok=True)
    png_dir.mkdir(parents=True, exist_ok=True)
    zip_dir.mkdir(parents=True, exist_ok=True)

    count = 0
    for item in manifest["items"]:
        txt_path = ROOT / item["assets"]["txt"]
        raw_text = txt_path.read_text(encoding="utf-8")
        lines = raw_text.rstrip("\n").split("\n")

        svg_content = build_svg_text(item, lines)
        svg_path = svg_dir / f"{item['id']}.svg"
        svg_path.write_text(svg_content, encoding="utf-8")

        png_bytes = build_png_bytes(lines)
        png_path = png_dir / f"{item['id']}.png"
        png_path.write_bytes(png_bytes)

        zip_path = zip_dir / f"{item['id']}.zip"
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(f"{item['id']}.txt", raw_text.encode("utf-8"))
            zf.writestr(f"{item['id']}.svg", svg_content.encode("utf-8"))
            zf.writestr(f"{item['id']}.png", png_bytes)
            zf.writestr("LICENSE.txt", build_license_txt(item).encode("utf-8"))

        count += 1
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description="Export SVG, 300 DPI PNG, and ZIP bundles for all catalog pieces.")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST, help="Path to manifest.json")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUT, help="Output directory for svg/, png/, zip/")
    args = parser.parse_args()

    exported = export_all(args.manifest, args.output_dir)
    print(f"Exported SVG, 300 DPI PNG, and ZIP bundles for {exported} pieces to {args.output_dir}")


if __name__ == "__main__":
    main()
