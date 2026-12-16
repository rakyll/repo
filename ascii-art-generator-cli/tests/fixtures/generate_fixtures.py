"""Deterministic pure-Python PNG and baseline JPEG test fixture generator."""

from __future__ import annotations

import math
from pathlib import Path
import struct
import zlib

FIXTURE_DIR = Path(__file__).resolve().parent / "images"

# Standard JPEG zig-zag order: zigzag_idx -> row-major idx
_ZIGZAG = (
    0, 1, 8, 16, 9, 2, 3, 10,
    17, 24, 32, 25, 18, 11, 4, 5,
    12, 19, 26, 33, 40, 48, 41, 34,
    27, 20, 13, 6, 7, 14, 21, 28,
    35, 42, 49, 56, 57, 50, 43, 36,
    29, 22, 15, 23, 30, 37, 44, 51,
    58, 59, 52, 45, 38, 31, 39, 46,
    53, 60, 61, 54, 47, 55, 62, 63,
)

# Standard Annex K luminance quantization table (in zig-zag order)
_STD_LUM_QT_NATURAL = (
    16, 11, 10, 16, 24, 40, 51, 61,
    12, 12, 14, 19, 26, 58, 60, 55,
    14, 13, 16, 24, 40, 57, 69, 56,
    14, 17, 22, 29, 51, 87, 80, 62,
    18, 22, 37, 56, 68, 109, 103, 77,
    24, 35, 55, 64, 81, 104, 113, 92,
    49, 64, 78, 87, 103, 121, 120, 101,
    72, 92, 95, 98, 112, 100, 103, 99,
)
_STD_LUM_QT_ZZ = tuple(_STD_LUM_QT_NATURAL[i] for i in _ZIGZAG)

# Standard Annex K chrominance quantization table (in zig-zag order)
_STD_CHR_QT_NATURAL = (
    17, 18, 24, 47, 99, 99, 99, 99,
    18, 21, 26, 66, 99, 99, 99, 99,
    24, 26, 56, 99, 99, 99, 99, 99,
    47, 66, 99, 99, 99, 99, 99, 99,
    99, 99, 99, 99, 99, 99, 99, 99,
    99, 99, 99, 99, 99, 99, 99, 99,
    99, 99, 99, 99, 99, 99, 99, 99,
    99, 99, 99, 99, 99, 99, 99, 99,
)
_STD_CHR_QT_ZZ = tuple(_STD_CHR_QT_NATURAL[i] for i in _ZIGZAG)

# Standard Annex K Huffman tables
_DC_LUM_COUNTS = bytes([0, 1, 5, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0])
_DC_LUM_SYMS = bytes([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11])

_DC_CHR_COUNTS = bytes([0, 3, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0])
_DC_CHR_SYMS = bytes([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11])

_AC_LUM_COUNTS = bytes([0, 2, 1, 3, 3, 2, 4, 3, 5, 5, 4, 4, 0, 0, 1, 125])
_AC_LUM_SYMS = bytes([
    0x01, 0x02, 0x03, 0x00, 0x04, 0x11, 0x05, 0x12,
    0x21, 0x31, 0x41, 0x06, 0x13, 0x51, 0x61, 0x07,
    0x22, 0x71, 0x14, 0x32, 0x81, 0x91, 0xA1, 0x08,
    0x23, 0x42, 0xB1, 0xC1, 0x15, 0x52, 0xD1, 0xF0,
    0x24, 0x33, 0x62, 0x72, 0x82, 0x09, 0x0A, 0x16,
    0x17, 0x18, 0x19, 0x1A, 0x25, 0x26, 0x27, 0x28,
    0x29, 0x2A, 0x34, 0x35, 0x36, 0x37, 0x38, 0x39,
    0x3A, 0x43, 0x44, 0x45, 0x46, 0x47, 0x48, 0x49,
    0x4A, 0x53, 0x54, 0x55, 0x56, 0x57, 0x58, 0x59,
    0x5A, 0x63, 0x64, 0x65, 0x66, 0x67, 0x68, 0x69,
    0x6A, 0x73, 0x74, 0x75, 0x76, 0x77, 0x78, 0x79,
    0x7A, 0x83, 0x84, 0x85, 0x86, 0x87, 0x88, 0x89,
    0x8A, 0x92, 0x93, 0x94, 0x95, 0x96, 0x97, 0x98,
    0x99, 0x9A, 0xA2, 0xA3, 0xA4, 0xA5, 0xA6, 0xA7,
    0xA8, 0xA9, 0xAA, 0xB2, 0xB3, 0xB4, 0xB5, 0xB6,
    0xB7, 0xB8, 0xB9, 0xBA, 0xC2, 0xC3, 0xC4, 0xC5,
    0xC6, 0xC7, 0xC8, 0xC9, 0xCA, 0xD2, 0xD3, 0xD4,
    0xD5, 0xD6, 0xD7, 0xD8, 0xD9, 0xDA, 0xE1, 0xE2,
    0xE3, 0xE4, 0xE5, 0xE6, 0xE7, 0xE8, 0xE9, 0xEA,
    0xF1, 0xF2, 0xF3, 0xF4, 0xF5, 0xF6, 0xF7, 0xF8,
    0xF9, 0xFA,
])

