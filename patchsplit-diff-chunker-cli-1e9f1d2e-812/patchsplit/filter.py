"""Cache and glob-based path filtering for parsed diffs."""

from __future__ import annotations

import re
from typing import Iterable, List, Sequence, Tuple

from patchsplit.parser import FileDiff

DEFAULT_CACHE_EXCLUDES: Tuple[str, ...] = (
    "**/__pycache__/**",
    "*.pyc",
    "*.pyo",
    "*.pyd",
    "**/.pytest_cache/**",
    "**/.mypy_cache/**",
    "**/.ruff_cache/**",
    "**/.coverage",
    "**/.DS_Store",
)


def _normalize_path(path: str) -> str:
    p = path.replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    return p.lstrip("/")


def _glob_to_regex(pattern: str) -> re.Pattern[str]:
    """Convert a POSIX-style glob pattern (supporting **) into a compiled regex."""
    pat = _normalize_path(pattern)
    i = 0
    n = len(pat)
    parts: List[str] = ["^"]
    while i < n:
        c = pat[i]
        if c == "*":
            if i + 1 < n and pat[i + 1] == "*":
                # '**'
                if i + 2 < n and pat[i + 2] == "/":
                    # '**/' matches zero or more directory prefixes
                    parts.append("(?:.+/)?")
                    i += 3
                else:
                    parts.append(".*")
                    i += 2
            else:
                parts.append("[^/]*")
                i += 1
        elif c == "?":
            parts.append("[^/]")
            i += 1
        elif c == "[":
            j = i + 1
            if j < n and pat[j] in ("!", "^"):
                j += 1
            if j < n and pat[j] == "]":
                j += 1
            while j < n and pat[j] != "]":
                j += 1
            if j >= n:
                parts.append(re.escape(c))
                i += 1
            else:
                stuff = pat[i + 1 : j]
                if stuff and stuff[0] == "!":
                    stuff = "^" + stuff[1:]
                parts.append(f"[{stuff}]")
                i = j + 1
        else:
            parts.append(re.escape(c))
            i += 1
    parts.append("$")
    return re.compile("".join(parts))


def matches_glob(path: str, pattern: str) -> bool:
    """Return True if normalized `path` matches `pattern`."""
    norm_path = _normalize_path(path)
    norm_pat = _normalize_path(pattern)
    if not norm_pat:
        return False

    regex = _glob_to_regex(norm_pat)
    if regex.match(norm_path):
        return True

    # If pattern has no slash (e.g. "*.pyc"), also match against the basename.
    if "/" not in norm_pat:
        basename = norm_path.rsplit("/", 1)[-1]
        if regex.match(basename):
            return True

    return False


def is_excluded(file_diff: FileDiff, patterns: Sequence[str]) -> bool:
    """Return True if any candidate path of `file_diff` matches any exclude pattern."""
    if not patterns:
        return False
    for path in file_diff.candidate_paths:
        for pat in patterns:
            if matches_glob(path, pat):
                return True
    return False


def filter_diffs(
    diffs: Iterable[FileDiff],
    exclude_globs: Sequence[str] = (),
    include_default_excludes: bool = True,
) -> Tuple[List[FileDiff], List[str]]:
    """Filter out excluded FileDiffs.

    Returns (kept_diffs, excluded_paths).
    """
    patterns: List[str] = []
    if include_default_excludes:
        patterns.extend(DEFAULT_CACHE_EXCLUDES)
    patterns.extend(exclude_globs)

    kept: List[FileDiff] = []
    excluded: List[str] = []
    for fd in diffs:
        if is_excluded(fd, patterns):
            excluded.append(fd.display_path)
        else:
            kept.append(fd)
    return kept, excluded
