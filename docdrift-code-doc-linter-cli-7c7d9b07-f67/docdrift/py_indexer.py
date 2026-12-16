"""AST-based indexer for Python symbols and argparse CLI flags."""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from .ignore import is_ignored


@dataclass
class RepoIndex:
    """Symbols and CLI flags discovered in a repository's Python files."""

    long_flags: set[str] = field(default_factory=set)
    short_flags: set[str] = field(default_factory=set)
    qualified_symbols: set[str] = field(default_factory=set)
    unqualified_symbols: set[str] = field(default_factory=set)
    modules: set[str] = field(default_factory=set)
    top_level_packages: set[str] = field(default_factory=set)
    python_files_scanned: int = 0

    def has_symbol(self, symbol: str) -> bool:
        """Check whether *symbol* (qualified or unqualified) exists in the AST index."""
        clean = symbol.strip()
        if not clean:
            return False
        if clean in self.qualified_symbols or clean in self.modules:
            return True
        if "." not in clean and clean in self.unqualified_symbols:
            return True
        # Support suffix match for Class.method when module prefix is omitted
        if "." in clean:
            for q in self.qualified_symbols:
                if q == clean or q.endswith("." + clean):
                    return True
        return False

    def is_repo_module_or_package(self, name: str) -> bool:
        """Return True if *name* starts with a known repo top-level package or module."""
        root = name.split(".", 1)[0]
        return root in self.top_level_packages or name in self.modules


def _module_name_for_path(rel_path: Path) -> str:
    parts = list(rel_path.with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _is_boolean_optional_action(node: ast.Call) -> bool:
    for kw in node.keywords:
        if kw.arg == "action":
            val = kw.value
            if isinstance(val, ast.Name) and val.id == "BooleanOptionalAction":
                return True
            if isinstance(val, ast.Attribute) and val.attr == "BooleanOptionalAction":
                return True
    return False


class _AstSymbolVisitor(ast.NodeVisitor):
    def __init__(self, module_name: str, index: RepoIndex) -> None:
        self.index = index
        self.scope: list[str] = [module_name] if module_name else []
        self.class_depth = 0

    def _record(self, name: str) -> None:
        self.index.unqualified_symbols.add(name)
        if self.scope:
            self.index.qualified_symbols.add(".".join([*self.scope, name]))
        else:
            self.index.qualified_symbols.add(name)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._record(node.name)
        self.scope.append(node.name)
        self.class_depth += 1
        self.generic_visit(node)
        self.class_depth -= 1
        self.scope.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._record(node.name)
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._record(node.name)
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()

    def visit_Assign(self, node: ast.Assign) -> None:
        # Record module-level and class-level variables/constants
        if len(self.scope) <= 1 or self.class_depth > 0:
            for target in node.targets:
                if isinstance(target, ast.Name):
                    self._record(target.id)
        self.generic_visit(node)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        if (len(self.scope) <= 1 or self.class_depth > 0) and isinstance(node.target, ast.Name):
            self._record(node.target.id)
        self.generic_visit(node)

    def visit_Import(self, node: ast.Import) -> None:
        if len(self.scope) <= 1:
            for alias in node.names:
                bound = alias.asname or alias.name.split(".", 1)[0]
                self._record(bound)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if len(self.scope) <= 1:
            for alias in node.names:
                if alias.name != "*":
                    bound = alias.asname or alias.name
                    self._record(bound)

    def visit_Call(self, node: ast.Call) -> None:
        if isinstance(node.func, ast.Attribute) and node.func.attr == "add_argument":
            bool_opt = _is_boolean_optional_action(node)
            for arg in node.args:
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    opt = arg.value
                    if opt.startswith("--") and len(opt) > 2:
                        self.index.long_flags.add(opt)
                        if bool_opt and not opt.startswith("--no-"):
                            self.index.long_flags.add("--no-" + opt[2:])
                    elif opt.startswith("-") and len(opt) == 2:
                        self.index.short_flags.add(opt)
        self.generic_visit(node)


def index_repository(root: Path, ignore_globs: Iterable[str] = ()) -> RepoIndex:
    """Walk Python files under *root* and build a :class:`RepoIndex`."""
    index = RepoIndex()
    ignore_list = list(ignore_globs)

    for py_path in sorted(root.rglob("*.py")):
        rel_path = py_path.relative_to(root)
        rel_posix = rel_path.as_posix()
        if is_ignored(rel_posix, ignore_list):
            continue

        try:
            source = py_path.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=rel_posix)
        except (OSError, UnicodeDecodeError, SyntaxError):
            continue

        index.python_files_scanned += 1
        mod_name = _module_name_for_path(rel_path)
        if mod_name:
            index.modules.add(mod_name)
            index.top_level_packages.add(mod_name.split(".", 1)[0])

        visitor = _AstSymbolVisitor(mod_name, index)
        visitor.visit(tree)

    return index
