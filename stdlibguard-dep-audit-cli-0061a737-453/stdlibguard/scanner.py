"""AST-based Python import scanner using sys.stdlib_module_names."""

from __future__ import annotations

import ast
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

IGNORED_DIRS = frozenset(
    {
        "__pycache__",
        ".git",
        ".hg",
        ".svn",
        ".venv",
        "venv",
        ".env",
        "env",
        "node_modules",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        ".tox",
        "build",
        "dist",
        ".ax",
    }
)


@dataclass(frozen=True)
class ImportRecord:
    """Represents a single import statement extracted from a Python file."""

    file: str
    line: int
    module: str
    raw_module: str
    is_relative: bool
    level: int
    category: str  # "stdlib" | "local" | "third_party"

    def to_dict(self) -> dict[str, object]:
        return {
            "file": self.file,
            "line": self.line,
            "module": self.module,
            "raw_module": self.raw_module,
            "is_relative": self.is_relative,
            "level": self.level,
            "category": self.category,
        }


@dataclass(frozen=True)
class ScanError:
    """Represents a file read or syntax error encountered during scanning."""

    file: str
    message: str
    line: int | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "file": self.file,
            "message": self.message,
            "line": self.line,
        }


@dataclass
class ScanResult:
    """Aggregated result of scanning one or more Python files."""

    files_scanned: list[str] = field(default_factory=list)
    imports: list[ImportRecord] = field(default_factory=list)
    errors: list[ScanError] = field(default_factory=list)
    local_modules: set[str] = field(default_factory=set)


def _should_ignore_dir(name: str) -> bool:
    return name in IGNORED_DIRS or name.endswith(".egg-info")


def collect_python_files(paths: Iterable[Path]) -> tuple[list[Path], list[ScanError]]:
    """Collect Python files from target paths, returning sorted unique files and errors."""
    files: set[Path] = set()
    errors: list[ScanError] = []

    for raw_path in paths:
        path = raw_path.resolve()
        if not path.exists():
            errors.append(ScanError(file=str(raw_path), message="Path does not exist"))
            continue
        if path.is_file():
            if path.suffix == ".py":
                files.add(path)
            else:
                errors.append(
                    ScanError(file=str(raw_path), message="Target file is not a .py file")
                )
            continue
        if path.is_dir():
            for root_item in _walk_python_files(path):
                files.add(root_item)
        else:
            errors.append(ScanError(file=str(raw_path), message="Unsupported path type"))

    return sorted(files), errors


def _walk_python_files(directory: Path) -> Iterable[Path]:
    for entry in sorted(directory.iterdir()):
        if entry.is_dir():
            if not _should_ignore_dir(entry.name):
                yield from _walk_python_files(entry)
        elif entry.is_file() and entry.suffix == ".py":
            yield entry.resolve()


def discover_local_modules(paths: Iterable[Path]) -> set[str]:
    """Discover top-level local module and package names under target roots."""
    local: set[str] = set()

    for raw_path in paths:
        path = raw_path.resolve()
        if not path.exists():
            continue
        roots = [path.parent] if path.is_file() else [path]
        # Also support src/ layout if present
        if path.is_dir() and (path / "src").is_dir():
            roots.append(path / "src")

        for root in roots:
            if not root.is_dir():
                continue
            for entry in root.iterdir():
                if entry.is_file() and entry.suffix == ".py":
                    if entry.stem != "__init__":
                        local.add(entry.stem)
                elif entry.is_dir() and not _should_ignore_dir(entry.name):
                    if (entry / "__init__.py").is_file() or any(entry.glob("*.py")):
                        local.add(entry.name)

    return local


def classify_module(
    top_level: str,
    is_relative: bool,
    local_modules: set[str],
    stdlib_names: frozenset[str] = sys.stdlib_module_names,
) -> str:
    """Classify an import into stdlib, local, or third_party."""
    if is_relative:
        return "local"
    if top_level in stdlib_names:
        return "stdlib"
    if top_level in local_modules:
        return "local"
    return "third_party"


def extract_imports_from_source(
    source: str,
    file_label: str,
    local_modules: set[str] | None = None,
    stdlib_names: frozenset[str] = sys.stdlib_module_names,
) -> tuple[list[ImportRecord], list[ScanError]]:
    """Parse Python source with AST and extract classified ImportRecords."""
    local = local_modules or set()
    try:
        tree = ast.parse(source, filename=file_label)
    except SyntaxError as exc:
        return [], [
            ScanError(
                file=file_label,
                message=f"SyntaxError: {exc.msg}",
                line=exc.lineno,
            )
        ]

    records: list[ImportRecord] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                raw_mod = alias.name
                top_level = raw_mod.split(".", 1)[0]
                category = classify_module(
                    top_level=top_level,
                    is_relative=False,
                    local_modules=local,
                    stdlib_names=stdlib_names,
                )
                records.append(
                    ImportRecord(
                        file=file_label,
                        line=node.lineno,
                        module=top_level,
                        raw_module=raw_mod,
                        is_relative=False,
                        level=0,
                        category=category,
                    )
                )
        elif isinstance(node, ast.ImportFrom):
            is_relative = node.level > 0
            raw_mod = node.module or ""
            if is_relative:
                top_level = raw_mod.split(".", 1)[0] if raw_mod else ""
                display_raw = ("." * node.level) + raw_mod
            else:
                top_level = raw_mod.split(".", 1)[0]
                display_raw = raw_mod
            category = classify_module(
                top_level=top_level,
                is_relative=is_relative,
                local_modules=local,
                stdlib_names=stdlib_names,
            )
            records.append(
                ImportRecord(
                    file=file_label,
                    line=node.lineno,
                    module=top_level,
                    raw_module=display_raw,
                    is_relative=is_relative,
                    level=node.level,
                    category=category,
                )
            )

    records.sort(key=lambda r: (r.file, r.line, r.raw_module))
    return records, []


def scan_paths(paths: Iterable[Path]) -> ScanResult:
    """Scan all Python files under the given paths."""
    target_paths = list(paths)
    files, errors = collect_python_files(target_paths)
    local_modules = discover_local_modules(target_paths)

    result = ScanResult(local_modules=local_modules, errors=list(errors))
    for file_path in files:
        file_str = str(file_path)
        result.files_scanned.append(file_str)
        try:
            source = file_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            result.errors.append(ScanError(file=file_str, message=str(exc)))
            continue

        file_imports, parse_errors = extract_imports_from_source(
            source=source,
            file_label=file_str,
            local_modules=local_modules,
        )
        result.imports.extend(file_imports)
        result.errors.extend(parse_errors)

    return result