_AC_CHR_COUNTS = bytes([0, 2, 1, 2, 4, 4, 3, 4, 7, 5, 4, 4, 0, 1, 2, 119])
_AC_CHR_SYMS = bytes([
    0x00, 0x01, 0x02, 0x03, 0x11, 0x04, 0x05, 0x21,
    0x31, 0x06, 0x12, 0x41, 0x51, 0x07, 0x61, 0x71,
    0x13, 0x22, 0x32, 0x81, 0x08, 0x14, 0x42, 0x91,
    0xA1, 0xB1, 0xC1, 0x09, 0x23, 0x33, 0x52, 0xF0,
    0x15, 0x62, 0x72, 0xD1, 0x0A, 0x16, 0x24, 0x34,
    0xE1, 0x25, 0xF1, 0x17, 0x18, 0x19, 0x1A, 0x26,
    0x27, 0x28, 0x29, 0x2A, 0x35, 0x36, 0x37, 0x38,
    0x39, 0x3A, 0x43, 0x44, 0x45, 0x46, 0x47, 0x48,
    0x49, 0x4A, 0x53, 0x54, 0x55, 0x56, 0x57, 0x58,
    0x59, 0x5A, 0x63, 0x64, 0x65, 0x66, 0x67, 0x68,
    0x69, 0x6A, 0x73, 0x74, 0x75, 0x76, 0x77, 0x78,
    0x79, 0x7A, 0x82, 0x83, 0x84, 0x85, 0x86, 0x87,
    0x88, 0x89, 0x8A, 0x92, 0x93, 0x94, 0x95, 0x96,
    0x97, 0x98, 0x99, 0x9A, 0xA2, 0xA3, 0xA4, 0xA5,
    0xA6, 0xA7, 0xA8, 0xA9, 0xAA, 0xB2, 0xB3, 0xB4,
    0xB5, 0xB6, 0xB7, 0xB8, 0xB9, 0xBA, 0xC2, 0xC3,
    0xC4, 0xC5, 0xC6, 0xC7, 0xC8, 0xC9, 0xCA, 0xD2,
    0xD3, 0xD4, 0xD5, 0xD6, 0xD7, 0xD8, 0xD9, 0xDA,
    0xE2, 0xE3, 0xE4, 0xE5, 0xE6, 0xE7, 0xE8, 0xE9,
    0xEA, 0xF2, 0xF3, 0xF4, 0xF5, 0xF6, 0xF7, 0xF8,
    0xF9, 0xFA,
])


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def encode_png(
    width: int,
    height: int,
    color_type: int,
    rows: list[bytes],
    palette: bytes | None = None,
) -> bytes:
    """Encode raw scanlines into a deterministic 8-bit PNG."""
    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    raw = b"".join(b"\x00" + row for row in rows)
    compressed = zlib.compress(raw, level=9)
    parts = [b"\x89PNG\r\n\x1a\n", _png_chunk(b"IHDR", ihdr)]
    if palette is not None:
        parts.append(_png_chunk(b"PLTE", palette))
    parts.append(_png_chunk(b"IDAT", compressed))
    parts.append(_png_chunk(b"IEND", b""))
    return b"".join(parts)


