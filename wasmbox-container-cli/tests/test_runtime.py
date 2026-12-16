"""Unit tests for WASI runtime probing and adapter command building."""

from __future__ import annotations

import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from wasmbox.manifest import validate_manifest_dict
from wasmbox.runtime import (
    RuntimeAdapterError,
    RuntimeSpec,
    build_runtime_command,
    execute_run_plan,
    parse_version,
    prepare_run_plan,
    probe_runtime,
    select_runtime,
    version_gte,
)


def _write_fake_executable(directory: Path, name: str, script_body: str) -> Path:
    exe = directory / name
    exe.write_text(script_body, encoding="utf-8")
    exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
    return exe


class TestRuntimeProbingAndAdapters(unittest.TestCase):
    def test_version_parsing_and_comparison(self) -> None:
        self.assertEqual(parse_version("wasmtime-cli 24.0.1 (abc)"), (24, 0, 1))
        self.assertIsNone(parse_version("no version here"))
        self.assertTrue(version_gte((24, 0, 1), (24, 0)))
        self.assertFalse(version_gte((23, 9), (24, 0)))

    def test_probe_runtime_missing_on_path(self) -> None:
        with mock.patch.dict(os.environ, {"PATH": ""}):
            res = probe_runtime(RuntimeSpec(name="wasmtime", commands=("wasmtime",)))
        self.assertFalse(res.available)
        self.assertEqual(res.status, "fail")

    def test_probe_runtime_and_select_from_fake_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bin_dir = Path(tmp)
            _write_fake_executable(
                bin_dir,
                "wasmtime",
                "#!/bin/sh\nif [ \"$1\" = \"--version\" ]; then echo 'wasmtime 25.0.0'; exit 0; fi\nexit 0\n",
            )
            with mock.patch.dict(os.environ, {"PATH": str(bin_dir)}):
                res = select_runtime("auto")
            self.assertTrue(res.available)
            self.assertEqual(res.name, "wasmtime")
            self.assertEqual(res.version, "25.0.0")
            self.assertEqual(res.status, "pass")

    def test_select_runtime_missing_raises_without_dry_run(self) -> None:
        with mock.patch.dict(os.environ, {"PATH": ""}):
            with self.assertRaises(RuntimeAdapterError):
                select_runtime("auto", allow_unavailable=False)
            dry_res = select_runtime("wasmer", allow_unavailable=True)
            self.assertEqual(dry_res.name, "wasmer")
            self.assertFalse(dry_res.available)

    def test_build_commands_for_wasmtime_and_wasmer(self) -> None:
        manifest = validate_manifest_dict(
            {
                "name": "worker",
                "args": ["--flag"],
                "env": {"B": "2", "A": "1"},
                "mounts": [{"source": "/host/in", "target": "/in"}],
                "limits": {"timeout_sec": 3.0, "fuel": 1000},
            }
        )
        wasm = Path("/tmp/module.wasm")

        wt_cmd = build_runtime_command("wasmtime", wasm, manifest, extra_args=["extra"])
        self.assertEqual(
            wt_cmd,
            (
                "wasmtime",
                "run",
                "--env",
                "A=1",
                "--env",
                "B=2",
                "--dir",
                "/host/in::/in",
                "--wasm-timeout",
                "3.0s",
                "--fuel",
                "1000",
                "/tmp/module.wasm",
                "--",
                "--flag",
                "extra",
            ),
        )

        wr_cmd = build_runtime_command("wasmer", wasm, manifest)
        self.assertEqual(
            wr_cmd,
            (
                "wasmer",
                "run",
                "--env",
                "A=1",
                "--env",
                "B=2",
                "--mapdir",
                "/in:/host/in",
                "/tmp/module.wasm",
                "--",
                "--flag",
            ),
        )

    def test_execute_run_plan_with_fake_runtime(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bin_dir = Path(tmp)
            _write_fake_executable(
                bin_dir,
                "wasmer",
                "#!/bin/sh\nif [ \"$1\" = \"--version\" ]; then echo 'wasmer 4.3.1'; exit 0; fi\nexit 0\n",
            )
            manifest = validate_manifest_dict({"name": "ok", "runtime": "wasmer"})
            wasm = bin_dir / "mod.wasm"
            wasm.write_bytes(b"\x00asm\x01\x00\x00\x00")
            with mock.patch.dict(os.environ, {"PATH": str(bin_dir)}):
                plan = prepare_run_plan("ok", wasm, manifest, dry_run=False)
                code = execute_run_plan(plan)
            self.assertEqual(code, 0)
            self.assertEqual(plan.runtime, "wasmer")


if __name__ == "__main__":
    unittest.main()
