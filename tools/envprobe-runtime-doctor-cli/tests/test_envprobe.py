"""Offline unit tests for envprobe."""

from __future__ import annotations

import io
import json
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from envprobe.cli import main
from envprobe.probes import (
    parse_version,
    probe_cache_target,
    probe_disk_space,
    probe_runtime,
    probe_writable_path,
    version_gte,
)
from envprobe.profiles import (
    CacheTarget,
    RuntimeSpec,
    get_builtin_profile,
    load_spec_file,
)
from envprobe.report import format_json_report, format_text_report


class TestVersionHelpers(unittest.TestCase):
    def test_parse_version_variants(self) -> None:
        self.assertEqual(parse_version("Python 3.11.2"), (3, 11, 2))
        self.assertEqual(parse_version("v20.11.0"), (20, 11, 0))
        self.assertEqual(parse_version("git version 2.39.2"), (2, 39, 2))
        self.assertIsNone(parse_version("no version here"))

    def test_version_gte_padding(self) -> None:
        self.assertTrue(version_gte((3, 11, 2), (3, 9)))
        self.assertTrue(version_gte((18, 0), (18, 0, 0)))
        self.assertFalse(version_gte((3, 8, 10), (3, 9, 0)))


class TestRuntimeProbes(unittest.TestCase):
    def test_runtime_pass(self) -> None:
        spec = RuntimeSpec(name="python3", commands=("python3",), min_version="3.9.0", required=True)
        fake_proc = SimpleNamespace(stdout="Python 3.11.2\n", stderr="", returncode=0)
        with patch("envprobe.probes.shutil.which", return_value="/usr/bin/python3"), patch(
            "envprobe.probes.subprocess.run", return_value=fake_proc
        ):
            res = probe_runtime(spec)
        self.assertEqual(res.status, "pass")
        self.assertEqual(res.data["version"], "3.11.2")

    def test_runtime_below_min_version_fails(self) -> None:
        spec = RuntimeSpec(name="node", commands=("node",), min_version="18.0.0", required=True)
        fake_proc = SimpleNamespace(stdout="v16.20.1\n", stderr="", returncode=0)
        with patch("envprobe.probes.shutil.which", return_value="/usr/bin/node"), patch(
            "envprobe.probes.subprocess.run", return_value=fake_proc
        ):
            res = probe_runtime(spec)
        self.assertEqual(res.status, "fail")
        self.assertIn("< min 18.0.0", res.detail)

    def test_missing_required_vs_optional_runtime(self) -> None:
        req_spec = RuntimeSpec(name="git", commands=("git",), required=True)
        opt_spec = RuntimeSpec(name="browser", commands=("google-chrome", "firefox"), required=False)
        with patch("envprobe.probes.shutil.which", return_value=None):
            req_res = probe_runtime(req_spec)
            opt_res = probe_runtime(opt_spec)
        self.assertEqual(req_res.status, "fail")
        self.assertEqual(opt_res.status, "warn")

    def test_fallback_command_selection(self) -> None:
        spec = RuntimeSpec(name="browser", commands=("google-chrome", "chromium", "firefox"), required=False)
        fake_proc = SimpleNamespace(stdout="Mozilla Firefox 121.0\n", stderr="", returncode=0)

        def fake_which(cmd: str) -> str | None:
            return "/usr/bin/firefox" if cmd == "firefox" else None

        with patch("envprobe.probes.shutil.which", side_effect=fake_which), patch(
            "envprobe.probes.subprocess.run", return_value=fake_proc
        ):
            res = probe_runtime(spec)
        self.assertEqual(res.status, "pass")
        self.assertEqual(res.data["command"], "firefox")
        self.assertEqual(res.data["version"], "121.0")

    def test_runtime_timeout_handled(self) -> None:
        spec = RuntimeSpec(name="npm", commands=("npm",), required=True)
        with patch("envprobe.probes.shutil.which", return_value="/usr/bin/npm"), patch(
            "envprobe.probes.subprocess.run", side_effect=subprocess.TimeoutExpired("npm", 5.0)
        ):
            res = probe_runtime(spec, timeout_sec=5.0)
        self.assertEqual(res.status, "fail")
        self.assertIn("timed out", res.detail)


