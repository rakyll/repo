"""Semantic diff engine for structured data."""

from __future__ import annotations

import functools
import json
import re
from dataclasses import dataclass, field
from typing import Any

_SIMPLE_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*$")


@dataclass(frozen=True)
class DiffEntry:
    """Represents a single semantic difference at a key/row path."""

    kind: str  # "added" | "removed" | "changed"
    path: str
    old_value: Any = None
    new_value: Any = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "type": self.kind,
            "path": self.path,
        }
        if self.kind in ("removed", "changed"):
            payload["old_value"] = self.old_value
        if self.kind in ("added", "changed"):
            payload["new_value"] = self.new_value
        return payload


@dataclass
class DiffResult:
    """Collection of semantic differences between two inputs."""

    left: str
    right: str
    entries: list[DiffEntry] = field(default_factory=list)

    @property
    def has_differences(self) -> bool:
        return len(self.entries) > 0

    @property
    def summary(self) -> dict[str, int]:
        counts = {"added": 0, "removed": 0, "changed": 0}
        for entry in self.entries:
            if entry.kind in counts:
                counts[entry.kind] += 1
        return counts


def _join_key(base: str, key: str) -> str:
    if _SIMPLE_KEY_RE.match(key):
        return f"{base}.{key}" if base else key
    escaped = json.dumps(key)
    return f"{base}[{escaped}]" if base else f"[{escaped}]"


def _join_index(base: str, index: int) -> str:
    return f"{base}[{index}]" if base else f"[{index}]"


@functools.lru_cache(maxsize=256)
def _compile_ignore_pattern(pattern: str) -> re.Pattern[str]:
    parts: list[str] = ["^"]
    i = 0
    n = len(pattern)
    while i < n:
        if pattern.startswith("[*]", i):
            parts.append(r"\[[^\]]+\]")
            i += 3
        elif pattern[i] == "*":
            parts.append(".*")
            i += 1
        elif pattern[i] == "?":
            parts.append(".")
            i += 1
        else:
            parts.append(re.escape(pattern[i]))
            i += 1
    parts.append("$")
    return re.compile("".join(parts))


def _is_ignored(path: str, ignore_patterns: list[str]) -> bool:
    if not path or not ignore_patterns:
        return False
    for pattern in ignore_patterns:
        if path == pattern:
            return True
        if _compile_ignore_pattern(pattern).match(path):
            return True
        if path.startswith(f"{pattern}.") or path.startswith(f"{pattern}["):
            return True
    return False


def _canonicalize(value: Any, ignore_order: bool) -> Any:
    """Create a deterministic, JSON-serializable canonical representation."""
    if isinstance(value, dict):
        return {str(k): _canonicalize(v, ignore_order) for k, v in sorted(value.items(), key=lambda kv: str(kv[0]))}
    if isinstance(value, list):
        items = [_canonicalize(item, ignore_order) for item in value]
        if ignore_order:
            items.sort(key=lambda x: json.dumps(x, sort_keys=True, default=str))
        return items
    return value


def _canonical_key(value: Any, ignore_order: bool) -> str:
    return json.dumps(_canonicalize(value, ignore_order), sort_keys=True, default=str)


def _types_equal(a: Any, b: Any) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b)
    return type(a) is type(b)


def _diff_lists_unordered(
    old_list: list[Any],
    new_list: list[Any],
    base_path: str,
    ignore_patterns: list[str],
    entries: list[DiffEntry],
) -> None:
    new_buckets: dict[str, list[tuple[int, Any]]] = {}
    for idx, item in enumerate(new_list):
        key = _canonical_key(item, ignore_order=True)
        new_buckets.setdefault(key, []).append((idx, item))

    matched_new_indices: set[int] = set()
    unmatched_old: list[tuple[int, Any]] = []

    for old_idx, old_item in enumerate(old_list):
        key = _canonical_key(old_item, ignore_order=True)
        bucket = new_buckets.get(key)
        if bucket:
            new_idx, _ = bucket.pop(0)
            matched_new_indices.add(new_idx)
        else:
            unmatched_old.append((old_idx, old_item))

    unmatched_new = [
        (idx, item) for idx, item in enumerate(new_list) if idx not in matched_new_indices
    ]

    for old_idx, old_item in unmatched_old:
        item_path = _join_index(base_path, old_idx)
        if not _is_ignored(item_path, ignore_patterns):
            entries.append(DiffEntry(kind="removed", path=item_path, old_value=old_item))

    for new_idx, new_item in unmatched_new:
        item_path = _join_index(base_path, new_idx)
        if not _is_ignored(item_path, ignore_patterns):
            entries.append(DiffEntry(kind="added", path=item_path, new_value=new_item))


def _diff_recursive(
    old: Any,
    new: Any,
    path: str,
    ignore_patterns: list[str],
    ignore_order: bool,
    entries: list[DiffEntry],
) -> None:
    if _is_ignored(path, ignore_patterns):
        return

    if isinstance(old, dict) and isinstance(new, dict):
        all_keys = sorted(set(old.keys()) | set(new.keys()), key=str)
        for key in all_keys:
            child_path = _join_key(path, str(key))
            if _is_ignored(child_path, ignore_patterns):
                continue
            in_old = key in old
            in_new = key in new
            if not in_old and in_new:
                entries.append(DiffEntry(kind="added", path=child_path, new_value=new[key]))
            elif in_old and not in_new:
                entries.append(DiffEntry(kind="removed", path=child_path, old_value=old[key]))
            else:
                _diff_recursive(
                    old[key],
                    new[key],
                    child_path,
                    ignore_patterns,
                    ignore_order,
                    entries,
                )
        return

    if isinstance(old, list) and isinstance(new, list):
        if ignore_order:
            _diff_lists_unordered(old, new, path, ignore_patterns, entries)
            return

        min_len = min(len(old), len(new))
        for idx in range(min_len):
            child_path = _join_index(path, idx)
            _diff_recursive(
                old[idx],
                new[idx],
                child_path,
                ignore_patterns,
                ignore_order,
                entries,
            )
        for idx in range(min_len, len(old)):
            child_path = _join_index(path, idx)
            if not _is_ignored(child_path, ignore_patterns):
                entries.append(DiffEntry(kind="removed", path=child_path, old_value=old[idx]))
        for idx in range(min_len, len(new)):
            child_path = _join_index(path, idx)
            if not _is_ignored(child_path, ignore_patterns):
                entries.append(DiffEntry(kind="added", path=child_path, new_value=new[idx]))
        return

    if not _types_equal(old, new) or old != new:
        effective_path = path if path else "$"
        entries.append(
            DiffEntry(kind="changed", path=effective_path, old_value=old, new_value=new)
        )


def diff_structures(
    old: Any,
    new: Any,
    *,
    left: str = "left",
    right: str = "right",
    ignore_paths: list[str] | None = None,
    ignore_order: bool = False,
) -> DiffResult:
    """Compute semantic differences between two parsed structures."""
    entries: list[DiffEntry] = []
    _diff_recursive(
        old,
        new,
        path="",
        ignore_patterns=ignore_paths or [],
        ignore_order=ignore_order,
        entries=entries,
    )
    return DiffResult(left=left, right=right, entries=entries)
