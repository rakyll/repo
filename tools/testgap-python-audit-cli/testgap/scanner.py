"""AST-based scanner and matcher for Python source modules and test_*.py files."""

from __future__ import annotations

import ast
import fnmatch
import os
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Iterable, Sequence

DEFAULT_IGNORES: tuple[str, ...] = (
    ".git",
    "__pycache__",
    ".venv",
    "venv",
    ".tox",
    ".mypy_cache",
    ".pytest_cache",
    "build",
    "dist",
    "*.egg-info",
    ".eggs",
    "node_modules",
)


@dataclass(frozen=True)
class SymbolInfo:
    """A public function, async function, or class defined in a module."""

    name: str
    kind: str  # "function", "async_function", "class"
    lineno: int


@dataclass
class ModuleInfo:
    """A scanned Python source module and its public symbols."""

    module: str
    path: str
    symbols: list[SymbolInfo] = field(default_factory=list)
    parse_error: str | None = None


@dataclass
class TestFileInfo:
    """Extracted imports and symbol references from a test_*.py file."""

    path: str
    imported_modules: set[str] = field(default_factory=set)
    # local_name -> (module_name, original_symbol_or_None)
    aliases: dict[str, tuple[str, str | None]] = field(default_factory=dict)
    # All non-import Name ids referenced in the test file
    referenced_names: set[str] = field(default_factory=set)
    # All (base_expr_dotted, attr_name) referenced in the test file
    referenced_attrs: set[tuple[str, str]] = field(default_factory=set)
    parse_error: str | None = None


@dataclass
class ModuleGap:
    """Coverage gap report for a single source module."""

    module: str
    path: str
    test_files: list[str]
    total_symbols: int
    tested_symbols: list[SymbolInfo]
    untested_symbols: list[SymbolInfo]

    @property
    def zero_tests(self) -> bool:
        return len(self.test_files) == 0

    @property
    def coverage_percent(self) -> float:
        if self.total_symbols == 0:
            return 100.0
        return round((len(self.tested_symbols) / self.total_symbols) * 100.0, 2)


@dataclass
class AuditReport:
    """Aggregated audit report across all scanned modules."""

    modules: list[ModuleGap]
    test_files_scanned: int
    warnings: list[str] = field(default_factory=list)

    @property
    def total_modules(self) -> int:
        return len(self.modules)

    @property
    def zero_test_modules(self) -> list[ModuleGap]:
        return [m for m in self.modules if m.zero_tests]

    @property
    def tested_modules_count(self) -> int:
        return sum(1 for m in self.modules if not m.zero_tests)

    @property
    def total_symbols(self) -> int:
        return sum(m.total_symbols for m in self.modules)

    @property
    def tested_symbols_count(self) -> int:
        return sum(len(m.tested_symbols) for m in self.modules)

    @property
    def untested_symbols_count(self) -> int:
        return sum(len(m.untested_symbols) for m in self.modules)

    @property
    def coverage_percent(self) -> float:
        total = self.total_symbols
        if total == 0:
            return 100.0
        return round((self.tested_symbols_count / total) * 100.0, 2)


def is_ignored(rel_posix_path: str, ignore_globs: Sequence[str]) -> bool:
    """Return True if rel_posix_path matches any glob pattern."""
    clean = rel_posix_path.strip("/")
    if not clean or clean == ".":
        return False
    parts = PurePosixPath(clean).parts
    posix_path = PurePosixPath(clean)

    for raw_pat in ignore_globs:
        pat = raw_pat.strip()
        if not pat:
            continue
        if pat.startswith("./"):
            pat = pat[2:]
        pat = pat.strip("/")
        if not pat:
            continue

        if "/" not in pat:
            if fnmatch.fnmatchcase(clean, pat) or any(
                fnmatch.fnmatchcase(part, pat) for part in parts
            ):
                return True
        else:
            if fnmatch.fnmatchcase(clean, pat) or posix_path.match(pat):
                return True
            if pat.startswith("**/") and fnmatch.fnmatchcase(clean, pat[3:]):
                return True
            if pat.endswith("/**"):
                prefix = pat[:-3]
                if clean == prefix or clean.startswith(prefix + "/"):
                    return True
    return False


def _is_test_filename(filename: str) -> bool:
    return filename.startswith("test_") and filename.endswith(".py")


