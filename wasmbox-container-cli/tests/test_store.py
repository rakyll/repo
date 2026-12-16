"""Unit tests for the local WasmBox bundle store."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from wasmbox.store import (
    StoreError,
    build_bundle,
    list_bundles,
    load_bundle,
    remove_bundles,
)


class TestBundleStore(unittest.TestCase):
    def _create_sample_project(self, root: Path, name: str = "demo") -> tuple[Path, Path]:
        wasm_path = root / "demo.wasm"
        wasm_path.write_bytes(b"\x00asm\x01\x00\x00\x00")
        manifest_path = root / "manifest.json"
        manifest_path.write_text(
            json.dumps(
                {
                    "name": name,
                    "version": "0.2.0",
                    "module": "demo.wasm",
                    "env": {"FOO": "bar"},
                }
            ),
            encoding="utf-8",
        )
        return manifest_path, wasm_path

    def test_build_inspect_ps_rm_lifecycle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state_dir = root / "state"
            manifest_path, _ = self._create_sample_project(root, name="svc-a")

            rec = build_bundle(manifest_path, state_dir=state_dir)
            self.assertEqual(rec.metadata.name, "svc-a")
            self.assertEqual(rec.metadata.size_bytes, 8)
            self.assertTrue(rec.wasm_path.is_file())

            loaded = load_bundle("svc-a", state_dir=state_dir)
            self.assertEqual(loaded.metadata.sha256, rec.metadata.sha256)

            bundles = list_bundles(state_dir=state_dir)
            self.assertEqual([b.metadata.name for b in bundles], ["svc-a"])

            removed = remove_bundles(["svc-a"], state_dir=state_dir)
            self.assertEqual(removed, ["svc-a"])
            self.assertEqual(list_bundles(state_dir=state_dir), [])

    def test_build_duplicate_requires_force(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state_dir = root / "state"
            manifest_path, _ = self._create_sample_project(root, name="dup")

            build_bundle(manifest_path, state_dir=state_dir)
            with self.assertRaises(StoreError):
                build_bundle(manifest_path, state_dir=state_dir, force=False)

            rec2 = build_bundle(manifest_path, state_dir=state_dir, force=True)
            self.assertEqual(rec2.metadata.name, "dup")

    def test_load_and_remove_missing_bundle_raise(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = Path(tmp) / "state"
            with self.assertRaises(StoreError):
                load_bundle("missing", state_dir=state_dir)
            with self.assertRaises(StoreError):
                remove_bundles(["missing"], state_dir=state_dir)


if __name__ == "__main__":
    unittest.main()
