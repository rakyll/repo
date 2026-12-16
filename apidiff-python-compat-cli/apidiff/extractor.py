"""AST-based public API extractor for Python modules and package trees."""

from __future__ import annotations

import ast
import os
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

from apidiff.model import (
    ModuleAPI,
    PackageAPI,
    ParamInfo,
    ParamKind,
    SignatureInfo,
    SymbolInfo,
)

IGNORED_DIRS = frozenset({
    "__pycache__",
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    ".tox",
    ".nox",
    ".mypy_cache",
    ".pytest_cache",
    "node_modules",
    "build",
    "dist",
})


def _is_dunder(name: str) -> bool:
    return len(name) > 4 and name.startswith("__") and name.endswith("__")


def _is_public_name(name: str, include_private: bool = False) -> bool:
    if include_private:
        return True
    if _is_dunder(name):
        return True
    return not name.startswith("_")


def _unparse_optional(node: Optional[ast.AST]) -> Optional[str]:
    if node is None:
        return None
    return ast.unparse(node)


def _extract_signature(
    func_node: ast.FunctionDef | ast.AsyncFunctionDef,
    is_method: bool = False,
) -> SignatureInfo:
    args = func_node.args
    is_staticmethod = any(
        (isinstance(d, ast.Name) and d.id == "staticmethod")
        or (isinstance(d, ast.Attribute) and d.attr == "staticmethod")
        for d in func_node.decorator_list
    )

    params: List[ParamInfo] = []

    # Positional-only + positional-or-keyword share `args.defaults` aligned to the right.
    pos_all = list(args.posonlyargs) + list(args.args)
    num_pos = len(pos_all)
    num_defaults = len(args.defaults)
    first_default_idx = num_pos - num_defaults

    for idx, arg in enumerate(pos_all):
        kind: ParamKind = "positional_only" if idx < len(args.posonlyargs) else "positional_or_keyword"
        if idx >= first_default_idx:
            default_node = args.defaults[idx - first_default_idx]
            has_default = True
            default_repr = ast.unparse(default_node)
        else:
            has_default = False
            default_repr = None

        params.append(
            ParamInfo(
                name=arg.arg,
                kind=kind,
                has_default=has_default,
                default_repr=default_repr,
                annotation=_unparse_optional(arg.annotation),
            )
        )

    # Strip implicit `self` / `cls` for instance and class methods.
    if is_method and not is_staticmethod and params and params[0].kind in ("positional_only", "positional_or_keyword"):
        params = params[1:]

    if args.vararg is not None:
        params.append(
            ParamInfo(
                name=args.vararg.arg,
                kind="var_positional",
                has_default=False,
                default_repr=None,
                annotation=_unparse_optional(args.vararg.annotation),
            )
        )

    for arg, default_node in zip(args.kwonlyargs, args.kw_defaults):
        has_default = default_node is not None
        params.append(
            ParamInfo(
                name=arg.arg,
                kind="keyword_only",
                has_default=has_default,
                default_repr=_unparse_optional(default_node),
                annotation=_unparse_optional(arg.annotation),
            )
        )

    if args.kwarg is not None:
        params.append(
            ParamInfo(
                name=args.kwarg.arg,
                kind="var_keyword",
                has_default=False,
                default_repr=None,
                annotation=_unparse_optional(args.kwarg.annotation),
            )
        )

    return SignatureInfo(
        params=tuple(params),
        is_async=isinstance(func_node, ast.AsyncFunctionDef),
        return_annotation=_unparse_optional(func_node.returns),
    )


def _extract_dunder_all(tree: ast.Module) -> Optional[Set[str]]:
    """Extract static string literals from module-level `__all__` if present."""
    for node in tree.body:
        value_node: Optional[ast.AST] = None
        if isinstance(node, ast.Assign):
            if any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets):
                value_node = node.value
        elif isinstance(node, ast.AnnAssign):
            if isinstance(node.target, ast.Name) and node.target.id == "__all__":
                value_node = node.value

        if isinstance(value_node, (ast.List, ast.Tuple, ast.Set)):
            names: Set[str] = set()
            all_strings = True
            for elt in value_node.elts:
                if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                    names.add(elt.value)
                else:
                    all_strings = False
            if all_strings:
                return names
    return None


def _extract_targets_from_assign(node: ast.Assign | ast.AnnAssign) -> List[Tuple[str, Optional[str], Optional[str]]]:
    """Return list of (name, value_repr, annotation) for simple Name assignments."""
    results: List[Tuple[str, Optional[str], Optional[str]]] = []
    if isinstance(node, ast.Assign):
        val_repr = ast.unparse(node.value)
        for target in node.targets:
            if isinstance(target, ast.Name):
                results.append((target.id, val_repr, None))
    elif isinstance(node, ast.AnnAssign):
        if isinstance(node.target, ast.Name):
            val_repr = _unparse_optional(node.value)
            ann_repr = ast.unparse(node.annotation)
            results.append((node.target.id, val_repr, ann_repr))
    return results


