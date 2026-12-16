"""AST-based dead code scanner for Python packages."""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
import fnmatch
import os
from pathlib import Path, PurePosixPath
from typing import Iterable, Sequence

DEFAULT_IGNORE_DIRS = frozenset(
    {
        "__pycache__",
        ".git",
        ".hg",
        ".svn",
        ".venv",
        "venv",
        "env",
        ".tox",
        ".nox",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        ".eggs",
        "node_modules",
        "build",
        "dist",
    }
)

MODULE_HOOKS = frozenset({"__getattr__", "__dir__"})


@dataclass(frozen=True)
class Finding:
    """Represents a single dead code finding."""

    type: str
    file: str
    line: int
    name: str
    message: str

    def to_dict(self) -> dict[str, object]:
        return {
            "type": self.type,
            "file": self.file,
            "line": self.line,
            "name": self.name,
            "message": self.message,
        }


@dataclass(frozen=True)
class ImportItem:
    bound_name: str
    module: str
    symbol: str | None
    line: int
    is_from: bool
    is_wildcard: bool = False


@dataclass(frozen=True)
class DefItem:
    name: str
    kind: str
    line: int
    node: ast.AST


@dataclass
class ModuleInfo:
    path: Path
    display_path: str
    module_name: str
    package_name: str
    is_init: bool
    has_main_guard: bool = False
    dunder_all: set[str] = field(default_factory=set)
    imports: list[ImportItem] = field(default_factory=list)
    defs: list[DefItem] = field(default_factory=list)
    used_names: set[str] = field(default_factory=set)
    used_attrs: set[str] = field(default_factory=set)
    tree: ast.Module | None = None

    @property
    def is_entrypoint(self) -> bool:
        return self.path.name == "__main__.py" or self.has_main_guard


def _matches_ignore(rel_posix: str, name: str, patterns: Sequence[str]) -> bool:
    for pattern in patterns:
        if not pattern:
            continue
        if fnmatch.fnmatch(rel_posix, pattern) or fnmatch.fnmatch(name, pattern):
            return True
        try:
            if PurePosixPath(rel_posix).match(pattern):
                return True
        except ValueError:
            pass
    return False


def _discover_python_files(
    paths: Sequence[str | Path], ignore_patterns: Sequence[str]
) -> list[tuple[Path, Path]]:
    """Return sorted list of (file_path, base_root) pairs."""
    discovered: dict[Path, Path] = {}

    for raw in paths:
        p = Path(raw).resolve()
        if not p.exists():
            raise FileNotFoundError(f"Path not found: {raw}")

        if p.is_file():
            if p.suffix == ".py" and not _matches_ignore(p.name, p.name, ignore_patterns):
                discovered[p] = p.parent
            continue

        for dirpath, dirnames, filenames in os.walk(p):
            current = Path(dirpath)
            rel_dir = current.relative_to(p)

            kept_dirs: list[str] = []
            for d in sorted(dirnames):
                if d in DEFAULT_IGNORE_DIRS or d.endswith(".egg-info"):
                    continue
                rel_d = (rel_dir / d).as_posix() if rel_dir != Path(".") else d
                if _matches_ignore(rel_d, d, ignore_patterns) or _matches_ignore(
                    f"{rel_d}/", d, ignore_patterns
                ):
                    continue
                kept_dirs.append(d)
            dirnames[:] = kept_dirs

            for fname in sorted(filenames):
                if not fname.endswith(".py"):
                    continue
                fpath = current / fname
                rel_f = (rel_dir / fname).as_posix() if rel_dir != Path(".") else fname
                if _matches_ignore(rel_f, fname, ignore_patterns):
                    continue
                discovered[fpath] = p

    return sorted((fp, root) for fp, root in discovered.items())


def _compute_module_name(file_path: Path, scan_root: Path) -> tuple[str, str, bool]:
    """Compute (module_name, package_name, is_init) for a Python file."""
    is_init = file_path.name == "__init__.py"

    # Walk up while parent directories contain __init__.py to find the package root.
    cur = file_path.parent
    pkg_parts: list[str] = []
    while (cur / "__init__.py").is_file():
        pkg_parts.append(cur.name)
        cur = cur.parent

    if pkg_parts:
        pkg_parts.reverse()
        package_name = ".".join(pkg_parts)
        if is_init:
            return package_name, package_name, True
        return f"{package_name}.{file_path.stem}", package_name, False

    # Not inside a package with __init__.py; derive relative to scan_root.
    try:
        rel = file_path.relative_to(scan_root)
        parts = list(rel.with_suffix("").parts)
        if is_init and parts:
            parts = parts[:-1]
        mod = ".".join(parts) if parts else file_path.stem
    except ValueError:
        mod = file_path.stem
    return mod, "", is_init


