"""Unit tests for pure-Python PNG and baseline JPEG decoding."""

from __future__ import annotations

from pathlib import Path
import struct
import tempfile
import unittest
import zlib

from ascii_art.image_io import ImageDecodeError, decode_image, load_image
from tests.fixtures.generate_fixtures import FIXTURE_DIR, generate_all


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


class TestImageIO(unittest.TestCase):
    def test_fixture_generation_is_deterministic(self) -> None:
        with tempfile.TemporaryDirectory() as tmp1, tempfile.TemporaryDirectory() as tmp2:
            paths1 = generate_all(Path(tmp1))
            paths2 = generate_all(Path(tmp2))
            self.assertEqual([p.name for p in paths1], [p.name for p in paths2])
            for p1, p2 in zip(paths1, paths2):
                self.assertEqual(p1.read_bytes(), p2.read_bytes(), msg=p1.name)

    def test_load_png_variants(self) -> None:
        rgb = load_image(FIXTURE_DIR / "gradient_rgb.png")
        self.assertEqual((rgb.width, rgb.height, rgb.format), (32, 16, "PNG"))
        self.assertEqual(rgb.get_pixel(0, 0), (0, 0, 255))
        self.assertEqual(rgb.get_pixel(31, 15), (255, 255, 0))

        gray = load_image(FIXTURE_DIR / "checker_gray.png")
        self.assertEqual((gray.width, gray.height, gray.format), (16, 16, "PNG"))
        self.assertEqual(gray.get_pixel(0, 0), (20, 20, 20))
        self.assertEqual(gray.get_pixel(4, 0), (235, 235, 235))

        rgba = load_image(FIXTURE_DIR / "circle_rgba.png")
        self.assertEqual((rgba.width, rgba.height, rgba.format), (24, 24, "PNG"))
        # Corner is transparent -> blended onto white (255, 255, 255)
        self.assertEqual(rgba.get_pixel(0, 0), (255, 255, 255))
        # Center is opaque dark circle
        self.assertEqual(rgba.get_pixel(12, 12), (15, 25, 40))

        indexed = load_image(FIXTURE_DIR / "palette_badge.png")
        self.assertEqual((indexed.width, indexed.height, indexed.format), (16, 16, "PNG"))
        self.assertEqual(indexed.get_pixel(0, 0), (20, 20, 20))
        self.assertEqual(indexed.get_pixel(2, 2), (255, 255, 255))
        self.assertEqual(indexed.get_pixel(6, 6), (128, 128, 128))

    def test_png_all_filter_types(self) -> None:
        # 4x5 grayscale image using filter types 0, 1, 2, 3, 4 on consecutive rows.
        expected_rows = [
            [10, 20, 30, 40],
            [15, 25, 35, 45],
            [20, 30, 40, 50],
            [25, 35, 45, 55],
            [30, 40, 50, 60],
        ]
        raw = bytearray()
        # Row 0: filter 0 (None)
        raw.append(0)
        raw.extend(expected_rows[0])
        # Row 1: filter 1 (Sub)
        raw.append(1)
        raw.extend([15, 10, 10, 10])
        # Row 2: filter 2 (Up)
        raw.append(2)
        raw.extend([5, 5, 5, 5])
        # Row 3: filter 3 (Average): x=0 -> (0+20)//2=10, diff=15; x=1 -> (25+30)//2=27, diff=8
        raw.append(3)
        raw.extend([
            (25 - ((0 + 20) // 2)) & 0xFF,
            (35 - ((25 + 30) // 2)) & 0xFF,
            (45 - ((35 + 40) // 2)) & 0xFF,
            (55 - ((45 + 50) // 2)) & 0xFF,
        ])
        # Row 4: filter 4 (Paeth)
        raw.append(4)
        for x in range(4):
            left = expected_rows[4][x - 1] if x > 0 else 0
            up = expected_rows[3][x]
            up_left = expected_rows[3][x - 1] if x > 0 else 0
            p = left + up - up_left
            pa, pb, pc = abs(p - left), abs(p - up), abs(p - up_left)
            pred = left if (pa <= pb and pa <= pc) else (up if pb <= pc else up_left)
            raw.append((expected_rows[4][x] - pred) & 0xFF)

        ihdr = struct.pack(">IIBBBBB", 4, 5, 8, 0, 0, 0, 0)
        png_bytes = (
            b"\x89PNG\r\n\x1a\n"
            + _png_chunk(b"IHDR", ihdr)
            + _png_chunk(b"IDAT", zlib.compress(bytes(raw)))
            + _png_chunk(b"IEND", b"")
        )
        img = decode_image(png_bytes)
        for y in range(5):
            for x in range(4):
                v = expected_rows[y][x]
                self.assertEqual(img.get_pixel(x, y), (v, v, v))

    def test_load_baseline_jpeg_variants(self) -> None:
        rgb_jpg = load_image(FIXTURE_DIR / "gradient_rgb.jpg")
        self.assertEqual((rgb_jpg.width, rgb_jpg.height, rgb_jpg.format), (32, 16, "JPEG"))
        # Top-left should be bluish, bottom-right yellowish
        tl = rgb_jpg.get_pixel(0, 0)
        br = rgb_jpg.get_pixel(31, 15)
        self.assertGreater(tl[2], tl[0])
        self.assertGreater(br[0], br[2])

        gray_jpg = load_image(FIXTURE_DIR / "stripes_gray.jpg")
        self.assertEqual((gray_jpg.width, gray_jpg.height, gray_jpg.format), (24, 16, "JPEG"))
        # Stripe 0 (x=1) is dark, stripe 1 (x=5) is bright
        self.assertLess(gray_jpg.get_pixel(1, 8)[0], 60)
        self.assertGreater(gray_jpg.get_pixel(5, 8)[0], 190)

    def test_decode_errors(self) -> None:
        with self.assertRaises(FileNotFoundError):
            load_image(FIXTURE_DIR / "does_not_exist.png")

        with self.assertRaises(ImageDecodeError):
            decode_image(b"not an image")

        # Progressive JPEG (SOF2) should raise ImageDecodeError
        sof2 = b"\xff\xd8\xff\xc2\x00\x08\x08\x00\x08\x00\x08\x01\xff\xd9"
        with self.assertRaises(ImageDecodeError):
            decode_image(sof2)


if __name__ == "__main__":
    unittest.main()
