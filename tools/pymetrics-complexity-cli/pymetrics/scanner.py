"""AST-based scanner and complexity metrics calculator for Python files."""

from __future__ import annotations

import ast
import fnmatch
import os
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Sequence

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

_NESTING_NODES: tuple[type[ast.AST], ...] = tuple(
    node_cls
    for node_cls in (
        ast.If,
        ast.For,
        ast.AsyncFor,
        ast.While,
        ast.With,
        ast.AsyncWith,
        ast.Try,
        getattr(ast, "TryStar", None),
        getattr(ast, "Match", None),
    )
    if node_cls is not None
)

_MATCH_CASE_CLS: type[ast.AST] | None = getattr(ast, "match_case", None)


@dataclass(frozen=True)
class Thresholds:
    """Configurable upper-bound thresholds for function metrics."""

    max_cc: int = 10
    max_depth: int = 4
    max_params: int = 5
    max_loc: int = 50


@dataclass(frozen=True)
class FunctionMetrics:
    """Measured complexity metrics for a single Python function or method."""

    file: str
    name: str
    kind: str  # "function" | "async_function"
    lineno: int
    end_lineno: int
    cc: int
    max_depth: int
    params: int
    loc: int
    exceeded: list[str] = field(default_factory=list)


@dataclass
class MetricsReport:
    """Aggregated complexity audit report across all scanned Python files."""

    files_scanned: int
    functions: list[FunctionMetrics]
    thresholds: Thresholds
    warnings: list[str] = field(default_factory=list)

    @property
    def findings(self) -> list[FunctionMetrics]:
        return [fn for fn in self.functions if fn.exceeded]

    @property
    def total_functions(self) -> int:
        return len(self.functions)

    @property
    def violations_count(self) -> int:
        return len(self.findings)

    @property
    def passed(self) -> bool:
        return self.violations_count == 0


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


def _display_path(file_path: Path, base_display: Path) -> str:
    resolved = file_path.resolve()
    try:
        return resolved.relative_to(base_display).as_posix()
    except ValueError:
        return file_path.as_posix()


def _discover_py_files(
    roots: Sequence[Path],
    ignore_globs: Sequence[str],
    base_display: Path,
) -> list[Path]:
    """Discover .py files under roots, respecting ignore_globs."""
    discovered: list[Path] = []
    seen_resolved: set[Path] = set()

    for root in roots:
        if root.is_file():
            if root.suffix == ".py":
                rel = _display_path(root, base_display)
                if not is_ignored(rel, ignore_globs):
                    resolved = root.resolve()
                    if resolved not in seen_resolved:
                        seen_resolved.add(resolved)
                        discovered.append(root)
            continue

        if not root.is_dir():
            continue

        root_resolved = root.resolve()
        for dirpath, dirnames, filenames in os.walk(root):
            dir_path = Path(dirpath)
            try:
                rel_dir = dir_path.resolve().relative_to(root_resolved).as_posix()
            except ValueError:
                rel_dir = ""

            kept_dirs: list[str] = []
            for dname in sorted(dirnames):
                rel_sub = dname if rel_dir in ("", ".") else f"{rel_dir}/{dname}"
                if not is_ignored(rel_sub, ignore_globs):
                    kept_dirs.append(dname)
            dirnames[:] = kept_dirs

            for fname in sorted(filenames):
                if not fname.endswith(".py"):
                    continue
                rel_file = fname if rel_dir in ("", ".") else f"{rel_dir}/{fname}"
                if is_ignored(rel_file, ignore_globs):
                    continue
                fpath = dir_path / fname
                disp = _display_path(fpath, base_display)
                if is_ignored(disp, ignore_globs):
                    continue
                resolved = fpath.resolve()
                if resolved not in seen_resolved:
                    seen_resolved.add(resolved)
                    discovered.append(fpath)

    discovered.sort(key=lambda p: _display_path(p, base_display))
    return discovered


class _CCVisitor(ast.NodeVisitor):
    """Compute McCabe cyclomatic complexity for a single function body."""

    def __init__(self) -> None:
        self.complexity = 1

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        return  # Do not descend into nested functions

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        return

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        return

    def visit_If(self, node: ast.If) -> None:
        self.complexity += 1
        self.generic_visit(node)

    def visit_For(self, node: ast.For) -> None:
        self.complexity += 1
        self.generic_visit(node)

    def visit_AsyncFor(self, node: ast.AsyncFor) -> None:
        self.complexity += 1
        self.generic_visit(node)

    def visit_While(self, node: ast.While) -> None:
        self.complexity += 1
        self.generic_visit(node)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        self.complexity += 1
        self.generic_visit(node)

    def visit_IfExp(self, node: ast.IfExp) -> None:
        self.complexity += 1
        self.generic_visit(node)

    def visit_BoolOp(self, node: ast.BoolOp) -> None:
        if len(node.values) > 1:
            self.complexity += len(node.values) - 1
        self.generic_visit(node)

    def visit_comprehension(self, node: ast.comprehension) -> None:
        self.complexity += len(node.ifs)
        self.generic_visit(node)

    def generic_visit(self, node: ast.AST) -> None:
        if _MATCH_CASE_CLS is not None and isinstance(node, _MATCH_CASE_CLS):
            self.complexity += 1
        super().generic_visit(node)