def _discover_py_files(
    roots: Sequence[Path],
    ignore_globs: Sequence[str],
    want_tests: bool,
) -> list[tuple[Path, Path]]:
    """Return list of (root_path, file_path) for matching .py files."""
    discovered: list[tuple[Path, Path]] = []
    seen: set[Path] = set()

    for root in roots:
        resolved_root = root.resolve()
        if resolved_root.is_file():
            if resolved_root.suffix == ".py":
                is_test = _is_test_filename(resolved_root.name)
                if is_test == want_tests and resolved_root not in seen:
                    seen.add(resolved_root)
                    discovered.append((resolved_root.parent, resolved_root))
            continue

        if not resolved_root.is_dir():
            continue

        for dirpath, dirnames, filenames in os.walk(resolved_root, topdown=True):
            cur_dir = Path(dirpath)
            rel_dir = cur_dir.relative_to(resolved_root).as_posix()

            kept_dirs: list[str] = []
            for d in sorted(dirnames):
                rel_d = d if rel_dir == "." else f"{rel_dir}/{d}"
                if not is_ignored(rel_d, ignore_globs):
                    kept_dirs.append(d)
            dirnames[:] = kept_dirs

            for fname in sorted(filenames):
                if not fname.endswith(".py"):
                    continue
                is_test = _is_test_filename(fname)
                if is_test != want_tests:
                    continue
                rel_f = fname if rel_dir == "." else f"{rel_dir}/{fname}"
                if is_ignored(rel_f, ignore_globs):
                    continue
                full_path = cur_dir / fname
                if full_path not in seen:
                    seen.add(full_path)
                    discovered.append((resolved_root, full_path))

    return discovered


def _path_to_module(root: Path, file_path: Path) -> str:
    rel = file_path.relative_to(root)
    parts = list(rel.with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    if not parts:
        return file_path.stem
    return ".".join(parts)


def _extract_dunder_all(tree: ast.Module) -> set[str] | None:
    """Return explicit string names from module-level __all__ if statically defined."""
    for node in tree.body:
        if isinstance(node, ast.Assign):
            targets = [t.id for t in node.targets if isinstance(t, ast.Name)]
            if "__all__" in targets and isinstance(
                node.value, (ast.List, ast.Tuple, ast.Set)
            ):
                names: set[str] = set()
                for elt in node.value.elts:
                    if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                        names.add(elt.value)
                    else:
                        return None
                return names
    return None


def parse_source_module(root: Path, file_path: Path, display_root: Path) -> ModuleInfo | None:
    """Parse a Python source file and extract its public functions and classes."""
    try:
        rel_display = file_path.relative_to(display_root).as_posix()
    except ValueError:
        rel_display = file_path.as_posix()

    mod_name = _path_to_module(root, file_path)

    try:
        source = file_path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(file_path))
    except (OSError, UnicodeDecodeError, SyntaxError) as exc:
        return ModuleInfo(
            module=mod_name,
            path=rel_display,
            symbols=[],
            parse_error=f"{type(exc).__name__}: {exc}",
        )

    dunder_all = _extract_dunder_all(tree)
    symbols: list[SymbolInfo] = []

    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            kind = "function"
        elif isinstance(node, ast.AsyncFunctionDef):
            kind = "async_function"
        elif isinstance(node, ast.ClassDef):
            kind = "class"
        else:
            continue

        if dunder_all is not None:
            is_public = node.name in dunder_all
        else:
            is_public = not node.name.startswith("_")

        if is_public:
            symbols.append(SymbolInfo(name=node.name, kind=kind, lineno=node.lineno))

    # Skip empty __init__.py package markers that define no public symbols
    if file_path.name == "__init__.py" and not symbols:
        return None

    return ModuleInfo(module=mod_name, path=rel_display, symbols=symbols)


def _attr_chain(node: ast.AST) -> str | None:
    """Convert nested Attribute(Name('a'), 'b') into 'a.b', or None if dynamic."""
    parts: list[str] = []
    cur: ast.AST = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
        return ".".join(reversed(parts))
    return None


class _TestReferenceVisitor(ast.NodeVisitor):
    """Collects non-import Name and Attribute references in a test file."""

    def __init__(self) -> None:
        self.names: set[str] = set()
        self.attrs: set[tuple[str, str]] = set()

    def visit_Import(self, node: ast.Import) -> None:
        return

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        return

    def visit_Name(self, node: ast.Name) -> None:
        self.names.add(node.id)

    def visit_Attribute(self, node: ast.Attribute) -> None:
        base = _attr_chain(node.value)
        if base is not None:
            self.attrs.add((base, node.attr))
        self.generic_visit(node)


