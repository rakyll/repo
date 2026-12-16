"""Isolated temporary-copy unittest runner for mutation testing."""

from __future__ import annotations

import fnmatch
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Iterable

from mutatepy.mutator import (
    ALL_CATEGORIES,
    Mutant,
    MutationCategory,
    generate_mutants_from_file,
)


class MutantStatus(str, Enum):
    """Execution outcome for a single mutant."""

    KILLED = "killed"
    SURVIVED = "survived"
    TIMEOUT = "timeout"


@dataclass(frozen=True)
class MutantResult:
    """Result of executing the test suite against one mutant."""

    mutant: Mutant
    status: MutantStatus
    duration_seconds: float
    returncode: int | None = None

    def to_dict(self) -> dict[str, object]:
        data = self.mutant.to_dict()
        data["status"] = self.status.value
        data["duration_seconds"] = round(self.duration_seconds, 4)
        data["returncode"] = self.returncode
        return data


@dataclass(frozen=True)
class MutationReport:
    """Aggregated mutation testing report."""

    root_dir: str
    target_path: str
    tests_path: str
    total: int
    killed: int
    survived: int
    timeout: int
    score: float
    duration_seconds: float
    results: tuple[MutantResult, ...]
    baseline_passed: bool = True
    baseline_error: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "root_dir": self.root_dir,
            "target_path": self.target_path,
            "tests_path": self.tests_path,
            "baseline_passed": self.baseline_passed,
            "baseline_error": self.baseline_error,
            "summary": {
                "total": self.total,
                "killed": self.killed,
                "survived": self.survived,
                "timeout": self.timeout,
                "score": self.score,
                "duration_seconds": round(self.duration_seconds, 4),
            },
            "mutants": [r.to_dict() for r in self.results],
        }

    def format_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)

    def format_text(self) -> str:
        lines: list[str] = []
        if not self.baseline_passed:
            lines.append("ERROR: Baseline test suite failed before mutation.")
            if self.baseline_error:
                lines.append(self.baseline_error.strip())
            return "\n".join(lines)

        lines.append("MutatePy Mutation Testing Report")
        lines.append("=" * 34)
        lines.append(f"Target   : {self.target_path}")
        lines.append(f"Tests    : {self.tests_path}")
        lines.append(f"Total    : {self.total}")
        lines.append(f"Killed   : {self.killed}")
        lines.append(f"Survived : {self.survived}")
        lines.append(f"Timeout  : {self.timeout}")
        lines.append(f"Score    : {self.score:.2f}%")
        lines.append(f"Duration : {self.duration_seconds:.2f}s")

        if self.results:
            lines.append("")
            lines.append("Mutants:")
            for res in self.results:
                m = res.mutant
                lines.append(
                    f"  [{res.status.value.upper():8s}] #{m.mutant_id} "
                    f"{m.file_path}:{m.line}:{m.col} "
                    f"({m.category.value}: {m.operator}) "
                    f"[{res.duration_seconds:.2f}s]"
                )
        return "\n".join(lines)


_DEFAULT_IGNORE_DIRS = frozenset({
    "__pycache__",
    ".git",
    ".ax",
    ".venv",
    "venv",
    ".tox",
    ".mypy_cache",
    ".pytest_cache",
    "build",
    "dist",
})


def _is_excluded(
    rel_path: Path,
    tests_rel: Path | None,
    exclude_patterns: tuple[str, ...],
) -> bool:
    parts = rel_path.parts
    if any(part in _DEFAULT_IGNORE_DIRS for part in parts):
        return True
    name = rel_path.name
    if name.startswith("test_") or name.endswith("_test.py"):
        return True
    if tests_rel is not None:
        try:
            rel_path.relative_to(tests_rel)
            return True
        except ValueError:
            pass
    rel_str = rel_path.as_posix()
    for pat in exclude_patterns:
        if fnmatch.fnmatch(rel_str, pat) or fnmatch.fnmatch(name, pat):
            return True
    return False


def discover_target_files(
    root_dir: Path,
    target_path: Path,
    tests_path: Path | None = None,
    exclude_patterns: Iterable[str] = (),
) -> list[Path]:
    """Discover Python source files to mutate under target_path."""
    patterns = tuple(exclude_patterns)
    tests_rel: Path | None = None
    if tests_path is not None:
        try:
            tests_rel = tests_path.resolve().relative_to(root_dir.resolve())
        except ValueError:
            tests_rel = None

    resolved_target = target_path.resolve()
    resolved_root = root_dir.resolve()

    if resolved_target.is_file():
        if resolved_target.suffix == ".py":
            return [resolved_target]
        return []

    files: list[Path] = []
    for path in sorted(resolved_target.rglob("*.py")):
        try:
            rel = path.relative_to(resolved_root)
        except ValueError:
            continue
        if _is_excluded(rel, tests_rel, patterns):
            continue
        files.append(path)
    return files


