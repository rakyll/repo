"""AST and token-based type-hint coverage analyzer."""

from __future__ import annotations

import ast
import io
import os
import re
import tokenize
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

TYPE_IGNORE_RE = re.compile(r"#\s*type:\s*ignore\b(?:\[[^\]]*\])?")
IGNORED_DIRS = frozenset({".git", "__pycache__", ".venv", "venv", ".mypy_cache", ".pytest_cache"})


@dataclass(frozen=True)
class MissingParam:
    lineno: int
    function: str
    parameter: str


@dataclass(frozen=True)
class MissingReturn:
    lineno: int
    function: str


@dataclass(frozen=True)
class AnyUsage:
    lineno: int
    col_offset: int
    detail: str


@dataclass(frozen=True)
class TypeIgnoreComment:
    lineno: int
    comment: str


@dataclass
class FileReport:
    path: str
    total_params: int = 0
    typed_params: int = 0
    total_returns: int = 0
    typed_returns: int = 0
    missing_params: list[MissingParam] = field(default_factory=list)
    missing_returns: list[MissingReturn] = field(default_factory=list)
    any_usages: list[AnyUsage] = field(default_factory=list)
    type_ignores: list[TypeIgnoreComment] = field(default_factory=list)

    @property
    def total_annotations(self) -> int:
        return self.total_params + self.total_returns

    @property
    def typed_annotations(self) -> int:
        return self.typed_params + self.typed_returns

    @property
    def coverage_percent(self) -> float:
        if self.total_annotations == 0:
            return 100.0
        return round((self.typed_annotations / self.total_annotations) * 100.0, 2)

    def to_dict(self) -> dict[str, object]:
        return {
            "path": self.path,
            "total_params": self.total_params,
            "typed_params": self.typed_params,
            "total_returns": self.total_returns,
            "typed_returns": self.typed_returns,
            "total_annotations": self.total_annotations,
            "typed_annotations": self.typed_annotations,
            "coverage_percent": self.coverage_percent,
            "missing_params": [
                {"lineno": m.lineno, "function": m.function, "parameter": m.parameter}
                for m in self.missing_params
            ],
            "missing_returns": [
                {"lineno": m.lineno, "function": m.function}
                for m in self.missing_returns
            ],
            "any_usages": [
                {"lineno": a.lineno, "col_offset": a.col_offset, "detail": a.detail}
                for a in self.any_usages
            ],
            "type_ignores": [
                {"lineno": t.lineno, "comment": t.comment}
                for t in self.type_ignores
            ],
        }


@dataclass
class PackageReport:
    files: list[FileReport] = field(default_factory=list)

    @property
    def total_params(self) -> int:
        return sum(f.total_params for f in self.files)

    @property
    def typed_params(self) -> int:
        return sum(f.typed_params for f in self.files)

    @property
    def total_returns(self) -> int:
        return sum(f.total_returns for f in self.files)

    @property
    def typed_returns(self) -> int:
        return sum(f.typed_returns for f in self.files)

    @property
    def total_annotations(self) -> int:
        return self.total_params + self.total_returns

    @property
    def typed_annotations(self) -> int:
        return self.typed_params + self.typed_returns

    @property
    def any_count(self) -> int:
        return sum(len(f.any_usages) for f in self.files)

    @property
    def type_ignore_count(self) -> int:
        return sum(len(f.type_ignores) for f in self.files)

    @property
    def coverage_percent(self) -> float:
        if self.total_annotations == 0:
            return 100.0
        return round((self.typed_annotations / self.total_annotations) * 100.0, 2)

    def to_dict(self) -> dict[str, object]:
        return {
            "summary": {
                "files_analyzed": len(self.files),
                "total_params": self.total_params,
                "typed_params": self.typed_params,
                "total_returns": self.total_returns,
                "typed_returns": self.typed_returns,
                "total_annotations": self.total_annotations,
                "typed_annotations": self.typed_annotations,
                "coverage_percent": self.coverage_percent,
                "any_count": self.any_count,
                "type_ignore_count": self.type_ignore_count,
            },
            "files": [f.to_dict() for f in self.files],
        }


