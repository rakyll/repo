"""Pure-Python PNG and baseline JPEG image decoder."""

from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path
import struct
import zlib


class ImageDecodeError(ValueError):
    """Raised when an image cannot be decoded or uses an unsupported feature."""


@dataclass(frozen=True)
class ImageData:
    """Decoded 8-bit RGB image."""

    width: int
    height: int
    pixels: tuple[tuple[int, int, int], ...]
    format: str

    def __post_init__(self) -> None:
        if self.width <= 0 or self.height <= 0:
            raise ValueError("Image dimensions must be positive.")
        if len(self.pixels) != self.width * self.height:
            raise ValueError(
                f"Expected {self.width * self.height} pixels, got {len(self.pixels)}."
            )

    def get_pixel(self, x: int, y: int) -> tuple[int, int, int]:
        """Return the (R, G, B) tuple at (x, y)."""
        return self.pixels[y * self.width + x]


_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

# Standard JPEG zig-zag order mapping zig-zag index -> 8x8 row-major index.
_ZIGZAG_ORDER = (
    0, 1, 8, 16, 9, 2, 3, 10,
    17, 24, 32, 25, 18, 11, 4, 5,
    12, 19, 26, 33, 40, 48, 41, 34,
    27, 20, 13, 6, 7, 14, 21, 28,
    35, 42, 49, 56, 57, 50, 43, 36,
    29, 22, 15, 23, 30, 37, 44, 51,
    58, 59, 52, 45, 38, 31, 39, 46,
    53, 60, 61, 54, 47, 55, 62, 63,
)

# Precomputed IDCT cosine table: _COS_TABLE[x][u] = cos((2*x + 1) * u * pi / 16)
_COS_TABLE: tuple[tuple[float, ...], ...] = tuple(
    tuple(math.cos((2 * x + 1) * u * math.pi / 16.0) for u in range(8))
    for x in range(8)
)
_INV_SQRT2 = 1.0 / math.sqrt(2.0)


def load_image(path: str | Path) -> ImageData:
    """Load and decode a PNG or baseline JPEG image from disk."""
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"Image file not found: {file_path}")
    data = file_path.read_bytes()
    return decode_image(data)


def decode_image(data: bytes) -> ImageData:
    """Decode raw PNG or baseline JPEG bytes into an ImageData object."""
    if data.startswith(_PNG_SIGNATURE):
        return decode_png(data)
    if len(data) >= 2 and data[:2] == b"\xff\xd8":
        return decode_jpeg(data)
    raise ImageDecodeError("Unsupported image format: expected PNG or JPEG.")