def _extract_dunder_all(tree: ast.Module) -> set[str]:
    exported: set[str] = set()
    for stmt in tree.body:
        target_names: list[str] = []
        value: ast.AST | None = None

        if isinstance(stmt, ast.Assign):
            for t in stmt.targets:
                if isinstance(t, ast.Name):
                    target_names.append(t.id)
            value = stmt.value
        elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            target_names.append(stmt.target.id)
            value = stmt.value
        elif isinstance(stmt, ast.AugAssign) and isinstance(stmt.target, ast.Name):
            target_names.append(stmt.target.id)
            value = stmt.value

        if "__all__" in target_names and isinstance(
            value, (ast.List, ast.Tuple, ast.Set)
        ):
            for elt in value.elts:
                if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                    exported.add(elt.value)
    return exported


def _is_main_guard(node: ast.If) -> bool:
    test = node.test
    if not isinstance(test, ast.Compare):
        return False
    if len(test.ops) != 1 or not isinstance(test.ops[0], ast.Eq):
        return False
    if len(test.comparators) != 1:
        return False
    left, right = test.left, test.comparators[0]
    pair = (left, right)
    return (
        isinstance(pair[0], ast.Name)
        and pair[0].id == "__name__"
        and isinstance(pair[1], ast.Constant)
        and pair[1].value == "__main__"
    ) or (
        isinstance(pair[1], ast.Name)
        and pair[1].id == "__name__"
        and isinstance(pair[0], ast.Constant)
        and pair[0].value == "__main__"
    )


def _resolve_relative_module(
    package_name: str, level: int, module: str | None
) -> str:
    if level == 0:
        return module or ""
    parts = package_name.split(".") if package_name else []
    up = level - 1
    if up > len(parts):
        base_parts: list[str] = []
    elif up == 0:
        base_parts = parts
    else:
        base_parts = parts[:-up]
    if module:
        base_parts.append(module)
    return ".".join(p for p in base_parts if p)


def _collect_names_and_attrs(node: ast.AST) -> tuple[set[str], set[str]]:
    names: set[str] = set()
    attrs: set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Name) and isinstance(child.ctx, (ast.Load, ast.Del)):
            names.add(child.id)
        elif isinstance(child, ast.Attribute):
            attrs.add(child.attr)
    return names, attrs


def _analyze_module(
    file_path: Path, scan_root: Path, cwd: Path
) -> ModuleInfo | None:
    try:
        source = file_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None

    try:
        tree = ast.parse(source, filename=str(file_path))
    except SyntaxError:
        return None

    try:
        display_path = file_path.relative_to(cwd).as_posix()
    except ValueError:
        display_path = file_path.as_posix()

    module_name, package_name, is_init = _compute_module_name(file_path, scan_root)
    info = ModuleInfo(
        path=file_path,
        display_path=display_path,
        module_name=module_name,
        package_name=package_name,
        is_init=is_init,
        dunder_all=_extract_dunder_all(tree),
        tree=tree,
    )

    for stmt in tree.body:
        if isinstance(stmt, ast.If) and _is_main_guard(stmt):
            info.has_main_guard = True
        elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if stmt.name not in MODULE_HOOKS:
                info.defs.append(
                    DefItem(
                        name=stmt.name,
                        kind="unreferenced_function",
                        line=stmt.lineno,
                        node=stmt,
                    )
                )
        elif isinstance(stmt, ast.ClassDef):
            info.defs.append(
                DefItem(
                    name=stmt.name,
                    kind="unreferenced_class",
                    line=stmt.lineno,
                    node=stmt,
                )
            )

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                bound = alias.asname if alias.asname else alias.name.split(".")[0]
                info.imports.append(
                    ImportItem(
                        bound_name=bound,
                        module=alias.name,
                        symbol=None,
                        line=node.lineno,
                        is_from=False,
                    )
                )
        elif isinstance(node, ast.ImportFrom):
            if node.module == "__future__":
                continue
            target_mod = _resolve_relative_module(
                package_name, node.level, node.module
            )
            for alias in node.names:
                if alias.name == "*":
                    info.imports.append(
                        ImportItem(
                            bound_name="*",
                            module=target_mod,
                            symbol="*",
                            line=node.lineno,
                            is_from=True,
                            is_wildcard=True,
                        )
                    )
                else:
                    bound = alias.asname if alias.asname else alias.name
                    info.imports.append(
                        ImportItem(
                            bound_name=bound,
                            module=target_mod,
                            symbol=alias.name,
                            line=node.lineno,
                            is_from=True,
                        )
                    )

    names, attrs = _collect_names_and_attrs(tree)
    info.used_names = names
    info.used_attrs = attrs
    return info


