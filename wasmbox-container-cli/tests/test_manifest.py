"""Unit tests for JSON manifest parsing and validation."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from wasmbox.manifest import (
    ManifestError,
    load_manifest,
    validate_manifest_dict,
    validate_wasm_file,
)


class TestManifestValidation(unittest.TestCase):
    def test_valid_full_manifest(self) -> None:
        manifest = validate_manifest_dict(
            {
                "name": "app-1",
                "version": "1.2.3",
                "module": "app.wasm",
                "args": ["--port", "8080"],
                "env": {"MODE": "prod"},
                "mounts": [{"source": "./data", "target": "/data", "readonly": True}],
                "limits": {"memory_mb": 128, "timeout_sec": 5.5, "fuel": 50000},
                "runtime": "wasmtime",
            }
        )
        self.assertEqual(manifest.name, "app-1")
        self.assertEqual(manifest.version, "1.2.3")
        self.assertEqual(manifest.args, ("--port", "8080"))
        self.assertEqual(manifest.env, {"MODE": "prod"})
        self.assertEqual(len(manifest.mounts), 1)
        self.assertTrue(manifest.mounts[0].readonly)
        self.assertEqual(manifest.limits.memory_mb, 128)
        self.assertEqual(manifest.limits.timeout_sec, 5.5)
        self.assertEqual(manifest.limits.fuel, 50000)
        self.assertEqual(manifest.runtime, "wasmtime")

    def test_rejects_unknown_top_level_key(self) -> None:
        with self.assertRaises(ManifestError):
            validate_manifest_dict({"name": "app", "extra": 123})

    def test_rejects_invalid_name(self) -> None:
        with self.assertRaises(ManifestError):
            validate_manifest_dict({"name": "../escape"})

    def test_rejects_invalid_env_key_and_value(self) -> None:
        with self.assertRaises(ManifestError):
            validate_manifest_dict({"name": "app", "env": {"1BAD": "x"}})
        with self.assertRaises(ManifestError):
            validate_manifest_dict({"name": "app", "env": {"GOOD": 42}})

    def test_rejects_relative_mount_target_and_duplicates(self) -> None:
        with self.assertRaises(ManifestError):
            validate_manifest_dict(
                {"name": "app", "mounts": [{"source": "./a", "target": "rel"}]}
            )
        with self.assertRaises(ManifestError):
            validate_manifest_dict(
                {
                    "name": "app",
                    "mounts": [
                        {"source": "./a", "target": "/data"},
                        {"source": "./b", "target": "/data"},
                    ],
                }
            )

    def test_rejects_invalid_limits_and_runtime(self) -> None:
        with self.assertRaises(ManifestError):
            validate_manifest_dict({"name": "app", "limits": {"memory_mb": 0}})
        with self.assertRaises(ManifestError):
            validate_manifest_dict({"name": "app", "limits": {"timeout_sec": -1}})
        with self.assertRaises(ManifestError):
            validate_manifest_dict({"name": "app", "limits": {"fuel": True}})
        with self.assertRaises(ManifestError):
            validate_manifest_dict({"name": "app", "runtime": "docker"})

    def test_load_manifest_invalid_json_and_wasm_magic(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            bad_json = tmp_path / "bad.json"
            bad_json.write_text("{not-json", encoding="utf-8")
            with self.assertRaises(ManifestError):
                load_manifest(bad_json)

            bad_wasm = tmp_path / "bad.wasm"
            bad_wasm.write_bytes(b"ELF\x00")
            with self.assertRaises(ManifestError):
                validate_wasm_file(bad_wasm)

            good_wasm = tmp_path / "good.wasm"
            good_wasm.write_bytes(b"\x00asm\x01\x00\x00\x00")
            validate_wasm_file(good_wasm)

            ok_json = tmp_path / "ok.json"
            ok_json.write_text(json.dumps({"name": "ok"}), encoding="utf-8")
            self.assertEqual(load_manifest(ok_json).name, "ok")


if __name__ == "__main__":
    unittest.main()