def _is_staticmethod(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    for dec in node.decorator_list:
        if isinstance(dec, ast.Name) and dec.id == "staticmethod":
            return True
    return False


class _TypeAuditVisitor(ast.NodeVisitor):
    def __init__(self, report: FileReport) -> None:
        self.report = report
        self._scope_stack: list[tuple[str, str]] = []  # ("class"|"func", name)

    def _qualname(self, name: str) -> str:
        if not self._scope_stack:
            return name
        return ".".join(item[1] for item in self._scope_stack) + f".{name}"

    def _in_class_body(self) -> bool:
        return bool(self._scope_stack) and self._scope_stack[-1][0] == "class"

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._scope_stack.append(("class", node.name))
        self.generic_visit(node)
        self._scope_stack.pop()

    def _visit_function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        qualname = self._qualname(node.name)
        is_method = self._in_class_body() and not _is_staticmethod(node)

        all_pos = list(node.args.posonlyargs) + list(node.args.args)
        params_to_check: list[ast.arg] = []
        for idx, arg in enumerate(all_pos):
            if idx == 0 and is_method and arg.arg in ("self", "cls"):
                continue
            params_to_check.append(arg)

        params_to_check.extend(node.args.kwonlyargs)
        if node.args.vararg is not None:
            params_to_check.append(node.args.vararg)
        if node.args.kwarg is not None:
            params_to_check.append(node.args.kwarg)

        for arg in params_to_check:
            self.report.total_params += 1
            if arg.annotation is not None:
                self.report.typed_params += 1
            else:
                self.report.missing_params.append(
                    MissingParam(lineno=arg.lineno, function=qualname, parameter=arg.arg)
                )

        self.report.total_returns += 1
        if node.returns is not None:
            self.report.typed_returns += 1
        else:
            self.report.missing_returns.append(
                MissingReturn(lineno=node.lineno, function=qualname)
            )

        self._scope_stack.append(("func", node.name))
        self.generic_visit(node)
        self._scope_stack.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_function(node)

    def visit_Name(self, node: ast.Name) -> None:
        if node.id == "Any":
            self.report.any_usages.append(
                AnyUsage(lineno=node.lineno, col_offset=node.col_offset, detail="Any")
            )
        self.generic_visit(node)

    def visit_Attribute(self, node: ast.Attribute) -> None:
        if (
            node.attr == "Any"
            and isinstance(node.value, ast.Name)
            and node.value.id in ("typing", "typing_extensions")
        ):
            self.report.any_usages.append(
                AnyUsage(
                    lineno=node.lineno,
                    col_offset=node.col_offset,
                    detail=f"{node.value.id}.Any",
                )
            )
            return  # Avoid double-counting if inner Name were somehow Any
        self.generic_visit(node)


def _find_type_ignores(source: str) -> list[TypeIgnoreComment]:
    comments: list[TypeIgnoreComment] = []
    try:
        tokens = tokenize.generate_tokens(io.StringIO(source).readline)
        for tok_type, tok_string, start, _, _ in tokens:
            if tok_type == tokenize.COMMENT and TYPE_IGNORE_RE.search(tok_string):
                comments.append(TypeIgnoreComment(lineno=start[0], comment=tok_string.strip()))
    except tokenize.TokenError:
        # Fallback if a file has an unclosed token at EOF; AST parse will raise SyntaxError anyway
        pass
    return comments


def analyze_source(source: str, path: str = "<string>") -> FileReport:
    """Analyze Python source code string and return a FileReport."""
    tree = ast.parse(source, filename=path)
    report = FileReport(path=path)
    visitor = _TypeAuditVisitor(report)
    visitor.visit(tree)
    report.type_ignores = _find_type_ignores(source)
    return report


def analyze_file(filepath: str | Path) -> FileReport:
    """Read and analyze a single Python file."""
    path_str = str(filepath)
    with open(path_str, "r", encoding="utf-8") as fh:
        source = fh.read()
    return analyze_source(source, path=path_str)


def discover_python_files(paths: Iterable[str | Path]) -> list[Path]:
    """Discover Python files from one or more file/directory paths."""
    discovered: list[Path] = []
    seen: set[Path] = set()

    for raw_path in paths:
        p = Path(raw_path)
        if not p.exists():
            raise FileNotFoundError(f"Path does not exist: {raw_path}")
        if p.is_file():
            if p.suffix == ".py":
                resolved = p.resolve()
                if resolved not in seen:
                    seen.add(resolved)
                    discovered.append(p)
        elif p.is_dir():
            for root, dirs, files in os.walk(p):
                dirs[:] = sorted(d for d in dirs if d not in IGNORED_DIRS and not d.startswith("."))
                for fname in sorted(files):
                    if fname.endswith(".py"):
                        fpath = Path(root) / fname
                        resolved = fpath.resolve()
                        if resolved not in seen:
                            seen.add(resolved)
                            discovered.append(fpath)
    return discovered


def analyze_paths(paths: Iterable[str | Path]) -> PackageReport:
    """Analyze all Python files found under the given paths."""
    files = discover_python_files(paths)
    package_report = PackageReport()
    for fpath in files:
        package_report.files.append(analyze_file(fpath))
    return package_report
