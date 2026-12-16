"""Local state store for packaged WasmBox bundles."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .manifest import Manifest, load_manifest, validate_manifest_dict, validate_wasm_file


class StoreError(RuntimeError):
    """Raised on bundle storage, lookup, or removal errors."""


@dataclass(frozen=True)
class BundleMetadata:
    id: str
    name: str
    version: str
    wasm_file: str
    sha256: str
    size_bytes: int
    created_at: str
    runtime: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class BundleRecord:
    metadata: BundleMetadata
    manifest: Manifest
    bundle_dir: Path
    wasm_path: Path

    def to_dict(self) -> dict[str, Any]:
        return {
            "metadata": self.metadata.to_dict(),
            "manifest": self.manifest.to_dict(),
            "bundle_dir": str(self.bundle_dir),
            "wasm_path": str(self.wasm_path),
        }


def resolve_state_dir(state_dir: str | Path | None = None) -> Path:
    """Resolve the WasmBox state directory from argument, env, or ~/.wasmbox."""
    if state_dir is not None:
        return Path(state_dir).expanduser().resolve()
    env_dir = os.environ.get("WASMBOX_HOME")
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    return (Path.home() / ".wasmbox").resolve()


def _bundles_root(state_dir: Path) -> Path:
    return state_dir / "bundles"


def _sha256_file(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def build_bundle(
    manifest_path: Path,
    wasm_path: Path | None = None,
    state_dir: Path | None = None,
    force: bool = False,
) -> BundleRecord:
    """Validate manifest and .wasm module, then package into the local state store."""
    manifest = load_manifest(manifest_path)

    if wasm_path is None:
        if not manifest.module:
            raise StoreError(
                "No WASM module specified: provide --wasm or set 'module' in the manifest."
            )
        candidate = Path(manifest.module)
        resolved_wasm = (
            candidate if candidate.is_absolute() else (manifest_path.parent / candidate)
        ).resolve()
    else:
        resolved_wasm = wasm_path.resolve()

    validate_wasm_file(resolved_wasm)

    root = resolve_state_dir(state_dir)
    bundle_dir = _bundles_root(root) / manifest.name

    if bundle_dir.exists():
        if not force:
            raise StoreError(
                f"Bundle '{manifest.name}' already exists in {bundle_dir}. Use --force to overwrite."
            )
        shutil.rmtree(bundle_dir)

    bundle_dir.mkdir(parents=True, exist_ok=True)
    wasm_filename = "module.wasm"
    dest_wasm = bundle_dir / wasm_filename
    shutil.copy2(resolved_wasm, dest_wasm)

    sha256, size_bytes = _sha256_file(dest_wasm)
    created_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    normalized_manifest = Manifest(
        name=manifest.name,
        version=manifest.version,
        module=wasm_filename,
        args=manifest.args,
        env=manifest.env,
        mounts=manifest.mounts,
        limits=manifest.limits,
        runtime=manifest.runtime,
    )

    metadata = BundleMetadata(
        id=sha256[:12],
        name=manifest.name,
        version=manifest.version,
        wasm_file=wasm_filename,
        sha256=sha256,
        size_bytes=size_bytes,
        created_at=created_at,
        runtime=manifest.runtime,
    )

    (bundle_dir / "manifest.json").write_text(
        json.dumps(normalized_manifest.to_dict(), indent=2) + "\n",
        encoding="utf-8",
    )
    (bundle_dir / "metadata.json").write_text(
        json.dumps(metadata.to_dict(), indent=2) + "\n",
        encoding="utf-8",
    )

    return BundleRecord(
        metadata=metadata,
        manifest=normalized_manifest,
        bundle_dir=bundle_dir,
        wasm_path=dest_wasm,
    )


def load_bundle(name: str, state_dir: Path | None = None) -> BundleRecord:
    """Load an existing bundle from the local state store."""
    root = resolve_state_dir(state_dir)
    bundle_dir = _bundles_root(root) / name
    if not bundle_dir.is_dir():
        raise StoreError(f"Bundle '{name}' not found.")

    meta_path = bundle_dir / "metadata.json"
    manifest_path = bundle_dir / "manifest.json"
    if not meta_path.is_file() or not manifest_path.is_file():
        raise StoreError(f"Bundle '{name}' is corrupted (missing metadata or manifest).")

    try:
        meta_raw = json.loads(meta_path.read_text(encoding="utf-8"))
        manifest_raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise StoreError(f"Failed to read bundle '{name}': {exc}") from exc

    manifest = validate_manifest_dict(manifest_raw)
    metadata = BundleMetadata(
        id=str(meta_raw["id"]),
        name=str(meta_raw["name"]),
        version=str(meta_raw["version"]),
        wasm_file=str(meta_raw["wasm_file"]),
        sha256=str(meta_raw["sha256"]),
        size_bytes=int(meta_raw["size_bytes"]),
        created_at=str(meta_raw["created_at"]),
        runtime=str(meta_raw["runtime"]),
    )
    wasm_path = bundle_dir / metadata.wasm_file
    if not wasm_path.is_file():
        raise StoreError(f"Bundle '{name}' is missing WASM module '{metadata.wasm_file}'.")

    return BundleRecord(
        metadata=metadata,
        manifest=manifest,
        bundle_dir=bundle_dir,
        wasm_path=wasm_path,
    )


def list_bundles(state_dir: Path | None = None) -> list[BundleRecord]:
    """List all stored bundles sorted by name."""
    root = resolve_state_dir(state_dir)
    bundles_dir = _bundles_root(root)
    if not bundles_dir.is_dir():
        return []

    records: list[BundleRecord] = []
    for entry in sorted(bundles_dir.iterdir(), key=lambda p: p.name):
        if entry.is_dir():
            records.append(load_bundle(entry.name, state_dir=root))
    return records


def remove_bundles(names: list[str], state_dir: Path | None = None) -> list[str]:
    """Remove one or more stored bundles by name."""
    if not names:
        raise StoreError("At least one bundle name must be provided.")
    root = resolve_state_dir(state_dir)
    bundles_dir = _bundles_root(root)

    missing = [name for name in names if not (bundles_dir / name).is_dir()]
    if missing:
        raise StoreError(f"Bundle(s) not found: {', '.join(missing)}.")

    removed: list[str] = []
    for name in names:
        shutil.rmtree(bundles_dir / name)
        removed.append(name)
    return removed