def _build_unittest_cmd(
    temp_root: Path,
    tests_rel: Path,
    pattern: str,
) -> list[str]:
    candidate = temp_root / tests_rel
    if candidate.is_file():
        discover_dir = tests_rel.parent if tests_rel.parent != Path("") else Path(".")
        file_pattern = tests_rel.name
    else:
        discover_dir = tests_rel
        file_pattern = pattern
    return [
        sys.executable,
        "-B",
        "-m",
        "unittest",
        "discover",
        "-s",
        str(discover_dir),
        "-p",
        file_pattern,
    ]


def _run_unittest(
    cwd: Path,
    cmd: list[str],
    timeout: float,
) -> tuple[int | None, bool, str]:
    """Run unittest subprocess. Returns (returncode, timed_out, combined_output)."""
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        output = (proc.stdout or "") + (proc.stderr or "")
        return proc.returncode, False, output
    except subprocess.TimeoutExpired as exc:
        out = ""
        if exc.stdout:
            out += exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else exc.stdout
        if exc.stderr:
            out += exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else exc.stderr
        return None, True, out


def run_mutation_testing(
    root_dir: Path,
    target_path: Path,
    tests_path: Path,
    categories: Iterable[MutationCategory] = ALL_CATEGORIES,
    timeout: float = 5.0,
    pattern: str = "test*.py",
    exclude_patterns: Iterable[str] = (),
    skip_baseline: bool = False,
) -> MutationReport:
    """Run AST mutation testing in an isolated temporary copy of root_dir."""
    start_time = time.monotonic()
    resolved_root = root_dir.resolve()
    resolved_target = target_path.resolve()
    resolved_tests = tests_path.resolve()

    target_files = discover_target_files(
        root_dir=resolved_root,
        target_path=resolved_target,
        tests_path=resolved_tests,
        exclude_patterns=exclude_patterns,
    )

    active_categories = tuple(categories)
    mutants: list[Mutant] = []
    next_id = 1
    for py_file in target_files:
        file_mutants = generate_mutants_from_file(
            path=py_file,
            base_dir=resolved_root,
            categories=active_categories,
            start_id=next_id,
        )
        mutants.extend(file_mutants)
        next_id += len(file_mutants)

    try:
        tests_rel = resolved_tests.relative_to(resolved_root)
    except ValueError as exc:
        raise ValueError(
            f"Tests path {resolved_tests} must be inside root_dir {resolved_root}"
        ) from exc

    original_contents: dict[str, str] = {
        str(f.relative_to(resolved_root)): f.read_text(encoding="utf-8")
        for f in target_files
    }

    ignore_fn = shutil.ignore_patterns(*_DEFAULT_IGNORE_DIRS, "*.pyc", "*.pyo")

    results: list[MutantResult] = []
    with tempfile.TemporaryDirectory(prefix="mutatepy_") as tmp_dir:
        temp_project = Path(tmp_dir) / "project"
        shutil.copytree(resolved_root, temp_project, ignore=ignore_fn)
        cmd = _build_unittest_cmd(temp_project, tests_rel, pattern)

        if not skip_baseline:
            rc, timed_out, output = _run_unittest(temp_project, cmd, timeout=max(timeout, 10.0))
            if timed_out or rc != 0:
                elapsed = time.monotonic() - start_time
                err_msg = "Baseline tests timed out." if timed_out else output
                return MutationReport(
                    root_dir=str(resolved_root),
                    target_path=str(resolved_target),
                    tests_path=str(resolved_tests),
                    total=0,
                    killed=0,
                    survived=0,
                    timeout=0,
                    score=0.0,
                    duration_seconds=elapsed,
                    results=(),
                    baseline_passed=False,
                    baseline_error=err_msg,
                )

        for mutant in mutants:
            temp_file = temp_project / mutant.file_path
            orig_text = original_contents[mutant.file_path]
            m_start = time.monotonic()
            try:
                temp_file.write_text(mutant.mutated_source, encoding="utf-8")
                rc, timed_out, _ = _run_unittest(temp_project, cmd, timeout=timeout)
                m_dur = time.monotonic() - m_start
                if timed_out:
                    status = MutantStatus.TIMEOUT
                elif rc != 0:
                    status = MutantStatus.KILLED
                else:
                    status = MutantStatus.SURVIVED
                results.append(
                    MutantResult(
                        mutant=mutant,
                        status=status,
                        duration_seconds=m_dur,
                        returncode=rc,
                    )
                )
            finally:
                temp_file.write_text(orig_text, encoding="utf-8")

    killed = sum(1 for r in results if r.status == MutantStatus.KILLED)
    survived = sum(1 for r in results if r.status == MutantStatus.SURVIVED)
    timed_out_count = sum(1 for r in results if r.status == MutantStatus.TIMEOUT)
    total = len(results)
    score = round((killed / total) * 100.0, 2) if total > 0 else 100.0
    total_duration = time.monotonic() - start_time

    return MutationReport(
        root_dir=str(resolved_root),
        target_path=str(resolved_target),
        tests_path=str(resolved_tests),
        total=total,
        killed=killed,
        survived=survived,
        timeout=timed_out_count,
        score=score,
        duration_seconds=total_duration,
        results=tuple(results),
        baseline_passed=True,
        baseline_error=None,
    )