def _extract_class(class_node: ast.ClassDef, include_private: bool = False) -> SymbolInfo:
    members: Dict[str, SymbolInfo] = {}
    for stmt in class_node.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if _is_public_name(stmt.name, include_private=include_private):
                members[stmt.name] = SymbolInfo(
                    name=stmt.name,
                    kind="method",
                    signature=_extract_signature(stmt, is_method=True),
                    lineno=stmt.lineno,
                )
        elif isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            for name, val_repr, ann_repr in _extract_targets_from_assign(stmt):
                if _is_public_name(name, include_private=include_private):
                    members[name] = SymbolInfo(
                        name=name,
                        kind="constant",
                        value_repr=val_repr,
                        annotation=ann_repr,
                        lineno=stmt.lineno,
                    )
    return SymbolInfo(
        name=class_node.name,
        kind="class",
        members=members,
        lineno=class_node.lineno,
    )


def extract_module_from_source(
    source: str,
    module_name: str = "<module>",
    include_private: bool = False,
) -> ModuleAPI:
    """Parse Python source code with `ast` and extract its public ModuleAPI."""
    tree = ast.parse(source, filename=module_name)
    dunder_all = _extract_dunder_all(tree)
    has_dunder_all = dunder_all is not None

    def is_exported(name: str) -> bool:
        if include_private:
            return True
        if dunder_all is not None:
            return name in dunder_all
        return _is_public_name(name, include_private=False)

    symbols: Dict[str, SymbolInfo] = {}

    for stmt in tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if is_exported(stmt.name):
                symbols[stmt.name] = SymbolInfo(
                    name=stmt.name,
                    kind="function",
                    signature=_extract_signature(stmt, is_method=False),
                    lineno=stmt.lineno,
                )
        elif isinstance(stmt, ast.ClassDef):
            if is_exported(stmt.name):
                symbols[stmt.name] = _extract_class(stmt, include_private=include_private)
        elif isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            for name, val_repr, ann_repr in _extract_targets_from_assign(stmt):
                if name == "__all__":
                    continue
                if is_exported(name):
                    symbols[name] = SymbolInfo(
                        name=name,
                        kind="constant",
                        value_repr=val_repr,
                        annotation=ann_repr,
                        lineno=stmt.lineno,
                    )

    return ModuleAPI(name=module_name, symbols=symbols, has_dunder_all=has_dunder_all)


def _relpath_to_module_name(rel_posix_path: str) -> Optional[str]:
    """Convert a relative .py path (e.g. 'sub/util.py') to a module name ('sub.util').

    Returns None if any path segment is private (starts with '_') other than '__init__.py'.
    """
    parts = rel_posix_path.split("/")
    if not parts or not parts[-1].endswith(".py"):
        return None

    # Check privacy of directory components
    for part in parts[:-1]:
        if part.startswith("_"):
            return None

    filename = parts[-1]
    stem = filename[:-3]
    if stem == "__init__":
        if len(parts) == 1:
            return "__init__"
        return ".".join(parts[:-1])

    if stem.startswith("_"):
        return None

    return ".".join([*parts[:-1], stem])


def extract_package_from_files(
    files_map: Dict[str, str],
    root_label: str,
    include_private: bool = False,
) -> PackageAPI:
    """Extract a PackageAPI from an in-memory map of {relative_posix_path: source_text}."""
    modules: Dict[str, ModuleAPI] = {}
    for rel_path in sorted(files_map.keys()):
        norm_path = rel_path.replace("\\", "/").lstrip("./")
        if include_private:
            parts = norm_path.split("/")
            if parts[-1] == "__init__.py":
                mod_name = "__init__" if len(parts) == 1 else ".".join(parts[:-1])
            else:
                mod_name = ".".join([*parts[:-1], parts[-1][:-3]])
        else:
            mod_name = _relpath_to_module_name(norm_path)
            if mod_name is None:
                continue

        modules[mod_name] = extract_module_from_source(
            files_map[rel_path],
            module_name=mod_name,
            include_private=include_private,
        )

    return PackageAPI(root_label=root_label, modules=modules)


def extract_package_from_dir(
    path: str | os.PathLike[str],
    include_private: bool = False,
) -> PackageAPI:
    """Extract a PackageAPI from a directory tree or a single .py file."""
    target = Path(path)
    if not target.exists():
        raise FileNotFoundError(f"Path does not exist: {target}")

    if target.is_file():
        if target.suffix != ".py":
            raise ValueError(f"Expected a .py file or directory, got: {target}")
        source = target.read_text(encoding="utf-8")
        mod_name = target.stem
        return PackageAPI(
            root_label=str(target),
            modules={
                mod_name: extract_module_from_source(
                    source,
                    module_name=mod_name,
                    include_private=include_private,
                )
            },
        )

    files_map: Dict[str, str] = {}
    for dirpath, dirnames, filenames in os.walk(target):
        dirnames[:] = sorted(
            d for d in dirnames
            if d not in IGNORED_DIRS and not d.endswith(".egg-info")
        )
        for fname in sorted(filenames):
            if not fname.endswith(".py"):
                continue
            full_path = Path(dirpath) / fname
            rel_path = full_path.relative_to(target).as_posix()
            files_map[rel_path] = full_path.read_text(encoding="utf-8")

    return extract_package_from_files(
        files_map,
        root_label=str(target),
        include_private=include_private,
    )
