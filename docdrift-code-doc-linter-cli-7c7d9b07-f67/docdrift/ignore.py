"""Path filtering and glob ignore utilities."""

from __future__ import annotations

import fnmatch
from pathlib import PurePosixPath
from typing import Iterable

DEFAULT_IGNORE_DIRS = frozenset({
    ".git",
    "__pycache__",
    ".venv",
    "venv",
    ".mypy_cache",
    ".pytest_cache",
    ".tox",
    "node_modules",
    ".ax",
    ".eggs",
})


def is_ignored(rel_posix_path: str, ignore_globs: Iterable[str]) -> bool:
    """Return True if *rel_posix_path* matches any ignore glob or default dir."""
    parts = PurePosixPath(rel_posix_path).parts
    if any(part in DEFAULT_IGNORE_DIRS for part in parts):
        return True

    path_obj = PurePosixPath(rel_posix_path)
    for pattern in ignore_globs:
        norm = pattern.replace("\\", "/").lstrip("./")
        if not norm:
            continue
        if fnmatch.fnmatch(rel_posix_path, norm):
            return True
        if path_obj.match(norm):
            return True
        # Also match directory prefix like "tests" or "tests/"
        trimmed = norm.rstrip("/")
        if trimmed and any(part == trimmed for part in parts[:-1]):
            return True
        if rel_posix_path.startswith(trimmed + "/"):
            return True
    return False
