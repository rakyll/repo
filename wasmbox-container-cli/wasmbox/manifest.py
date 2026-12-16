"""JSON manifest parsing and strict validation for WasmBox."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

NAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$")
ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
ALLOWED_RUNTIMES = ("auto", "wasmtime", "wasmer")
ALLOWED_TOP_KEYS = {"name", "version", "module", "args", "env", "mounts", "limits", "runtime"}
ALLOWED_MOUNT_KEYS = {"source", "target", "readonly"}
ALLOWED_LIMIT_KEYS = {"memory_mb", "timeout_sec", "fuel"}
WASM_MAGIC = b"\x00asm"


class ManifestError(ValueError):
    """Raised when a manifest or WASM module fails validation."""


@dataclass(frozen=True)
class MountSpec:
    source: str
    target: str
    readonly: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class LimitsSpec:
    memory_mb: int | None = None
    timeout_sec: float | None = None
    fuel: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class Manifest:
    name: str
    version: str = "0.1.0"
    module: str | None = None
    args: tuple[str, ...] = ()
    env: dict[str, str] = field(default_factory=dict)
    mounts: tuple[MountSpec, ...] = ()
    limits: LimitsSpec = field(default_factory=LimitsSpec)
    runtime: str = "auto"

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "module": self.module,
            "args": list(self.args),
            "env": dict(self.env),
            "mounts": [m.to_dict() for m in self.mounts],
            "limits": self.limits.to_dict(),
            "runtime": self.runtime,
        }


def _require_non_empty_str(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ManifestError(f"Field '{field_name}' must be a non-empty string.")
    return value.strip()


def _validate_mounts(raw_mounts: Any) -> tuple[MountSpec, ...]:
    if not isinstance(raw_mounts, list):
        raise ManifestError("Field 'mounts' must be a list of mount objects.")
    mounts: list[MountSpec] = []
    seen_targets: set[str] = set()
    for idx, item in enumerate(raw_mounts):
        if not isinstance(item, dict):
            raise ManifestError(f"mounts[{idx}] must be an object.")
        unknown = set(item.keys()) - ALLOWED_MOUNT_KEYS
        if unknown:
            raise ManifestError(
                f"mounts[{idx}] has unknown keys: {', '.join(sorted(unknown))}."
            )
        source = _require_non_empty_str(item.get("source"), f"mounts[{idx}].source")
        target = _require_non_empty_str(item.get("target"), f"mounts[{idx}].target")
        if not target.startswith("/"):
            raise ManifestError(f"mounts[{idx}].target must be an absolute container path starting with '/'.")
        if target in seen_targets:
            raise ManifestError(f"Duplicate mount target: '{target}'.")
        seen_targets.add(target)
        readonly = item.get("readonly", False)
        if not isinstance(readonly, bool):
            raise ManifestError(f"mounts[{idx}].readonly must be a boolean.")
        mounts.append(MountSpec(source=source, target=target, readonly=readonly))
    return tuple(mounts)


def _validate_limits(raw_limits: Any) -> LimitsSpec:
    if not isinstance(raw_limits, dict):
        raise ManifestError("Field 'limits' must be an object.")
    unknown = set(raw_limits.keys()) - ALLOWED_LIMIT_KEYS
    if unknown:
        raise ManifestError(f"limits has unknown keys: {', '.join(sorted(unknown))}.")

    memory_mb = raw_limits.get("memory_mb")
    if memory_mb is not None:
        if isinstance(memory_mb, bool) or not isinstance(memory_mb, int) or memory_mb <= 0:
            raise ManifestError("limits.memory_mb must be a positive integer.")

    timeout_sec = raw_limits.get("timeout_sec")
    if timeout_sec is not None:
        if isinstance(timeout_sec, bool) or not isinstance(timeout_sec, (int, float)) or timeout_sec <= 0:
            raise ManifestError("limits.timeout_sec must be a positive number.")
        timeout_sec = float(timeout_sec)

    fuel = raw_limits.get("fuel")
    if fuel is not None:
        if isinstance(fuel, bool) or not isinstance(fuel, int) or fuel <= 0:
            raise ManifestError("limits.fuel must be a positive integer.")

    return LimitsSpec(memory_mb=memory_mb, timeout_sec=timeout_sec, fuel=fuel)


def validate_manifest_dict(data: Any) -> Manifest:
    """Validate a parsed JSON dict and return a normalized Manifest."""
    if not isinstance(data, dict):
        raise ManifestError("Manifest root must be a JSON object.")

    unknown = set(data.keys()) - ALLOWED_TOP_KEYS
    if unknown:
        raise ManifestError(f"Unknown manifest keys: {', '.join(sorted(unknown))}.")

    name = _require_non_empty_str(data.get("name"), "name")
    if not NAME_RE.match(name):
        raise ManifestError(
            "Field 'name' must start with alphanumeric and contain only [a-zA-Z0-9._-] (max 64 chars)."
        )

    version_raw = data.get("version", "0.1.0")
    version = _require_non_empty_str(version_raw, "version")

    module_raw = data.get("module")
    module: str | None = None
    if module_raw is not None:
        module = _require_non_empty_str(module_raw, "module")

    args_raw = data.get("args", [])
    if not isinstance(args_raw, list) or not all(isinstance(a, str) for a in args_raw):
        raise ManifestError("Field 'args' must be a list of strings.")

    env_raw = data.get("env", {})
    if not isinstance(env_raw, dict):
        raise ManifestError("Field 'env' must be an object mapping strings to strings.")
    env: dict[str, str] = {}
    for k, v in env_raw.items():
        if not isinstance(k, str) or not ENV_KEY_RE.match(k):
            raise ManifestError(f"Invalid environment variable name: {k!r}.")
        if not isinstance(v, str):
            raise ManifestError(f"Environment variable '{k}' value must be a string.")
        env[k] = v

    mounts = _validate_mounts(data.get("mounts", []))
    limits = _validate_limits(data.get("limits", {}))

    runtime = data.get("runtime", "auto")
    if not isinstance(runtime, str) or runtime not in ALLOWED_RUNTIMES:
        raise ManifestError(
            f"Field 'runtime' must be one of: {', '.join(ALLOWED_RUNTIMES)}."
        )

    return Manifest(
        name=name,
        version=version,
        module=module,
        args=tuple(args_raw),
        env=env,
        mounts=mounts,
        limits=limits,
        runtime=runtime,
    )


def load_manifest(path: Path) -> Manifest:
    """Read and validate a JSON manifest file."""
    if not path.exists() or not path.is_file():
        raise ManifestError(f"Manifest file not found: {path}")
    try:
        raw_text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ManifestError(f"Failed to read manifest '{path}': {exc}") from exc
    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ManifestError(f"Invalid JSON in manifest '{path}': {exc}") from exc
    return validate_manifest_dict(parsed)


def validate_wasm_file(path: Path) -> None:
    """Verify that a .wasm file exists, is readable, and begins with the WASM magic bytes."""
    if not path.exists() or not path.is_file():
        raise ManifestError(f"WASM module file not found: {path}")
    try:
        with path.open("rb") as fh:
            header = fh.read(4)
    except OSError as exc:
        raise ManifestError(f"Failed to read WASM module '{path}': {exc}") from exc
    if header != WASM_MAGIC:
        raise ManifestError(
            f"Invalid WASM module '{path}': missing '\\x00asm' magic header."
        )
