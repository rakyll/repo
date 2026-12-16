#!/usr/bin/env python3
"""Automated verification suite for the 15-piece UTF-8 catalog and SVG/PNG/ZIP exports."""

from __future__ import annotations

import json
import struct
import subprocess
import sys
import tempfile
import unicodedata
import unittest
import xml.etree.ElementTree as ET
import zipfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = ROOT / "catalog" / "manifest.json"
EXPORT_SCRIPT = ROOT / "scripts" / "export_assets.py"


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


def parse_png_chunks(data: bytes) -> list[tuple[bytes, bytes]]:
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise AssertionError("Missing PNG signature")
    pos = 8
    chunks = []
    while pos < len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        ctype = data[pos + 4 : pos + 8]
        cdata = data[pos + 8 : pos + 8 + length]
        expected_crc = struct.unpack(">I", data[pos + 8 + length : pos + 12 + length])[0]
        actual_crc = zlib.crc32(ctype + cdata) & 0xFFFFFFFF
        if actual_crc != expected_crc:
            raise AssertionError(f"PNG CRC mismatch in chunk {ctype!r}")
        chunks.append((ctype, cdata))
        pos += 12 + length
        if ctype == b"IEND":
            break
    return chunks


class TestCatalogAndExports(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        cls.items = cls.manifest["items"]

    def test_manifest_counts_and_uniqueness(self) -> None:
        self.assertEqual(len(self.items), 15)
        prints = [x for x in self.items if x["category"] == "print"]
        packs = [x for x in self.items if x["category"] == "pack"]
        self.assertEqual(len(prints), 10)
        self.assertEqual(len(packs), 5)
        self.assertEqual(self.manifest["counts"]["total"], 15)
        self.assertEqual(self.manifest["counts"]["prints"], 10)
        self.assertEqual(self.manifest["counts"]["packs"], 5)

        ids = [x["id"] for x in self.items]
        slugs = [x["slug"] for x in self.items]
        txt_files = [x["assets"]["txt"] for x in self.items]
        self.assertEqual(len(set(ids)), 15)
        self.assertEqual(len(set(slugs)), 15)
        self.assertEqual(len(set(txt_files)), 15)

    def test_manifest_licensing_and_pricing(self) -> None:
        tier_ids = [t["id"] for t in self.manifest["licensing_tiers"]]
        self.assertEqual(tier_ids, ["personal", "commercial", "extended"])
        for item in self.items:
            p = item["pricing"]
            self.assertGreater(p["personal"], 0)
            self.assertGreater(p["commercial"], p["personal"])
            self.assertGreater(p["extended"], p["commercial"])

    def test_all_pieces_valid_utf8_and_80_columns(self) -> None:
        for item in self.items:
            txt_path = ROOT / item["assets"]["txt"]
            self.assertTrue(txt_path.exists(), f"Missing {txt_path}")
            raw_bytes = txt_path.read_bytes()
            text = raw_bytes.decode("utf-8", errors="strict")
            for ch in text:
                if ch == "\n":
                    continue
                code = ord(ch)
                self.assertFalse(code < 32 or (127 <= code <= 159), f"Control char {code} in {item['id']}")

            lines = text.rstrip("\n").split("\n")
            max_cols = max(display_width(line) for line in lines)
            self.assertLessEqual(max_cols, 80, f"{item['id']} exceeds 80 columns: {max_cols}")
            self.assertEqual(len(lines), item["rows"], f"Row mismatch for {item['id']}")
            self.assertEqual(max_cols, item["cols"], f"Col mismatch for {item['id']}")

    def test_committed_svg_exports_valid_xml(self) -> None:
        for item in self.items:
            svg_path = ROOT / item["assets"]["svg"]
            self.assertTrue(svg_path.exists(), f"Missing {svg_path}")
            root = ET.fromstring(svg_path.read_text(encoding="utf-8"))
            self.assertTrue(root.tag.endswith("svg"))
            self.assertIn("viewBox", root.attrib)
            self.assertTrue(root.attrib.get("width", "").endswith("mm"))
            self.assertTrue(root.attrib.get("height", "").endswith("mm"))
            texts = [el for el in root.iter() if el.tag.endswith("text")]
            self.assertGreaterEqual(len(texts), item["rows"])

    def test_committed_png_exports_valid_300dpi(self) -> None:
        for item in self.items:
            png_path = ROOT / item["assets"]["png"]
            self.assertTrue(png_path.exists(), f"Missing {png_path}")
            chunks = dict(parse_png_chunks(png_path.read_bytes()))
            self.assertIn(b"IHDR", chunks)
            self.assertIn(b"pHYs", chunks)
            self.assertIn(b"IDAT", chunks)

            width, height, bit_depth, color_type, _, _, _ = struct.unpack(">IIBBBBB", chunks[b"IHDR"])
            self.assertGreaterEqual(width, 1200)
            self.assertGreaterEqual(height, 500)
            self.assertEqual(bit_depth, 8)
            self.assertEqual(color_type, 2)

            ppm_x, ppm_y, unit = struct.unpack(">IIB", chunks[b"pHYs"])
            self.assertEqual(ppm_x, 11811)
            self.assertEqual(ppm_y, 11811)
            self.assertEqual(unit, 1)

            decompressed = zlib.decompress(chunks[b"IDAT"])
            self.assertEqual(len(decompressed), height * (1 + width * 3))

    def test_export_script_end_to_end_temp_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_out = Path(tmpdir) / "exports"
            proc = subprocess.run(
                [sys.executable, str(EXPORT_SCRIPT), "--output-dir", str(tmp_out)],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            self.assertEqual(len(list((tmp_out / "svg").glob("*.svg"))), 15)
            self.assertEqual(len(list((tmp_out / "png").glob("*.png"))), 15)
            self.assertEqual(len(list((tmp_out / "zip").glob("*.zip"))), 15)

            sample_zip = tmp_out / "zip" / f"{self.items[0]['id']}.zip"
            with zipfile.ZipFile(sample_zip, "r") as zf:
                names = set(zf.namelist())
                self.assertIn("LICENSE.txt", names)


if __name__ == "__main__":
    unittest.main()
