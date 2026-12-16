"""Unit tests for the curated 10-artwork ASCII gallery."""

from __future__ import annotations

import unittest

from ascii_art.gallery import (
    ARTWORKS,
    get_artwork,
    list_artworks,
    list_categories,
    render_artwork,
    render_gallery,
)


class TestGallery(unittest.TestCase):
    def test_exactly_ten_original_artworks(self) -> None:
        self.assertEqual(len(ARTWORKS), 10)
        ids = [art.id for art in ARTWORKS]
        self.assertEqual(len(set(ids)), 10)

        for art in ARTWORKS:
            self.assertTrue(art.id)
            self.assertTrue(art.title)
            self.assertTrue(art.category)
            self.assertTrue(art.description)
            self.assertGreater(art.width, 0)
            self.assertGreater(art.height, 0)
            for line in art.lines:
                self.assertTrue(
                    all(32 <= ord(c) <= 126 for c in line),
                    msg=f"Non-ASCII character in artwork {art.id}: {line!r}",
                )

    def test_lookup_and_filtering(self) -> None:
        self.assertEqual(get_artwork("rocket").id, "rocket")
        self.assertEqual(get_artwork(1).id, ARTWORKS[0].id)
        self.assertEqual(get_artwork("10").id, ARTWORKS[9].id)

        space_items = list_artworks(category="space")
        self.assertGreaterEqual(len(space_items), 2)
        self.assertTrue(all(a.category == "space" for a in space_items))
        self.assertIn("space", list_categories())

    def test_render_artwork_and_gallery(self) -> None:
        with_header = render_artwork("cat", include_header=True)
        without_header = render_artwork("cat", include_header=False)
        self.assertIn("[cat] Curious Whiskers", with_header)
        self.assertNotIn("[cat]", without_header)

        full = render_gallery()
        for art in ARTWORKS:
            self.assertIn(f"[{art.id}]", full)

    def test_gallery_errors(self) -> None:
        with self.assertRaises(KeyError):
            get_artwork("nonexistent")
        with self.assertRaises(KeyError):
            get_artwork(0)
        with self.assertRaises(KeyError):
            get_artwork(11)
        with self.assertRaises(KeyError):
            render_gallery(category="nonexistent")


if __name__ == "__main__":
    unittest.main()