def _build_huff_enc(counts: bytes, syms: bytes) -> dict[int, tuple[int, int]]:
    table: dict[int, tuple[int, int]] = {}
    code = 0
    idx = 0
    for bit_len in range(1, 17):
        for _ in range(counts[bit_len - 1]):
            table[syms[idx]] = (code, bit_len)
            code += 1
            idx += 1
        code <<= 1
    return table


_ENC_DC_LUM = _build_huff_enc(_DC_LUM_COUNTS, _DC_LUM_SYMS)
_ENC_DC_CHR = _build_huff_enc(_DC_CHR_COUNTS, _DC_CHR_SYMS)
_ENC_AC_LUM = _build_huff_enc(_AC_LUM_COUNTS, _AC_LUM_SYMS)
_ENC_AC_CHR = _build_huff_enc(_AC_CHR_COUNTS, _AC_CHR_SYMS)


class _BitWriter:
    def __init__(self) -> None:
        self.out = bytearray()
        self.buf = 0
        self.bits = 0

    def write_bits(self, val: int, length: int) -> None:
        for i in range(length - 1, -1, -1):
            self.buf = (self.buf << 1) | ((val >> i) & 1)
            self.bits += 1
            if self.bits == 8:
                self.out.append(self.buf)
                if self.buf == 0xFF:
                    self.out.append(0x00)
                self.buf = 0
                self.bits = 0

    def flush(self) -> bytes:
        if self.bits > 0:
            self.buf = (self.buf << (8 - self.bits)) | ((1 << (8 - self.bits)) - 1)
            self.out.append(self.buf)
            if self.buf == 0xFF:
                self.out.append(0x00)
            self.buf = 0
            self.bits = 0
        return bytes(self.out)


def _fdct_8x8(block: list[float]) -> list[float]:
    inv_sqrt2 = 1.0 / math.sqrt(2.0)
    out = [0.0] * 64
    for v in range(8):
        cv = inv_sqrt2 if v == 0 else 1.0
        for u in range(8):
            cu = inv_sqrt2 if u == 0 else 1.0
            total = 0.0
            for y in range(8):
                cy = math.cos((2 * y + 1) * v * math.pi / 16.0)
                for x in range(8):
                    cx = math.cos((2 * x + 1) * u * math.pi / 16.0)
                    total += (block[y * 8 + x] - 128.0) * cx * cy
            out[v * 8 + u] = 0.25 * cu * cv * total
    return out


def _bit_category_and_val(n: int) -> tuple[int, int]:
    if n == 0:
        return (0, 0)
    abs_n = abs(n)
    cat = abs_n.bit_length()
    val = n if n > 0 else ((1 << cat) - 1 + n)
    return (cat, val)


def _encode_block(
    writer: _BitWriter,
    spatial: list[float],
    qt_zz: tuple[int, ...],
    dc_enc: dict[int, tuple[int, int]],
    ac_enc: dict[int, tuple[int, int]],
    prev_dc: int,
) -> int:
    dct = _fdct_8x8(spatial)
    zz = [int(round(dct[_ZIGZAG[i]] / qt_zz[i])) for i in range(64)]

    dc_val = zz[0]
    dc_diff = dc_val - prev_dc
    cat, bits = _bit_category_and_val(dc_diff)
    code, clen = dc_enc[cat]
    writer.write_bits(code, clen)
    if cat > 0:
        writer.write_bits(bits, cat)

    last_nz = 63
    while last_nz > 0 and zz[last_nz] == 0:
        last_nz -= 1

    if last_nz == 0:
        code, clen = ac_enc[0x00]
        writer.write_bits(code, clen)
        return dc_val

    zero_run = 0
    for k in range(1, last_nz + 1):
        if zz[k] == 0:
            zero_run += 1
            if zero_run == 16:
                code, clen = ac_enc[0xF0]
                writer.write_bits(code, clen)
                zero_run = 0
        else:
            cat, bits = _bit_category_and_val(zz[k])
            rs = (zero_run << 4) | cat
            code, clen = ac_enc[rs]
            writer.write_bits(code, clen)
            writer.write_bits(bits, cat)
            zero_run = 0

    if last_nz < 63:
        code, clen = ac_enc[0x00]
        writer.write_bits(code, clen)
    return dc_val