def compute_cyclomatic_complexity(
    func_node: ast.FunctionDef | ast.AsyncFunctionDef,
) -> int:
    """Return McCabe cyclomatic complexity for a function AST node."""
    visitor = _CCVisitor()
    for stmt in func_node.body:
        visitor.visit(stmt)
    return visitor.complexity


def _max_depth_in_node(node: ast.AST, current_depth: int) -> int:
    """Recursively compute max nesting depth without entering nested scopes."""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return current_depth

    if isinstance(node, ast.If):
        inner_depth = current_depth + 1
        best = inner_depth
        best = max(best, _max_depth_in_node(node.test, current_depth))
        for stmt in node.body:
            best = max(best, _max_depth_in_node(stmt, inner_depth))
        if len(node.orelse) == 1 and isinstance(node.orelse[0], ast.If):
            # Treat `elif` as the same nesting level as its parent `if`.
            best = max(best, _max_depth_in_node(node.orelse[0], current_depth))
        else:
            for stmt in node.orelse:
                best = max(best, _max_depth_in_node(stmt, inner_depth))
        return best

    if isinstance(node, _NESTING_NODES):
        inner_depth = current_depth + 1
        best = inner_depth
        for child in ast.iter_child_nodes(node):
            best = max(best, _max_depth_in_node(child, inner_depth))
        return best

    best = current_depth
    for child in ast.iter_child_nodes(node):
        best = max(best, _max_depth_in_node(child, current_depth))
    return best


def compute_max_nesting_depth(
    func_node: ast.FunctionDef | ast.AsyncFunctionDef,
) -> int:
    """Return maximum control-flow nesting depth inside a function body."""
    best = 0
    for stmt in func_node.body:
        best = max(best, _max_depth_in_node(stmt, 0))
    return best


def count_parameters(func_node: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    """Count total parameters declared in a function signature."""
    args = func_node.args
    return (
        len(args.posonlyargs)
        + len(args.args)
        + len(args.kwonlyargs)
        + (1 if args.vararg else 0)
        + (1 if args.kwarg else 0)
    )


def count_function_loc(func_node: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    """Return line span (LOC) of a function definition."""
    if func_node.end_lineno is not None and func_node.end_lineno >= func_node.lineno:
        return func_node.end_lineno - func_node.lineno + 1
    return 1


def _collect_functions(
    node: ast.AST,
    file_label: str,
    thresholds: Thresholds,
    scope_parts: list[str],
    out: list[FunctionMetrics],
) -> None:
    """Walk AST in source order and collect metrics for every function/method."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, ast.ClassDef):
            _collect_functions(
                child,
                file_label,
                thresholds,
                [*scope_parts, child.name],
                out,
            )
        elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            qualname = ".".join([*scope_parts, child.name])
            kind = (
                "async_function"
                if isinstance(child, ast.AsyncFunctionDef)
                else "function"
            )
            cc = compute_cyclomatic_complexity(child)
            max_depth = compute_max_nesting_depth(child)
            params = count_parameters(child)
            loc = count_function_loc(child)

            exceeded: list[str] = []
            if cc > thresholds.max_cc:
                exceeded.append("cc")
            if max_depth > thresholds.max_depth:
                exceeded.append("max_depth")
            if params > thresholds.max_params:
                exceeded.append("params")
            if loc > thresholds.max_loc:
                exceeded.append("loc")

            out.append(
                FunctionMetrics(
                    file=file_label,
                    name=qualname,
                    kind=kind,
                    lineno=child.lineno,
                    end_lineno=child.end_lineno or child.lineno,
                    cc=cc,
                    max_depth=max_depth,
                    params=params,
                    loc=loc,
                    exceeded=exceeded,
                )
            )
            _collect_functions(
                child,
                file_label,
                thresholds,
                [*scope_parts, child.name, "<locals>"],
                out,
            )
        else:
            _collect_functions(child, file_label, thresholds, scope_parts, out)


def analyze_file(
    file_path: Path,
    thresholds: Thresholds,
    base_display: Path,
) -> tuple[list[FunctionMetrics], str | None]:
    """Parse a single Python file and return its function metrics and optional warning."""
    label = _display_path(file_path, base_display)
    try:
        source = file_path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=label)
    except (OSError, UnicodeDecodeError, SyntaxError) as exc:
        return [], f"Skipped {label}: {exc}"

    functions: list[FunctionMetrics] = []
    _collect_functions(tree, label, thresholds, [], functions)
    return functions, None


def run_audit(
    paths: Sequence[Path],
    thresholds: Thresholds | None = None,
    ignore_globs: Sequence[str] = (),
    use_default_ignores: bool = True,
    display_root: Path | None = None,
) -> MetricsReport:
    """Scan Python files under paths and return a MetricsReport."""
    effective_thresholds = thresholds or Thresholds()
    effective_ignores: list[str] = []
    if use_default_ignores:
        effective_ignores.extend(DEFAULT_IGNORES)
    effective_ignores.extend(ignore_globs)

    base_display = (display_root or Path.cwd()).resolve()
    py_files = _discover_py_files(paths, effective_ignores, base_display)

    all_functions: list[FunctionMetrics] = []
    warnings: list[str] = []
    files_scanned = 0

    for fpath in py_files:
        funcs, warning = analyze_file(fpath, effective_thresholds, base_display)
        if warning:
            warnings.append(warning)
            continue
        files_scanned += 1
        all_functions.extend(funcs)

    return MetricsReport(
        files_scanned=files_scanned,
        functions=all_functions,
        thresholds=effective_thresholds,
        warnings=warnings,
    )