def _paeth_predictor(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def _blend_alpha(value: int, alpha: int, max_val: int = 255) -> int:
    """Composite a channel value over a white background using alpha."""
    if alpha >= max_val:
        return value
    if alpha <= 0:
        return max_val
    return (value * alpha + max_val * (max_val - alpha) + max_val // 2) // max_val


def decode_png(data: bytes) -> ImageData:
    """Decode a non-interlaced PNG image into RGB ImageData."""
    if not data.startswith(_PNG_SIGNATURE):
        raise ImageDecodeError("Invalid PNG signature.")

    offset = len(_PNG_SIGNATURE)
    width = 0
    height = 0
    bit_depth = 0
    color_type = 0
    interlace = 0
    ihdr_seen = False
    iend_seen = False
    palette: list[tuple[int, int, int]] = []
    trns_data = b""
    idat_chunks: list[bytes] = []

    while offset + 8 <= len(data):
        length, chunk_type = struct.unpack(">I4s", data[offset : offset + 8])
        offset += 8
        if offset + length + 4 > len(data):
            raise ImageDecodeError("Truncated PNG chunk.")
        chunk_data = data[offset : offset + length]
        offset += length + 4  # skip chunk data and CRC

        if chunk_type == b"IHDR":
            if length != 13:
                raise ImageDecodeError("Invalid PNG IHDR chunk length.")
            width, height, bit_depth, color_type, compression, filter_method, interlace = (
                struct.unpack(">IIBBBBB", chunk_data)
            )
            if width <= 0 or height <= 0:
                raise ImageDecodeError("PNG dimensions must be positive.")
            if compression != 0 or filter_method != 0:
                raise ImageDecodeError("Unsupported PNG compression or filter method.")
            if interlace != 0:
                raise ImageDecodeError("Interlaced PNGs are not supported.")
            if bit_depth not in (8, 16):
                raise ImageDecodeError(f"Unsupported PNG bit depth: {bit_depth}.")
            if color_type not in (0, 2, 3, 4, 6):
                raise ImageDecodeError(f"Unsupported PNG color type: {color_type}.")
            if color_type == 3 and bit_depth != 8:
                raise ImageDecodeError("Indexed PNGs must use 8-bit depth.")
            ihdr_seen = True
        elif chunk_type == b"PLTE":
            if length % 3 != 0:
                raise ImageDecodeError("Invalid PNG PLTE chunk length.")
            palette = [
                (chunk_data[i], chunk_data[i + 1], chunk_data[i + 2])
                for i in range(0, length, 3)
            ]
        elif chunk_type == b"tRNS":
            trns_data = chunk_data
        elif chunk_type == b"IDAT":
            idat_chunks.append(chunk_data)
        elif chunk_type == b"IEND":
            iend_seen = True
            break

    if not ihdr_seen or not iend_seen or not idat_chunks:
        raise ImageDecodeError("Incomplete PNG file (missing IHDR, IDAT, or IEND).")

    if color_type == 3 and not palette:
        raise ImageDecodeError("Indexed PNG is missing PLTE chunk.")

    try:
        raw_scanlines = zlib.decompress(b"".join(idat_chunks))
    except zlib.error as exc:
        raise ImageDecodeError(f"Failed to decompress PNG IDAT data: {exc}") from exc

    channels_by_type = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
    channels = channels_by_type[color_type]
    bytes_per_sample = bit_depth // 8
    bpp = channels * bytes_per_sample
    stride = width * bpp
    expected_len = height * (1 + stride)
    if len(raw_scanlines) != expected_len:
        raise ImageDecodeError(
            f"Unexpected PNG decompressed size: expected {expected_len}, got {len(raw_scanlines)}."
        )

    prev_row = bytearray(stride)
    unfiltered_rows: list[bytes] = []
    pos = 0
    for _ in range(height):
        filter_type = raw_scanlines[pos]
        pos += 1
        row = bytearray(raw_scanlines[pos : pos + stride])
        pos += stride

        if filter_type == 0:
            pass
        elif filter_type == 1:
            for i in range(bpp, stride):
                row[i] = (row[i] + row[i - bpp]) & 0xFF
        elif filter_type == 2:
            for i in range(stride):
                row[i] = (row[i] + prev_row[i]) & 0xFF
        elif filter_type == 3:
            for i in range(stride):
                left = row[i - bpp] if i >= bpp else 0
                up = prev_row[i]
                row[i] = (row[i] + ((left + up) >> 1)) & 0xFF
        elif filter_type == 4:
            for i in range(stride):
                left = row[i - bpp] if i >= bpp else 0
                up = prev_row[i]
                up_left = prev_row[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + _paeth_predictor(left, up, up_left)) & 0xFF
        else:
            raise ImageDecodeError(f"Unsupported PNG filter type: {filter_type}.")

        unfiltered_rows.append(bytes(row))
        prev_row = row

    pixels: list[tuple[int, int, int]] = []
    for row in unfiltered_rows:
        for x in range(width):
            base = x * bpp
            if bit_depth == 16:
                samples = [
                    struct.unpack(">H", row[base + i * 2 : base + i * 2 + 2])[0] >> 8
                    for i in range(channels)
                ]
            else:
                samples = [row[base + i] for i in range(channels)]

            if color_type == 0:
                g = samples[0]
                pixels.append((g, g, g))
            elif color_type == 2:
                pixels.append((samples[0], samples[1], samples[2]))
            elif color_type == 3:
                idx = samples[0]
                if idx >= len(palette):
                    raise ImageDecodeError(f"PNG palette index out of range: {idx}.")
                r, g, b = palette[idx]
                if idx < len(trns_data):
                    a = trns_data[idx]
                    r = _blend_alpha(r, a)
                    g = _blend_alpha(g, a)
                    b = _blend_alpha(b, a)
                pixels.append((r, g, b))
            elif color_type == 4:
                g = _blend_alpha(samples[0], samples[1])
                pixels.append((g, g, g))
            elif color_type == 6:
                a = samples[3]
                pixels.append(
                    (
                        _blend_alpha(samples[0], a),
                        _blend_alpha(samples[1], a),
                        _blend_alpha(samples[2], a),
                    )
                )

    return ImageData(width=width, height=height, pixels=tuple(pixels), format="PNG")


class _HuffmanTable:
    """JPEG Huffman lookup table."""

    def __init__(self, counts: bytes, symbols: bytes) -> None:
        self.codes: dict[tuple[int, int], int] = {}
        self.max_len = 0
        code = 0
        idx = 0
        for bit_len in range(1, 17):
            count = counts[bit_len - 1]
            for _ in range(count):
                if idx >= len(symbols):
                    raise ImageDecodeError("Invalid JPEG Huffman table.")
                self.codes[(bit_len, code)] = symbols[idx]
                self.max_len = bit_len
                code += 1
                idx += 1
            code <<= 1


class _JPEGReader:
    """Bit-level reader for JPEG entropy-coded segments."""

    def __init__(self, data: bytes, start: int) -> None:
        self.data = data
        self.pos = start
        self.bit_buf = 0
        self.bit_count = 0
        self.eof_marker_pos: int | None = None

    def _next_byte(self) -> int:
        while self.pos < len(self.data):
            b = self.data[self.pos]
            self.pos += 1
            if b != 0xFF:
                return b
            if self.pos >= len(self.data):
                raise ImageDecodeError("Unexpected end of JPEG entropy stream.")
            marker = self.data[self.pos]
            self.pos += 1
            if marker == 0x00:
                return 0xFF
            if 0xD0 <= marker <= 0xD7:
                # Restart marker: align byte boundary and continue.
                continue
            if marker == 0xFF:
                # Fill byte
                self.pos -= 1
                continue
            # Reached EOI or another marker
            self.eof_marker_pos = self.pos - 2
            raise EOFError("End of entropy-coded segment.")
        raise ImageDecodeError("Unexpected end of JPEG data.")

    def read_bit(self) -> int:
        if self.bit_count == 0:
            self.bit_buf = self._next_byte()
            self.bit_count = 8
        self.bit_count -= 1
        return (self.bit_buf >> self.bit_count) & 1

    def read_bits(self, n: int) -> int:
        val = 0
        for _ in range(n):
            val = (val << 1) | self.read_bit()
        return val

    def decode_huffman(self, table: _HuffmanTable) -> int:
        code = 0
        for bit_len in range(1, table.max_len + 1):
            code = (code << 1) | self.read_bit()
            symbol = table.codes.get((bit_len, code))
            if symbol is not None:
                return symbol
        raise ImageDecodeError("Invalid JPEG Huffman code encountered.")

    def receive_extend(self, length: int) -> int:
        if length == 0:
            return 0
        val = self.read_bits(length)
        if val < (1 << (length - 1)):
            val -= (1 << length) - 1
        return val

    def reset_for_restart(self) -> None:
        self.bit_buf = 0
        self.bit_count = 0
        # Skip any padding 0xFF and RSTn marker if not already consumed
        if self.pos < len(self.data) and self.data[self.pos] == 0xFF:
            if self.pos + 1 < len(self.data) and 0xD0 <= self.data[self.pos + 1] <= 0xD7:
                self.pos += 2


def _idct_8x8(block: list[int]) -> list[int]:
    """Compute 2D 8x8 Inverse Discrete Cosine Transform with +128 level shift."""
    # Separable 1D IDCT on rows, then columns.
    temp = [0.0] * 64
    for y in range(8):
        row_off = y * 8
        for x in range(8):
            total = 0.0
            cos_x = _COS_TABLE[x]
            for u in range(8):
                cu = _INV_SQRT2 if u == 0 else 1.0
                total += cu * block[row_off + u] * cos_x[u]
            temp[row_off + x] = total * 0.5

    out = [0] * 64
    for x in range(8):
        for y in range(8):
            total = 0.0
            cos_y = _COS_TABLE[y]
            for v in range(8):
                cv = _INV_SQRT2 if v == 0 else 1.0
                total += cv * temp[v * 8 + x] * cos_y[v]
            val = int(round(total * 0.5 + 128.0))
            if val < 0:
                val = 0
            elif val > 255:
                val = 255
            out[y * 8 + x] = val
    return out


def _clamp_byte(val: float) -> int:
    ival = int(round(val))
    if ival < 0:
        return 0
    if ival > 255:
        return 255
    return ival


def decode_jpeg(data: bytes) -> ImageData:
    """Decode a baseline DCT (SOF0) JPEG image into RGB ImageData."""
    if len(data) < 2 or data[:2] != b"\xff\xd8":
        raise ImageDecodeError("Invalid JPEG SOI marker.")

    pos = 2
    quant_tables: dict[int, list[int]] = {}
    huffman_tables: dict[tuple[int, int], _HuffmanTable] = {}
    restart_interval = 0
    width = 0
    height = 0
    components: list[tuple[int, int, int, int]] = []  # (id, h_samp, v_samp, qt_id)
    comp_map: dict[int, tuple[int, int, int]] = {}
    sos_seen = False
    scan_comps: list[tuple[int, int, int]] = []  # (comp_id, dc_id, ac_id)
    entropy_start = 0

    while pos < len(data):
        if data[pos] != 0xFF:
            raise ImageDecodeError(f"Expected JPEG marker at offset {pos}.")
        while pos < len(data) and data[pos] == 0xFF:
            pos += 1
        if pos >= len(data):
            raise ImageDecodeError("Truncated JPEG marker.")
        marker = data[pos]
        pos += 1

        if marker == 0xD9:  # EOI
            break
        if marker == 0x00 or (0xD0 <= marker <= 0xD8):
            continue

        if pos + 2 > len(data):
            raise ImageDecodeError("Truncated JPEG segment length.")
        seg_len = struct.unpack(">H", data[pos : pos + 2])[0]
        if seg_len < 2 or pos + seg_len > len(data):
            raise ImageDecodeError("Invalid JPEG segment length.")
        seg_data = data[pos + 2 : pos + seg_len]
        pos += seg_len

        if marker == 0xDB:  # DQT
            p = 0
            while p < len(seg_data):
                info = seg_data[p]
                p += 1
                precision = info >> 4
                qt_id = info & 0x0F
                if precision == 0:
                    if p + 64 > len(seg_data):
                        raise ImageDecodeError("Truncated JPEG 8-bit DQT.")
                    table = list(seg_data[p : p + 64])
                    p += 64
                elif precision == 1:
                    if p + 128 > len(seg_data):
                        raise ImageDecodeError("Truncated JPEG 16-bit DQT.")
                    table = list(struct.unpack(">64H", seg_data[p : p + 128]))
                    p += 128
                else:
                    raise ImageDecodeError(f"Unsupported JPEG DQT precision: {precision}.")
                quant_tables[qt_id] = table
        elif marker == 0xC0:  # SOF0 (Baseline DCT)
            if len(seg_data) < 6:
                raise ImageDecodeError("Truncated JPEG SOF0 segment.")
            precision, height, width, num_comps = struct.unpack(">BHHB", seg_data[:6])
            if precision != 8:
                raise ImageDecodeError(f"Unsupported JPEG sample precision: {precision}.")
            if width <= 0 or height <= 0:
                raise ImageDecodeError("JPEG dimensions must be positive.")
            if num_comps not in (1, 3):
                raise ImageDecodeError(f"Unsupported JPEG component count: {num_comps}.")
            if len(seg_data) != 6 + 3 * num_comps:
                raise ImageDecodeError("Invalid JPEG SOF0 component table.")
            components = []
            comp_map = {}
            for i in range(num_comps):
                cid, samp, qt_id = seg_data[6 + i * 3 : 9 + i * 3]
                h_samp = samp >> 4
                v_samp = samp & 0x0F
                if h_samp == 0 or v_samp == 0:
                    raise ImageDecodeError("Invalid JPEG sampling factor.")
                components.append((cid, h_samp, v_samp, qt_id))
                comp_map[cid] = (h_samp, v_samp, qt_id)
        elif marker == 0xC2:  # SOF2 (Progressive DCT)
            raise ImageDecodeError("Progressive JPEGs (SOF2) are not supported.")
        elif 0xC1 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            raise ImageDecodeError(f"Unsupported JPEG frame type: 0xFF{marker:02X}.")
        elif marker == 0xC4:  # DHT
            p = 0
            while p < len(seg_data):
                if p + 17 > len(seg_data):
                    raise ImageDecodeError("Truncated JPEG DHT segment.")
                info = seg_data[p]
                tc = info >> 4
                th = info & 0x0F
                counts = seg_data[p + 1 : p + 17]
                p += 17
                total_syms = sum(counts)
                if p + total_syms > len(seg_data):
                    raise ImageDecodeError("Truncated JPEG DHT symbols.")
                symbols = seg_data[p : p + total_syms]
                p += total_syms
                huffman_tables[(tc, th)] = _HuffmanTable(counts, symbols)
        elif marker == 0xDD:  # DRI
            if len(seg_data) != 2:
                raise ImageDecodeError("Invalid JPEG DRI segment.")
            restart_interval = struct.unpack(">H", seg_data)[0]
        elif marker == 0xDA:  # SOS
            if not components:
                raise ImageDecodeError("JPEG SOS encountered before SOF0.")
            num_scan = seg_data[0]
            if len(seg_data) < 1 + 2 * num_scan + 3:
                raise ImageDecodeError("Truncated JPEG SOS segment.")
            scan_comps = []
            for i in range(num_scan):
                cid = seg_data[1 + i * 2]
                tables = seg_data[2 + i * 2]
                dc_id = tables >> 4
                ac_id = tables & 0x0F
                scan_comps.append((cid, dc_id, ac_id))
            sos_seen = True
            entropy_start = pos
            break

    if not sos_seen or not components:
        raise ImageDecodeError("Incomplete JPEG file (missing SOF0 or SOS).")

    max_h = max(c[1] for c in components)
    max_v = max(c[2] for c in components)
    mcu_w = max_h * 8
    mcu_h = max_v * 8
    mcus_x = (width + mcu_w - 1) // mcu_w
    mcus_y = (height + mcu_h - 1) // mcu_h

    # Allocate component planes at full MCU grid resolution
    planes: dict[int, list[int]] = {}
    plane_dims: dict[int, tuple[int, int]] = {}
    for cid, h_samp, v_samp, _ in components:
        pw = mcus_x * h_samp * 8
        ph = mcus_y * v_samp * 8
        planes[cid] = [0] * (pw * ph)
        plane_dims[cid] = (pw, ph)

    reader = _JPEGReader(data, entropy_start)
    dc_predictors = {cid: 0 for cid, _, _, _ in components}
    mcu_count = 0

    for my in range(mcus_y):
        for mx in range(mcus_x):
            if restart_interval > 0 and mcu_count > 0 and mcu_count % restart_interval == 0:
                reader.reset_for_restart()
                for cid in dc_predictors:
                    dc_predictors[cid] = 0

            for cid, dc_id, ac_id in scan_comps:
                h_samp, v_samp, qt_id = comp_map[cid]
                if qt_id not in quant_tables:
                    raise ImageDecodeError(f"Missing JPEG quantization table {qt_id}.")
                if (0, dc_id) not in huffman_tables or (1, ac_id) not in huffman_tables:
                    raise ImageDecodeError("Missing JPEG Huffman table.")
                qt = quant_tables[qt_id]
                dc_table = huffman_tables[(0, dc_id)]
                ac_table = huffman_tables[(1, ac_id)]
                pw, _ = plane_dims[cid]
                plane = planes[cid]

                for vy in range(v_samp):
                    for hx in range(h_samp):
                        coeffs = [0] * 64
                        dc_len = reader.decode_huffman(dc_table)
                        dc_diff = reader.receive_extend(dc_len)
                        dc_predictors[cid] += dc_diff
                        coeffs[0] = dc_predictors[cid] * qt[0]

                        k = 1
                        while k < 64:
                            rs = reader.decode_huffman(ac_table)
                            if rs == 0x00:
                                break
                            run = rs >> 4
                            size = rs & 0x0F
                            if rs == 0xF0:
                                k += 16
                                continue
                            k += run
                            if k >= 64:
                                raise ImageDecodeError("JPEG AC coefficient index out of range.")
                            val = reader.receive_extend(size)
                            coeffs[_ZIGZAG_ORDER[k]] = val * qt[k]
                            k += 1

                        spatial = _idct_8x8(coeffs)
                        base_x = (mx * h_samp + hx) * 8
                        base_y = (my * v_samp + vy) * 8
                        for by in range(8):
                            row_start = (base_y + by) * pw + base_x
                            s_start = by * 8
                            plane[row_start : row_start + 8] = spatial[s_start : s_start + 8]

            mcu_count += 1

    pixels: list[tuple[int, int, int]] = []
    if len(components) == 1:
        cid, h_samp, v_samp, _ = components[0]
        pw, _ = plane_dims[cid]
        y_plane = planes[cid]
        for y in range(height):
            sy = (y * v_samp) // max_v
            for x in range(width):
                sx = (x * h_samp) // max_h
                g = y_plane[sy * pw + sx]
                pixels.append((g, g, g))
    else:
        y_cid, y_h, y_v, _ = components[0]
        cb_cid, cb_h, cb_v, _ = components[1]
        cr_cid, cr_h, cr_v, _ = components[2]
        y_pw, _ = plane_dims[y_cid]
        cb_pw, _ = plane_dims[cb_cid]
        cr_pw, _ = plane_dims[cr_cid]
        y_plane = planes[y_cid]
        cb_plane = planes[cb_cid]
        cr_plane = planes[cr_cid]

        for y in range(height):
            yy = (y * y_v) // max_v
            cby = (y * cb_v) // max_v
            cry = (y * cr_v) // max_v
            for x in range(width):
                yx = (x * y_h) // max_h
                cbx = (x * cb_h) // max_h
                crx = (x * cr_h) // max_h

                y_val = y_plane[yy * y_pw + yx]
                cb_val = cb_plane[cby * cb_pw + cbx] - 128.0
                cr_val = cr_plane[cry * cr_pw + crx] - 128.0

                r = _clamp_byte(y_val + 1.402 * cr_val)
                g = _clamp_byte(y_val - 0.344136 * cb_val - 0.714136 * cr_val)
                b = _clamp_byte(y_val + 1.772 * cb_val)
                pixels.append((r, g, b))

    return ImageData(width=width, height=height, pixels=tuple(pixels), format="JPEG")
