"""WASI runtime probing and execution adapters (reusing envprobe patterns)."""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .manifest import Manifest

VERSION_RE = re.compile(r"(\d+(?:\.\d+)+)")


class RuntimeAdapterError(RuntimeError):
    """Raised when no suitable WASI runtime is available or execution fails."""


@dataclass(frozen=True)
class RuntimeSpec:
    name: str
    commands: tuple[str, ...]
    version_args: tuple[str, ...] = ("--version",)
    min_version: str | None = None


@dataclass(frozen=True)
class RuntimeProbeResult:
    name: str
    status: str  # "pass" | "warn" | "fail"
    available: bool
    command: str | None
    path: str | None
    version: str | None
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class RunPlan:
    bundle_name: str
    runtime: str
    runtime_available: bool
    runtime_path: str | None
    runtime_version: str | None
    command: tuple[str, ...]
    dry_run: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "bundle_name": self.bundle_name,
            "runtime": self.runtime,
            "runtime_available": self.runtime_available,
            "runtime_path": self.runtime_path,
            "runtime_version": self.runtime_version,
            "command": list(self.command),
            "dry_run": self.dry_run,
        }


RUNTIME_SPECS: dict[str, RuntimeSpec] = {
    "wasmtime": RuntimeSpec(name="wasmtime", commands=("wasmtime",)),
    "wasmer": RuntimeSpec(name="wasmer", commands=("wasmer",)),
}


def parse_version(text: str) -> tuple[int, ...] | None:
    """Extract the first numeric dotted version tuple from text."""
    match = VERSION_RE.search(text)
    if not match:
        return None
    return tuple(int(part) for part in match.group(1).split("."))


def version_gte(found: tuple[int, ...], minimum: tuple[int, ...]) -> bool:
    """Compare two version tuples, padding shorter tuple with zeros."""
    length = max(len(found), len(minimum))
    f_pad = found + (0,) * (length - len(found))
    m_pad = minimum + (0,) * (length - len(minimum))
    return f_pad >= m_pad


def probe_runtime(spec: RuntimeSpec, timeout_sec: float = 5.0) -> RuntimeProbeResult:
    """Probe PATH availability and version for a single WASI runtime spec."""
    resolved_cmd: str | None = None
    resolved_path: str | None = None
    for cmd in spec.commands:
        found = shutil.which(cmd)
        if found:
            resolved_cmd = cmd
            resolved_path = found
            break

    if not resolved_path or not resolved_cmd:
        return RuntimeProbeResult(
            name=spec.name,
            status="fail",
            available=False,
            command=None,
            path=None,
            version=None,
            detail=f"not found on PATH (tried: {', '.join(spec.commands)})",
        )

    version_str: str | None = None
    version_tuple: tuple[int, ...] | None = None
    error_msg: str | None = None

    try:
        proc = subprocess.run(
            [resolved_cmd, *spec.version_args],
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            check=False,
        )
        raw_out = (proc.stdout or proc.stderr or "").strip()
        first_line = raw_out.splitlines()[0].strip() if raw_out else ""
        version_tuple = parse_version(first_line)
        if version_tuple is not None:
            version_str = ".".join(str(x) for x in version_tuple)
        elif proc.returncode != 0:
            error_msg = f"version command exited {proc.returncode}"
    except subprocess.TimeoutExpired:
        error_msg = f"version check timed out after {timeout_sec}s"
    except OSError as exc:
        error_msg = str(exc)

    if error_msg:
        return RuntimeProbeResult(
            name=spec.name,
            status="warn",
            available=True,
            command=resolved_cmd,
            path=resolved_path,
            version=None,
            detail=f"{resolved_path} ({error_msg})",
        )

    if spec.min_version:
        min_tuple = parse_version(spec.min_version)
        if min_tuple is not None and (
            version_tuple is None or not version_gte(version_tuple, min_tuple)
        ):
            return RuntimeProbeResult(
                name=spec.name,
                status="fail",
                available=True,
                command=resolved_cmd,
                path=resolved_path,
                version=version_str,
                detail=f"{version_str or 'unknown'} < min {spec.min_version} ({resolved_path})",
            )

    ver_display = version_str or "available"
    return RuntimeProbeResult(
        name=spec.name,
        status="pass",
        available=True,
        command=resolved_cmd,
        path=resolved_path,
        version=version_str,
        detail=f"{ver_display} ({resolved_path})",
    )


