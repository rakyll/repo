"""Git ref loader using subprocess to read Python package trees without modifying the repo."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Dict, Optional, Tuple

from apidiff.extractor import IGNORED_DIRS, extract_package_from_files
from apidiff.model import PackageAPI


class GitError(RuntimeError):
    """Raised when a git ref or repository operation fails."""


def _run_git(args: list[str], repo: str | Path = ".") -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(repo),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        stderr = proc.stderr.strip() or proc.stdout.strip()
        raise GitError(f"git {' '.join(args)} failed: {stderr}")
    return proc.stdout


def is_git_ref(ref_spec: str, repo: str | Path = ".") -> bool:
    """Return True if `ref_spec` (or `ref` in `ref:subpath`) resolves as a git commit/tree."""
    ref = ref_spec.split(":", 1)[0]
    proc = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", f"{ref}^{{tree}}"],
        cwd=str(repo),
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode == 0


def parse_ref_spec(ref_spec: str, default_subpath: Optional[str] = None) -> Tuple[str, Optional[str]]:
    """Split `ref:subpath` into `(ref, subpath)`, falling back to `default_subpath`."""
    if ":" in ref_spec:
        ref, subpath = ref_spec.split(":", 1)
        clean_sub = subpath.strip("/") or None
        return ref, clean_sub
    clean_default = default_subpath.strip("/") if default_subpath else None
    return ref_spec, clean_default or None


def extract_package_from_git_ref(
    ref_spec: str,
    repo: str | Path = ".",
    subpath: Optional[str] = None,
    include_private: bool = False,
) -> PackageAPI:
    """Extract a PackageAPI from a git ref (commit, tag, branch, or `ref:subpath`)."""
    ref, resolved_subpath = parse_ref_spec(ref_spec, default_subpath=subpath)

    # Verify ref resolves to a tree
    _run_git(["rev-parse", "--verify", f"{ref}^{{tree}}"], repo=repo)

    tree_target = f"{ref}:{resolved_subpath}" if resolved_subpath else ref
    ls_output = _run_git(["ls-tree", "-r", "--name-only", tree_target], repo=repo)

    files_map: Dict[str, str] = {}
    for line in ls_output.splitlines():
        rel_path = line.strip()
        if not rel_path or not rel_path.endswith(".py"):
            continue

        parts = rel_path.split("/")
        if any(p in IGNORED_DIRS or p.endswith(".egg-info") for p in parts[:-1]):
            continue

        git_obj = f"{ref}:{resolved_subpath}/{rel_path}" if resolved_subpath else f"{ref}:{rel_path}"
        source = _run_git(["show", git_obj], repo=repo)
        files_map[rel_path] = source

    label = f"{ref}:{resolved_subpath}" if resolved_subpath else ref
    return extract_package_from_files(
        files_map,
        root_label=label,
        include_private=include_private,
    )
