"""Runtime, disk/cache bloat, and writable path probes."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .profiles import CacheTarget, ProbeProfile, RuntimeSpec

VERSION_RE = re.compile(r"(\d+(?:\.\d+)+)")


@dataclass(frozen=True)
class ProbeResult:
    category: str
    name: str
    status: str  # "pass" | "warn" | "fail"
    detail: str
    data: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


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


def probe_runtime(spec: RuntimeSpec, timeout_sec: float = 5.0) -> ProbeResult:
    """Probe PATH availability and version for a single runtime spec."""
    resolved_cmd: str | None = None
    resolved_path: str | None = None
    for cmd in spec.commands:
        found = shutil.which(cmd)
        if found:
            resolved_cmd = cmd
            resolved_path = found
            break

    if not resolved_path or not resolved_cmd:
        status = "fail" if spec.required else "warn"
        return ProbeResult(
            category="runtime",
            name=spec.name,
            status=status,
            detail=f"not found on PATH (tried: {', '.join(spec.commands)})",
            data={
                "available": False,
                "required": spec.required,
                "command": None,
                "path": None,
                "version": None,
                "min_version": spec.min_version,
            },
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
        status = "fail" if spec.required else "warn"
        return ProbeResult(
            category="runtime",
            name=spec.name,
            status=status,
            detail=f"{resolved_path} ({error_msg})",
            data={
                "available": True,
                "required": spec.required,
                "command": resolved_cmd,
                "path": resolved_path,
                "version": None,
                "min_version": spec.min_version,
            },
        )

    if spec.min_version:
        min_tuple = parse_version(spec.min_version)
        if min_tuple is not None:
            if version_tuple is None:
                status = "fail" if spec.required else "warn"
                return ProbeResult(
                    category="runtime",
                    name=spec.name,
                    status=status,
                    detail=f"{resolved_path} (version unknown, need >= {spec.min_version})",
                    data={
                        "available": True,
                        "required": spec.required,
                        "command": resolved_cmd,
                        "path": resolved_path,
                        "version": version_str,
                        "min_version": spec.min_version,
                    },
                )
            if not version_gte(version_tuple, min_tuple):
                status = "fail" if spec.required else "warn"
                return ProbeResult(
                    category="runtime",
                    name=spec.name,
                    status=status,
                    detail=f"{version_str} < min {spec.min_version} ({resolved_path})",
                    data={
                        "available": True,
                        "required": spec.required,
                        "command": resolved_cmd,
                        "path": resolved_path,
                        "version": version_str,
                        "min_version": spec.min_version,
                    },
                )

    ver_display = version_str or "available"
    return ProbeResult(
        category="runtime",
        name=spec.name,
        status="pass",
        detail=f"{ver_display} ({resolved_path})",
        data={
            "available": True,
            "required": spec.required,
            "command": resolved_cmd,
            "path": resolved_path,
            "version": version_str,
            "min_version": spec.min_version,
        },
    )


def probe_writable_path(path_str: str, base_dir: Path | None = None) -> ProbeResult:
    """Check whether a target path exists and is writable."""
    raw_path = Path(path_str)
    target = raw_path if raw_path.is_absolute() or base_dir is None else base_dir / raw_path

    if not target.exists():
        return ProbeResult(
            category="writable",
            name=path_str,
            status="fail",
            detail="path does not exist",
            data={"path": str(target), "exists": False, "writable": False},
        )

    writable = os.access(target, os.W_OK)
    return ProbeResult(
        category="writable",
        name=path_str,
        status="pass" if writable else "fail",
        detail="writable" if writable else "not writable",
        data={"path": str(target), "exists": True, "writable": writable},
    )


def _dir_size_bytes(path: Path) -> int:
    """Compute total size in bytes of a file or directory without following symlinks."""
    if path.is_file() or path.is_symlink():
        try:
            return path.lstat().st_size
        except OSError:
            return 0
    total = 0
    for root, _, files in os.walk(path, followlinks=False):
        for fname in files:
            fpath = Path(root) / fname
            try:
                if not fpath.is_symlink():
                    total += fpath.stat().st_size
            except OSError:
                continue
    return total


def probe_cache_target(target: CacheTarget, base_dir: Path | None = None) -> ProbeResult:
    """Check cache/artifact directory size against bloat threshold."""
    raw_path = Path(target.path)
    resolved = raw_path if raw_path.is_absolute() or base_dir is None else base_dir / raw_path

    if not resolved.exists():
        return ProbeResult(
            category="cache",
            name=target.name,
            status="pass",
            detail="absent (0.0 MiB)",
            data={"path": str(resolved), "exists": False, "size_mb": 0.0, "warn_mb": target.warn_mb},
        )

    size_mb = round(_dir_size_bytes(resolved) / (1024 * 1024), 2)
    bloated = size_mb > target.warn_mb
    status = "warn" if bloated else "pass"
    detail = f"{size_mb:.2f} MiB (limit {target.warn_mb:.1f} MiB)"
    return ProbeResult(
        category="cache",
        name=target.name,
        status=status,
        detail=detail,
        data={"path": str(resolved), "exists": True, "size_mb": size_mb, "warn_mb": target.warn_mb},
    )


def probe_disk_space(disk_path: str, min_free_mb: float, base_dir: Path | None = None) -> ProbeResult:
    """Check free disk space at disk_path against min_free_mb."""
    raw_path = Path(disk_path)
    resolved = raw_path if raw_path.is_absolute() or base_dir is None else base_dir / raw_path
    try:
        usage = shutil.disk_usage(resolved)
    except OSError as exc:
        return ProbeResult(
            category="disk",
            name=disk_path,
            status="fail",
            detail=f"disk check failed: {exc}",
            data={"path": str(resolved), "free_mb": None, "min_free_mb": min_free_mb},
        )

    free_mb = round(usage.free / (1024 * 1024), 1)
    total_mb = round(usage.total / (1024 * 1024), 1)
    status = "pass" if free_mb >= min_free_mb else "fail"
    return ProbeResult(
        category="disk",
        name=disk_path,
        status=status,
        detail=f"{free_mb:.1f} MiB free / {total_mb:.1f} MiB total (min {min_free_mb:.1f} MiB)",
        data={
            "path": str(resolved),
            "free_mb": free_mb,
            "total_mb": total_mb,
            "min_free_mb": min_free_mb,
        },
    )


def run_profile_probes(
    profile: ProbeProfile,
    base_dir: Path | None = None,
    timeout_sec: float = 5.0,
) -> list[ProbeResult]:
    """Execute all probes defined in a ProbeProfile."""
    results: list[ProbeResult] = []
    for rt in profile.runtimes:
        results.append(probe_runtime(rt, timeout_sec=timeout_sec))
    for wp in profile.writable_paths:
        results.append(probe_writable_path(wp, base_dir=base_dir))
    results.append(probe_disk_space(profile.disk_path, profile.min_free_disk_mb, base_dir=base_dir))
    for ct in profile.cache_targets:
        results.append(probe_cache_target(ct, base_dir=base_dir))
    return results
