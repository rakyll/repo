"""End-to-end CLI unit tests for wasmbox."""

from __future__ import annotations

import contextlib
import io
import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from wasmbox.cli import main


class TestWasmboxCLI(unittest.TestCase):
    def _run_cli(self, argv: list[str]) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(argv)
        return code, stdout.getvalue(), stderr.getvalue()

    def _setup_bundle_inputs(self, root: Path, name: str = "cli-app") -> Path:
        wasm = root / "app.wasm"
        wasm.write_bytes(b"\x00asm\x01\x00\x00\x00")
        manifest = root / "manifest.json"
        manifest.write_text(
            json.dumps(
                {
                    "name": name,
                    "version": "1.0.0",
                    "module": "app.wasm",
                    "args": ["hello"],
                    "env": {"APP_ENV": "test"},
                    "mounts": [{"source": str(root), "target": "/work"}],
                }
            ),
            encoding="utf-8",
        )
        return manifest

    def test_cli_build_inspect_ps_dry_run_rm_and_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state_dir = root / "state"
            manifest = self._setup_bundle_inputs(root)

            # build
            code, out, err = self._run_cli(
                ["--state-dir", str(state_dir), "build", "-m", str(manifest), "--json"]
            )
            self.assertEqual(code, 0, err)
            built = json.loads(out)
            self.assertEqual(built["metadata"]["name"], "cli-app")

            # inspect --json
            code, out, err = self._run_cli(
                ["--state-dir", str(state_dir), "inspect", "cli-app", "--json"]
            )
            self.assertEqual(code, 0, err)
            inspected = json.loads(out)
            self.assertEqual(inspected["manifest"]["env"], {"APP_ENV": "test"})

            # ps
            code, out, err = self._run_cli(["--state-dir", str(state_dir), "ps"])
            self.assertEqual(code, 0, err)
            self.assertIn("cli-app", out)

            # run --dry-run --json (works even with empty PATH)
            with mock.patch.dict(os.environ, {"PATH": ""}):
                code, out, err = self._run_cli(
                    [
                        "--state-dir",
                        str(state_dir),
                        "run",
                        "cli-app",
                        "--runtime",
                        "wasmtime",
                        "--dry-run",
                        "--json",
                        "--",
                        "--extra",
                    ]
                )
            self.assertEqual(code, 0, err)
            plan = json.loads(out)
            self.assertEqual(plan["runtime"], "wasmtime")
            self.assertFalse(plan["runtime_available"])
            self.assertIn("--extra", plan["command"])

            # run without --dry-run fails with exit code 1 when runtime missing
            with mock.patch.dict(os.environ, {"PATH": ""}):
                code, _, err = self._run_cli(
                    ["--state-dir", str(state_dir), "run", "cli-app"]
                )
            self.assertEqual(code, 1)
            self.assertIn("No WASI runtime found", err)

            # rm
            code, out, err = self._run_cli(
                ["--state-dir", str(state_dir), "rm", "cli-app"]
            )
            self.assertEqual(code, 0, err)
            self.assertIn("Removed 'cli-app'", out)

            # inspect missing -> exit 1
            code, _, err = self._run_cli(
                ["--state-dir", str(state_dir), "inspect", "cli-app"]
            )
            self.assertEqual(code, 1)
            self.assertIn("not found", err)

    def test_cli_run_propagates_nonzero_runtime_exit_as_one(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state_dir = root / "state"
            bin_dir = root / "bin"
            bin_dir.mkdir()
            exe = bin_dir / "wasmtime"
            exe.write_text(
                "#!/bin/sh\nif [ \"$1\" = \"--version\" ]; then echo 'wasmtime 22.0.0'; exit 0; fi\nexit 42\n",
                encoding="utf-8",
            )
            exe.chmod(exe.stat().st_mode | stat.S_IXUSR)

            manifest = self._setup_bundle_inputs(root, name="fail-app")
            code, _, err = self._run_cli(
                ["--state-dir", str(state_dir), "build", "-m", str(manifest)]
            )
            self.assertEqual(code, 0, err)

            with mock.patch.dict(os.environ, {"PATH": str(bin_dir)}):
                code, _, _ = self._run_cli(
                    ["--state-dir", str(state_dir), "run", "fail-app"]
                )
            self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