def _add_module_and_parents(target: str, dest: set[str]) -> None:
    if not target:
        return
    parts = target.split(".")
    for i in range(1, len(parts) + 1):
        dest.add(".".join(parts[:i]))


def _is_def_used_locally(def_item: DefItem, tree: ast.Module) -> bool:
    """Check if def_item.name is referenced in tree outside def_item.node."""
    target_node = def_item.node
    name = def_item.name

    def _visit(node: ast.AST) -> bool:
        if node is target_node:
            return False
        if isinstance(node, ast.Name) and node.id == name:
            if isinstance(node.ctx, (ast.Load, ast.Del)):
                return True
        for child in ast.iter_child_nodes(node):
            if _visit(child):
                return True
        return False

    return _visit(tree)


def scan_paths(
    paths: Sequence[str | Path],
    ignore_patterns: Iterable[str] = (),
    cwd: Path | None = None,
) -> list[Finding]:
    """Scan Python files/packages at paths and return sorted dead code findings."""
    patterns = list(ignore_patterns)
    base_cwd = (cwd or Path.cwd()).resolve()
    file_entries = _discover_python_files(paths, patterns)

    modules: list[ModuleInfo] = []
    for fpath, scan_root in file_entries:
        mod = _analyze_module(fpath, scan_root, base_cwd)
        if mod is not None:
            modules.append(mod)

    # Track all imported modules and cross-module symbol references.
    imported_modules: set[str] = set()
    imported_symbols_by_module: dict[str, set[str]] = {}
    wildcard_imported_modules: set[str] = set()
    attr_accesses_by_importer: dict[str, set[str]] = {}

    for mod in modules:
        if mod.is_init and mod.dunder_all:
            for exported in mod.dunder_all:
                imported_modules.add(f"{mod.module_name}.{exported}")

        for imp in mod.imports:
            _add_module_and_parents(imp.module, imported_modules)
            if imp.is_from:
                if imp.is_wildcard:
                    wildcard_imported_modules.add(imp.module)
                elif imp.symbol:
                    submod = (
                        f"{imp.module}.{imp.symbol}" if imp.module else imp.symbol
                    )
                    imported_modules.add(submod)
                    imported_symbols_by_module.setdefault(imp.module, set()).add(
                        imp.symbol
                    )
                    # Record attribute accesses in case `symbol` is a module alias.
                    attr_accesses_by_importer.setdefault(submod, set()).update(
                        mod.used_attrs
                    )
            else:
                attr_accesses_by_importer.setdefault(imp.module, set()).update(
                    mod.used_attrs
                )

    findings: list[Finding] = []

    for mod in modules:
        # (a) Unused imports
        for imp in mod.imports:
            if imp.is_wildcard:
                continue
            if imp.bound_name in mod.dunder_all:
                continue
            if imp.bound_name not in mod.used_names:
                findings.append(
                    Finding(
                        type="unused_import",
                        file=mod.display_path,
                        line=imp.line,
                        name=imp.bound_name,
                        message=f"Unused import '{imp.bound_name}'",
                    )
                )

        # (b) Unreferenced top-level functions and classes
        ext_symbols = imported_symbols_by_module.get(mod.module_name, set())
        ext_attrs = attr_accesses_by_importer.get(mod.module_name, set())
        has_wildcard = mod.module_name in wildcard_imported_modules

        for def_item in mod.defs:
            if def_item.name in mod.dunder_all:
                continue
            if has_wildcard:
                continue
            if def_item.name in ext_symbols or def_item.name in ext_attrs:
                continue
            if mod.tree is not None and _is_def_used_locally(def_item, mod.tree):
                continue

            kind_label = (
                "function"
                if def_item.kind == "unreferenced_function"
                else "class"
            )
            findings.append(
                Finding(
                    type=def_item.kind,
                    file=mod.display_path,
                    line=def_item.line,
                    name=def_item.name,
                    message=f"Unreferenced {kind_label} '{def_item.name}'",
                )
            )

        # (c) Orphaned modules
        if (
            not mod.is_init
            and not mod.is_entrypoint
            and mod.module_name not in imported_modules
        ):
            findings.append(
                Finding(
                    type="orphaned_module",
                    file=mod.display_path,
                    line=1,
                    name=mod.module_name,
                    message=f"Orphaned module '{mod.module_name}'",
                )
            )

    findings.sort(key=lambda f: (f.file, f.line, f.type, f.name))
    return findings
