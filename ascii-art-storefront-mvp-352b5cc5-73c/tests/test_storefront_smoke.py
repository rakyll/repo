#!/usr/bin/env python3
"""Automated link, asset, and checkout smoke tests for the static ASCII Art Storefront MVP."""

from __future__ import annotations

import functools
import http.server
import io
import json
import re
import socketserver
import struct
import threading
import unittest
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class LinkAndIdParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.hrefs: list[str] = []
        self.srcs: list[str] = []
        self.ids: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_dict = dict(attrs)
        if "id" in attr_dict and attr_dict["id"]:
            self.ids.add(attr_dict["id"])
        if "href" in attr_dict and attr_dict["href"]:
            self.hrefs.append(attr_dict["href"])
        if "src" in attr_dict and attr_dict["src"]:
            self.srcs.append(attr_dict["src"])


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        pass


class TestStorefrontSmoke(unittest.TestCase):
    server: socketserver.TCPServer
    thread: threading.Thread
    base_url: str

    @classmethod
    def setUpClass(cls) -> None:
        handler = functools.partial(QuietHandler, directory=str(ROOT))
        cls.server = socketserver.TCPServer(("127.0.0.1", 0), handler)
        port = cls.server.server_address[1]
        cls.base_url = f"http://127.0.0.1:{port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def fetch(self, rel_path: str) -> tuple[int, bytes]:
        url = f"{self.base_url}/{rel_path.lstrip('/')}"
        with urllib.request.urlopen(url, timeout=5) as resp:
            return resp.status, resp.read()

    def test_01_manifest_and_utf8_80col_pieces(self) -> None:
        status, raw = self.fetch("catalog/manifest.json")
        self.assertEqual(status, 200)
        manifest = json.loads(raw.decode("utf-8"))
        items = manifest["items"]
        self.assertEqual(len(items), 15)
        self.assertEqual(sum(1 for x in items if x["category"] == "print"), 10)
        self.assertEqual(sum(1 for x in items if x["category"] == "pack"), 5)

        for item in items:
            st, txt_bytes = self.fetch(item["assets"]["txt"])
            self.assertEqual(st, 200)
            text = txt_bytes.decode("utf-8", errors="strict")
            for line in text.rstrip("\n").split("\n"):
                self.assertLessEqual(len(line), 80, f"Line > 80 chars in {item['id']}")

    def test_02_print_ready_svg_and_png_exports(self) -> None:
        _, raw = self.fetch("catalog/manifest.json")
        items = json.loads(raw.decode("utf-8"))["items"]
        for item in items:
            st_svg, svg_bytes = self.fetch(item["assets"]["svg"])
            self.assertEqual(st_svg, 200)
            root = ET.fromstring(svg_bytes.decode("utf-8"))
            self.assertTrue(root.tag.endswith("svg"))
            texts = [el for el in root.iter() if el.tag.endswith("text")]
            self.assertGreater(len(texts), 0)

            st_png, png_bytes = self.fetch(item["assets"]["png"])
            self.assertEqual(st_png, 200)
            self.assertTrue(png_bytes.startswith(b"\x89PNG\r\n\x1a\n"))
            width = struct.unpack(">I", png_bytes[16:20])[0]
            self.assertGreater(width, 900)

    def test_03_checkout_and_download_bundles(self) -> None:
        st_js, js_bytes = self.fetch("assets/app.js")
        self.assertEqual(st_js, 200)
        js_src = js_bytes.decode("utf-8")
        self.assertIn("#checkout/", js_src)
        self.assertIn("openCheckout", js_src)
        self.assertIn("openPreview", js_src)

        _, raw = self.fetch("catalog/manifest.json")
        items = json.loads(raw.decode("utf-8"))["items"]
        for item in items:
            st_zip, zip_bytes = self.fetch(item["assets"]["zip"])
            self.assertEqual(st_zip, 200)
            self.assertGreater(len(zip_bytes), 500)
            with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
                names = set(zf.namelist())
                self.assertIn(f"{item['id']}.txt", names)
                self.assertIn(f"{item['id']}.svg", names)
                self.assertIn(f"{item['id']}.png", names)
                self.assertIn("LICENSE.txt", names)

    def test_04_storefront_html_links_and_licensing_anchors(self) -> None:
        pages: dict[str, LinkAndIdParser] = {}
        for page in ("index.html", "licensing.html"):
            st, html_bytes = self.fetch(page)
            self.assertEqual(st, 200)
            parser = LinkAndIdParser()
            parser.feed(html_bytes.decode("utf-8"))
            pages[page] = parser

            for src in parser.srcs:
                st_src, _ = self.fetch(src)
                self.assertEqual(st_src, 200, f"Broken src {src} on {page}")

            for href in parser.hrefs:
                if href.startswith(("http://", "https://", "mailto:", "javascript:")):
                    continue
                if href == "#":
                    continue
                if href.startswith("#"):
                    frag = href[1:]
                    if frag in ("prints", "packs", "checkout"):
                        continue
                    self.assertIn(frag, parser.ids, f"Missing anchor #{frag} on {page}")
                    continue

                parsed = urllib.parse.urlparse(href)
                target_file = parsed.path
                st_target, _ = self.fetch(target_file)
                self.assertEqual(st_target, 200, f"Broken href {href} on {page}")
                if parsed.fragment and target_file in pages and parsed.fragment not in ("prints", "packs"):
                    self.assertIn(parsed.fragment, pages[target_file].ids, f"Missing fragment #{parsed.fragment} in {target_file}")

        for tier in ("personal", "commercial", "extended"):
            self.assertIn(tier, pages["licensing.html"].ids)

        st_css, css_bytes = self.fetch("assets/styles.css")
        self.assertEqual(st_css, 200)
        css_text = css_bytes.decode("utf-8")
        self.assertRegex(css_text, r"width:\s*80ch\s*;")
        self.assertRegex(css_text, r"white-space:\s*pre\s*;")


if __name__ == "__main__":
    unittest.main()
