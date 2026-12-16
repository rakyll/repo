"""Built-in profiles and declarative spec loading for envprobe."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class RuntimeSpec:
    name: str
    commands: tuple[str, ...]
    version_args: tuple[str, ...] = ("--version",)
    min_version: str | None = None
    required: bool = True


@dataclass(frozen=True)
class CacheTarget:
    name: str
    path: str
    warn_mb: float = 512.0


@dataclass(frozen=True)
class ProbeProfile:
    name: str
    runtimes: tuple[RuntimeSpec, ...] = ()
    writable_paths: tuple[str, ...] = (".",)
    cache_targets: tuple[CacheTarget, ...] = ()
    min_free_disk_mb: float = 256.0
    disk_path: str = "."
    extra: dict[str, Any] = field(default_factory=dict)


BROWSER_COMMANDS = (
    "google-chrome",
    "chromium",
    "chromium-browser",
    "firefox",
    "microsoft-edge",
)


BUILTIN_PROFILES: dict[str, ProbeProfile] = {
    "default": ProbeProfile(
        name="default",
        runtimes=(
            RuntimeSpec(name="python3", commands=("python3",), min_version="3.9.0", required=True),
            RuntimeSpec(name="git", commands=("git",), min_version="2.20.0", required=True),
            RuntimeSpec(name="node", commands=("node",), min_version="18.0.0", required=False),
            RuntimeSpec(name="npm", commands=("npm",), min_version="8.0.0", required=False),
            RuntimeSpec(name="browser", commands=BROWSER_COMMANDS, min_version=None, required=False),
        ),
        writable_paths=(".", "/tmp"),
        cache_targets=(
            CacheTarget(name="pycache", path="__pycache__", warn_mb=64.0),
            CacheTarget(name="node_modules", path="node_modules", warn_mb=512.0),
            CacheTarget(name="pytest_cache", path=".pytest_cache", warn_mb=128.0),
        ),
        min_free_disk_mb=256.0,
        disk_path=".",
    ),
    "ci": ProbeProfile(
        name="ci",
        runtimes=(
            RuntimeSpec(name="python3", commands=("python3",), min_version="3.10.0", required=True),
            RuntimeSpec(name="git", commands=("git",), min_version="2.25.0", required=True),
            RuntimeSpec(name="node", commands=("node",), min_version="18.0.0", required=True),
            RuntimeSpec(name="npm", commands=("npm",), min_version="9.0.0", required=True),
            RuntimeSpec(name="browser", commands=BROWSER_COMMANDS, min_version=None, required=False),
        ),
        writable_paths=(".", "/tmp"),
        cache_targets=(
            CacheTarget(name="pycache", path="__pycache__", warn_mb=32.0),
            CacheTarget(name="node_modules", path="node_modules", warn_mb=512.0),
            CacheTarget(name="npm_cache", path=".npm", warn_mb=256.0),
        ),
        min_free_disk_mb=512.0,
        disk_path=".",
    ),
    "web": ProbeProfile(
        name="web",
        runtimes=(
            RuntimeSpec(name="node", commands=("node",), min_version="18.0.0", required=True),
            RuntimeSpec(name="npm", commands=("npm",), min_version="9.0.0", required=True),
            RuntimeSpec(name="git", commands=("git",), min_version="2.20.0", required=True),
            RuntimeSpec(name="browser", commands=BROWSER_COMMANDS, min_version=None, required=True),
            RuntimeSpec(name="python3", commands=("python3",), min_version="3.9.0", required=False),
        ),
        writable_paths=(".", "/tmp"),
        cache_targets=(
            CacheTarget(name="node_modules", path="node_modules", warn_mb=512.0),
            CacheTarget(name="npm_cache", path=".npm", warn_mb=256.0),
        ),
        min_free_disk_mb=512.0,
        disk_path=".",
    ),
}


def get_builtin_profile(name: str) -> ProbeProfile:
    if name not in BUILTIN_PROFILES:
        available = ", ".join(sorted(BUILTIN_PROFILES))
        raise ValueError(f"Unknown profile '{name}'. Available: {available}")
    return BUILTIN_PROFILES[name]


def load_spec_file(spec_path: str | Path) -> ProbeProfile:
    """Load a declarative JSON spec file into a ProbeProfile."""
    path = Path(spec_path)
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Declarative spec must be a JSON object")

    name = str(raw.get("name", path.stem))
    runtimes_raw = raw.get("runtimes", [])
    if not isinstance(runtimes_raw, list):
        raise ValueError("'runtimes' must be a list")

    runtimes: list[RuntimeSpec] = []
    for item in runtimes_raw:
        if not isinstance(item, dict) or "name" not in item:
            raise ValueError("Each runtime entry must be an object with 'name'")
        cmds = item.get("commands") or [item["name"]]
        if isinstance(cmds, str):
            cmds = [cmds]
        vargs = item.get("version_args") or ["--version"]
        if isinstance(vargs, str):
            vargs = [vargs]
        runtimes.append(
            RuntimeSpec(
                name=str(item["name"]),
                commands=tuple(str(c) for c in cmds),
                version_args=tuple(str(a) for a in vargs),
                min_version=str(item["min_version"]) if item.get("min_version") is not None else None,
                required=bool(item.get("required", True)),
            )
        )

    writable_raw = raw.get("writable_paths", ["."])
    if not isinstance(writable_raw, list):
        raise ValueError("'writable_paths' must be a list")

    caches_raw = raw.get("cache_targets", [])
    if not isinstance(caches_raw, list):
        raise ValueError("'cache_targets' must be a list")

    caches: list[CacheTarget] = []
    for item in caches_raw:
        if not isinstance(item, dict) or "path" not in item:
            raise ValueError("Each cache_targets entry must be an object with 'path'")
        caches.append(
            CacheTarget(
                name=str(item.get("name", item["path"])),
                path=str(item["path"]),
                warn_mb=float(item.get("warn_mb", 512.0)),
            )
        )

    return ProbeProfile(
        name=name,
        runtimes=tuple(runtimes),
        writable_paths=tuple(str(p) for p in writable_raw),
        cache_targets=tuple(caches),
        min_free_disk_mb=float(raw.get("min_free_disk_mb", 256.0)),
        disk_path=str(raw.get("disk_path", ".")),
    )