def _dht_segment(tc: int, th: int, counts: bytes, syms: bytes) -> bytes:
    payload = bytes([(tc << 4) | th]) + counts + syms
    return struct.pack(">BBH", 0xFF, 0xC4, len(payload) + 2) + payload


def _dqt_segment(qt_id: int, qt_zz: tuple[int, ...]) -> bytes:
    payload = bytes([qt_id]) + bytes(qt_zz)
    return struct.pack(">BBH", 0xFF, 0xDB, len(payload) + 2) + payload


def encode_baseline_jpeg(
    width: int,
    height: int,
    pixels: list[tuple[int, int, int]],
    grayscale: bool = False,
) -> bytes:
    """Encode RGB pixels into a deterministic baseline (SOF0) JPEG."""
    out = bytearray(b"\xff\xd8")
    out.extend(_dqt_segment(0, _STD_LUM_QT_ZZ))
    if not grayscale:
        out.extend(_dqt_segment(1, _STD_CHR_QT_ZZ))

    num_comps = 1 if grayscale else 3
    sof_comps = bytearray()
    sof_comps.extend(bytes([1, 0x11, 0]))
    if not grayscale:
        sof_comps.extend(bytes([2, 0x11, 1]))
        sof_comps.extend(bytes([3, 0x11, 1]))
    sof_body = struct.pack(">BHHB", 8, height, width, num_comps) + bytes(sof_comps)
    out.extend(struct.pack(">BBH", 0xFF, 0xC0, len(sof_body) + 2) + sof_body)

    out.extend(_dht_segment(0, 0, _DC_LUM_COUNTS, _DC_LUM_SYMS))
    out.extend(_dht_segment(1, 0, _AC_LUM_COUNTS, _AC_LUM_SYMS))
    if not grayscale:
        out.extend(_dht_segment(0, 1, _DC_CHR_COUNTS, _DC_CHR_SYMS))
        out.extend(_dht_segment(1, 1, _AC_CHR_COUNTS, _AC_CHR_SYMS))

    sos_comps = bytearray([1, 0x00])
    if not grayscale:
        sos_comps.extend([2, 0x11, 3, 0x11])
    sos_body = bytes([num_comps]) + bytes(sos_comps) + bytes([0, 63, 0])
    out.extend(struct.pack(">BBH", 0xFF, 0xDA, len(sos_body) + 2) + sos_body)

    writer = _BitWriter()
    mcus_x = (width + 7) // 8
    mcus_y = (height + 7) // 8
    prev_y = 0
    prev_cb = 0
    prev_cr = 0

    for my in range(mcus_y):
        for mx in range(mcus_x):
            y_blk: list[float] = []
            cb_blk: list[float] = []
            cr_blk: list[float] = []
            for by in range(8):
                sy = min(height - 1, my * 8 + by)
                for bx in range(8):
                    sx = min(width - 1, mx * 8 + bx)
                    r, g, b = pixels[sy * width + sx]
                    y_val = 0.299 * r + 0.587 * g + 0.114 * b
                    y_blk.append(y_val)
                    if not grayscale:
                        cb_blk.append(128.0 - 0.168736 * r - 0.331264 * g + 0.5 * b)
                        cr_blk.append(128.0 + 0.5 * r - 0.418688 * g - 0.081312 * b)
            prev_y = _encode_block(writer, y_blk, _STD_LUM_QT_ZZ, _ENC_DC_LUM, _ENC_AC_LUM, prev_y)
            if not grayscale:
                prev_cb = _encode_block(
                    writer, cb_blk, _STD_CHR_QT_ZZ, _ENC_DC_CHR, _ENC_AC_CHR, prev_cb
                )
                prev_cr = _encode_block(
                    writer, cr_blk, _STD_CHR_QT_ZZ, _ENC_DC_CHR, _ENC_AC_CHR, prev_cr
                )

    out.extend(writer.flush())
    out.extend(b"\xff\xd9")
    return bytes(out)