def parse_test_file(file_path: Path, display_root: Path) -> TestFileInfo:
    """Parse a test_*.py file and extract imported modules and symbol references."""
    try:
        rel_display = file_path.relative_to(display_root).as_posix()
    except ValueError:
        rel_display = file_path.as_posix()

    info = TestFileInfo(path=rel_display)
    try:
        source = file_path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(file_path))
    except (OSError, UnicodeDecodeError, SyntaxError) as exc:
        info.parse_error = f"{type(exc).__name__}: {exc}"
        return info

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                info.imported_modules.add(alias.name)
                local = alias.asname or alias.name.split(".")[0]
                if alias.asname:
                    info.aliases[local] = (alias.name, None)
                else:
                    info.aliases[alias.name] = (alias.name, None)
        elif isinstance(node, ast.ImportFrom):
            if node.module is None:
                continue
            mod = node.module
            info.imported_modules.add(mod)
            for alias in node.names:
                if alias.name == "*":
                    continue
                local = alias.asname or alias.name
                info.aliases[local] = (mod, alias.name)
                # Also allow `from pkg import submod`
                info.imported_modules.add(f"{mod}.{alias.name}")

    visitor = _TestReferenceVisitor()
    visitor.visit(tree)
    info.referenced_names = visitor.names
    info.referenced_attrs = visitor.attrs
    return info


def _modules_match(source_module: str, imported_module: str) -> bool:
    """Return True if imported_module refers to source_module (exact or package-relative)."""
    if source_module == imported_module:
        return True
    if source_module.endswith("." + imported_module):
        return True
    if imported_module.endswith("." + source_module):
        return True
    return False


def _is_symbol_tested(
    source_module: str,
    symbol_name: str,
    test_info: TestFileInfo,
) -> bool:
    """Return True if symbol_name from source_module is referenced in test_info."""
    # 1. Direct or aliased `from <mod> import <symbol> [as <local>]`
    for local_name, (imp_mod, orig_sym) in test_info.aliases.items():
        if orig_sym == symbol_name and _modules_match(source_module, imp_mod):
            if local_name in test_info.referenced_names:
                return True
            if any(base == local_name for base, _ in test_info.referenced_attrs):
                return True

    # 2. Attribute access `<mod_or_alias>.<symbol>`
    for base, attr in test_info.referenced_attrs:
        if attr != symbol_name:
            continue
        if _modules_match(source_module, base):
            return True
        if base in test_info.aliases:
            imp_mod, orig_sym = test_info.aliases[base]
            if orig_sym is None and _modules_match(source_module, imp_mod):
                return True
            if orig_sym is not None and _modules_match(
                source_module, f"{imp_mod}.{orig_sym}"
            ):
                return True

    # 3. Package-level re-export: `from pkg import Symbol` where source_module is `pkg.sub`
    for local_name, (imp_mod, orig_sym) in test_info.aliases.items():
        if orig_sym == symbol_name and source_module.startswith(imp_mod + "."):
            if local_name in test_info.referenced_names:
                return True

    return False


def run_audit(
    src_paths: Sequence[Path],
    test_paths: Sequence[Path] | None = None,
    ignore_globs: Sequence[str] = (),
    use_default_ignores: bool = True,
    display_root: Path | None = None,
) -> AuditReport:
    """Scan source and test trees and return an AuditReport."""
    effective_ignores: list[str] = []
    if use_default_ignores:
        effective_ignores.extend(DEFAULT_IGNORES)
    effective_ignores.extend(ignore_globs)

    effective_test_paths = list(test_paths) if test_paths else list(src_paths)
    base_display = (display_root or Path.cwd()).resolve()

    source_files = _discover_py_files(src_paths, effective_ignores, want_tests=False)
    test_files = _discover_py_files(
        effective_test_paths, effective_ignores, want_tests=True
    )

    warnings: list[str] = []
    parsed_modules: list[ModuleInfo] = []
    for root, fpath in source_files:
        mod_info = parse_source_module(root, fpath, base_display)
        if mod_info is None:
            continue
        if mod_info.parse_error:
            warnings.append(f"Skipped {mod_info.path}: {mod_info.parse_error}")
            continue
        parsed_modules.append(mod_info)

    parsed_tests: list[TestFileInfo] = []
    for _, fpath in test_files:
        t_info = parse_test_file(fpath, base_display)
        if t_info.parse_error:
            warnings.append(f"Test parse warning {t_info.path}: {t_info.parse_error}")
        parsed_tests.append(t_info)

    module_gaps: list[ModuleGap] = []
    for mod in parsed_modules:
        matching_tests: list[str] = []
        for t in parsed_tests:
            if any(_modules_match(mod.module, imp) for imp in t.imported_modules):
                matching_tests.append(t.path)

        tested_syms: list[SymbolInfo] = []
        untested_syms: list[SymbolInfo] = []
        for sym in mod.symbols:
            if any(_is_symbol_tested(mod.module, sym.name, t) for t in parsed_tests):
                tested_syms.append(sym)
            else:
                untested_syms.append(sym)

        module_gaps.append(
            ModuleGap(
                module=mod.module,
                path=mod.path,
                test_files=sorted(matching_tests),
                total_symbols=len(mod.symbols),
                tested_symbols=tested_syms,
                untested_symbols=untested_syms,
            )
        )

    return AuditReport(
        modules=module_gaps,
        test_files_scanned=len(parsed_tests),
        warnings=warnings,
    )