class TestFilesystemAndDiskProbes(unittest.TestCase):
    def test_writable_path_checks(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            res_ok = probe_writable_path(".", base_dir=base)
            self.assertEqual(res_ok.status, "pass")

            res_missing = probe_writable_path("missing_dir", base_dir=base)
            self.assertEqual(res_missing.status, "fail")

            with patch("envprobe.probes.os.access", return_value=False):
                res_ro = probe_writable_path(".", base_dir=base)
            self.assertEqual(res_ro.status, "fail")

    def test_cache_target_bloat(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            absent = probe_cache_target(CacheTarget("pycache", "__pycache__", warn_mb=1.0), base_dir=base)
            self.assertEqual(absent.status, "pass")

            cache_dir = base / "__pycache__"
            cache_dir.mkdir()
            (cache_dir / "big.bin").write_bytes(b"x" * (2 * 1024 * 1024))  # 2 MiB
            bloated = probe_cache_target(CacheTarget("pycache", "__pycache__", warn_mb=1.0), base_dir=base)
            self.assertEqual(bloated.status, "warn")
            self.assertGreater(bloated.data["size_mb"], 1.5)

    def test_disk_space_check(self) -> None:
        mb = 1024 * 1024
        with patch("envprobe.probes.shutil.disk_usage", return_value=SimpleNamespace(total=1000 * mb, used=200 * mb, free=800 * mb)):
            ok = probe_disk_space(".", min_free_mb=256.0)
        self.assertEqual(ok.status, "pass")

        with patch("envprobe.probes.shutil.disk_usage", return_value=SimpleNamespace(total=1000 * mb, used=950 * mb, free=50 * mb)):
            low = probe_disk_space(".", min_free_mb=256.0)
        self.assertEqual(low.status, "fail")


class TestProfilesSpecsAndCLI(unittest.TestCase):
    def test_builtin_profiles_and_invalid_name(self) -> None:
        for name in ("default", "ci", "web"):
            prof = get_builtin_profile(name)
            self.assertEqual(prof.name, name)
        with self.assertRaises(ValueError):
            get_builtin_profile("nonexistent")

    def test_load_spec_file_and_invalid_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_file = Path(tmpdir) / "custom.json"
            spec_file.write_text(
                json.dumps(
                    {
                        "name": "custom-ci",
                        "runtimes": [{"name": "python3", "min_version": "3.10.0", "required": True}],
                        "writable_paths": ["."],
                        "cache_targets": [{"name": "cache", "path": ".cache", "warn_mb": 10}],
                        "min_free_disk_mb": 100,
                    }
                ),
                encoding="utf-8",
            )
            prof = load_spec_file(spec_file)
            self.assertEqual(prof.name, "custom-ci")
            self.assertEqual(len(prof.runtimes), 1)
            self.assertEqual(prof.cache_targets[0].warn_mb, 10.0)

            bad_file = Path(tmpdir) / "bad.json"
            bad_file.write_text("[1, 2, 3]", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_spec_file(bad_file)

    def test_cli_json_and_strict_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_file = Path(tmpdir) / "spec.json"
            spec_file.write_text(
                json.dumps(
                    {
                        "name": "cli-test",
                        "runtimes": [
                            {"name": "python3", "commands": ["python3"], "min_version": "3.9.0", "required": True},
                            {"name": "optional-tool", "commands": ["missing-tool"], "required": False},
                        ],
                        "writable_paths": ["."],
                        "cache_targets": [],
                        "min_free_disk_mb": 1.0,
                    }
                ),
                encoding="utf-8",
            )

            def fake_which(cmd: str) -> str | None:
                return "/usr/bin/python3" if cmd == "python3" else None

            fake_proc = SimpleNamespace(stdout="Python 3.11.2\n", stderr="", returncode=0)
            mb = 1024 * 1024
            with patch("envprobe.probes.shutil.which", side_effect=fake_which), patch(
                "envprobe.probes.subprocess.run", return_value=fake_proc
            ), patch(
                "envprobe.probes.shutil.disk_usage",
                return_value=SimpleNamespace(total=1000 * mb, used=100 * mb, free=900 * mb),
            ):
                out_normal = io.StringIO()
                with redirect_stdout(out_normal):
                    code_normal = main(["--spec", str(spec_file), "--base-dir", tmpdir, "--format", "json"])
                self.assertEqual(code_normal, 0)
                payload = json.loads(out_normal.getvalue())
                self.assertTrue(payload["ready"])
                self.assertEqual(payload["counts"]["warn"], 1)

                out_strict = io.StringIO()
                with redirect_stdout(out_strict):
                    code_strict = main(["--spec", str(spec_file), "--base-dir", tmpdir, "--format", "text", "--strict"])
                self.assertEqual(code_strict, 1)
                self.assertIn("NOT READY", out_strict.getvalue())

    def test_cli_missing_spec_returns_1(self) -> None:
        err = io.StringIO()
        with redirect_stderr(err):
            code = main(["--spec", "/nonexistent/path/spec.json"])
        self.assertEqual(code, 1)
        self.assertIn("envprobe error:", err.getvalue())

    def test_report_formatters(self) -> None:
        from envprobe.probes import ProbeResult

        results = [
            ProbeResult("runtime", "python3", "pass", "3.11.2 (/usr/bin/python3)", {}),
            ProbeResult("cache", "pycache", "warn", "65.00 MiB (limit 64.0 MiB)", {}),
        ]
        text_out = format_text_report("default", results, strict=False)
        self.assertIn("EnvProbe [default] -> READY", text_out)
        json_out = json.loads(format_json_report("default", results, strict=True))
        self.assertFalse(json_out["ready"])
        self.assertEqual(len(json_out["checks"]), 2)


if __name__ == "__main__":
    unittest.main()