def select_runtime(
    preferred: str = "auto",
    allow_unavailable: bool = False,
    timeout_sec: float = 5.0,
) -> RuntimeProbeResult:
    """Probe and select a WASI runtime ('auto', 'wasmtime', or 'wasmer')."""
    if preferred == "auto":
        probed = [
            probe_runtime(RUNTIME_SPECS["wasmtime"], timeout_sec=timeout_sec),
            probe_runtime(RUNTIME_SPECS["wasmer"], timeout_sec=timeout_sec),
        ]
        for res in probed:
            if res.available and res.status != "fail":
                return res
        if allow_unavailable:
            return probed[0]
        details = "; ".join(f"{r.name}: {r.detail}" for r in probed)
        raise RuntimeAdapterError(
            f"No WASI runtime found on PATH ({details}). "
            "Install wasmtime or wasmer, or pass --dry-run to inspect the execution plan."
        )

    if preferred not in RUNTIME_SPECS:
        raise RuntimeAdapterError(f"Unsupported runtime '{preferred}'.")

    res = probe_runtime(RUNTIME_SPECS[preferred], timeout_sec=timeout_sec)
    if not res.available and not allow_unavailable:
        raise RuntimeAdapterError(
            f"Requested WASI runtime '{preferred}' is not available: {res.detail}. "
            "Install it on PATH or pass --dry-run."
        )
    return res


def build_runtime_command(
    runtime_name: str,
    wasm_path: Path,
    manifest: Manifest,
    extra_args: list[str] | None = None,
    runtime_path: str | None = None,
) -> tuple[str, ...]:
    """Build the CLI invocation for wasmtime or wasmer from a validated manifest."""
    exe = runtime_path or runtime_name
    cmd: list[str] = [exe, "run"]

    for key in sorted(manifest.env):
        cmd.extend(["--env", f"{key}={manifest.env[key]}"])

    if runtime_name == "wasmtime":
        for mount in manifest.mounts:
            cmd.extend(["--dir", f"{mount.source}::{mount.target}"])
        if manifest.limits.timeout_sec is not None:
            cmd.extend(["--wasm-timeout", f"{manifest.limits.timeout_sec}s"])
        if manifest.limits.fuel is not None:
            cmd.extend(["--fuel", str(manifest.limits.fuel)])
    elif runtime_name == "wasmer":
        for mount in manifest.mounts:
            cmd.extend(["--mapdir", f"{mount.target}:{mount.source}"])
    else:
        raise RuntimeAdapterError(f"Unsupported runtime '{runtime_name}'.")

    cmd.append(str(wasm_path))

    all_args = list(manifest.args) + (extra_args or [])
    if all_args:
        cmd.append("--")
        cmd.extend(all_args)

    return tuple(cmd)


def prepare_run_plan(
    bundle_name: str,
    wasm_path: Path,
    manifest: Manifest,
    runtime_override: str | None = None,
    extra_args: list[str] | None = None,
    dry_run: bool = False,
) -> RunPlan:
    """Resolve runtime and build an execution plan."""
    preferred = runtime_override or manifest.runtime or "auto"
    probe = select_runtime(preferred=preferred, allow_unavailable=dry_run)
    command = build_runtime_command(
        runtime_name=probe.name,
        wasm_path=wasm_path,
        manifest=manifest,
        extra_args=extra_args,
        runtime_path=probe.path,
    )
    return RunPlan(
        bundle_name=bundle_name,
        runtime=probe.name,
        runtime_available=probe.available,
        runtime_path=probe.path,
        runtime_version=probe.version,
        command=command,
        dry_run=dry_run,
    )


def execute_run_plan(plan: RunPlan, timeout_sec: float | None = None) -> int:
    """Execute a prepared RunPlan, enforcing optional subprocess timeout."""
    if plan.dry_run:
        return 0
    try:
        proc = subprocess.run(list(plan.command), timeout=timeout_sec, check=False)
        return 0 if proc.returncode == 0 else 1
    except subprocess.TimeoutExpired as exc:
        raise RuntimeAdapterError(
            f"Execution timed out after {timeout_sec}s."
        ) from exc
    except OSError as exc:
        raise RuntimeAdapterError(f"Failed to execute runtime '{plan.runtime}': {exc}") from exc