def generate_all(output_dir: Path = FIXTURE_DIR) -> list[Path]:
    """Generate all deterministic PNG and JPEG test fixtures."""
    output_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    # 1. RGB gradient PNG (32x16)
    w, h = 32, 16
    rgb_rows = []
    rgb_pixels: list[tuple[int, int, int]] = []
    for y in range(h):
        row = bytearray()
        for x in range(w):
            r = (x * 255) // (w - 1)
            g = (y * 255) // (h - 1)
            b = 255 - r
            row.extend((r, g, b))
            rgb_pixels.append((r, g, b))
        rgb_rows.append(bytes(row))
    p1 = output_dir / "gradient_rgb.png"
    p1.write_bytes(encode_png(w, h, color_type=2, rows=rgb_rows))
    written.append(p1)

    # 2. Grayscale checkerboard PNG (16x16)
    cw, ch = 16, 16
    gray_rows = []
    for y in range(ch):
        row = bytearray()
        for x in range(cw):
            dark = ((x // 4) + (y // 4)) % 2 == 0
            row.append(20 if dark else 235)
        gray_rows.append(bytes(row))
    p2 = output_dir / "checker_gray.png"
    p2.write_bytes(encode_png(cw, ch, color_type=0, rows=gray_rows))
    written.append(p2)

    # 3. RGBA circle PNG (24x24)
    aw, ah = 24, 24
    rgba_rows = []
    cx, cy, radius = (aw - 1) / 2.0, (ah - 1) / 2.0, 8.5
    for y in range(ah):
        row = bytearray()
        for x in range(aw):
            dist = math.hypot(x - cx, y - cy)
            if dist <= radius:
                row.extend((15, 25, 40, 255))
            else:
                row.extend((0, 0, 0, 0))
        rgba_rows.append(bytes(row))
    p3 = output_dir / "circle_rgba.png"
    p3.write_bytes(encode_png(aw, ah, color_type=6, rows=rgba_rows))
    written.append(p3)

    # 4. Indexed palette PNG (16x16)
    palette = bytes([
        255, 255, 255,  # 0: white
        20, 20, 20,     # 1: near-black
        128, 128, 128,  # 2: mid-gray
    ])
    idx_rows = []
    for y in range(16):
        row = bytearray()
        for x in range(16):
            if x in (0, 15) or y in (0, 15):
                row.append(1)
            elif 4 <= x <= 11 and 4 <= y <= 11:
                row.append(2)
            else:
                row.append(0)
        idx_rows.append(bytes(row))
    p4 = output_dir / "palette_badge.png"
    p4.write_bytes(encode_png(16, 16, color_type=3, rows=idx_rows, palette=palette))
    written.append(p4)

    # 5. Baseline RGB gradient JPEG (32x16)
    p5 = output_dir / "gradient_rgb.jpg"
    p5.write_bytes(encode_baseline_jpeg(w, h, rgb_pixels, grayscale=False))
    written.append(p5)

    # 6. Baseline Grayscale stripes JPEG (24x16)
    sw, sh = 24, 16
    stripe_pixels: list[tuple[int, int, int]] = []
    for y in range(sh):
        for x in range(sw):
            val = 20 if (x // 4) % 2 == 0 else 235
            stripe_pixels.append((val, val, val))
    p6 = output_dir / "stripes_gray.jpg"
    p6.write_bytes(encode_baseline_jpeg(sw, sh, stripe_pixels, grayscale=True))
    written.append(p6)

    return written


if __name__ == "__main__":
    for path in generate_all():
        print(path)
