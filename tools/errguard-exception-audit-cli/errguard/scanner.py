"""AST scanner for Python exception-handling anti-patterns."""

from __future__ import annotations

import ast
from dataclasses import asdict, dataclass
import fnmatch
import os
from pathlib import Path
from typing import Iterable, Sequence

RULE_BARE_EXCEPT = "EG001"
RULE_SWALLOWED_EXCEPT = "EG002"
RULE_BROAD_EXCEPT = "EG003"
RULE_RAISE_WITHOUT_FROM = "EG004"

BROAD_EXCEPTION_NAMES = frozenset({"Exception", "BaseException"})
LOGGING_METHODS = frozenset(
    {
        "debug",
        "info",
        "warning",
        "warn",
        "error",
        "critical",
        "exception",
        "fatal",
        "log",
    }
)


@dataclass(frozen=True)
class Finding:
    """Represents a single exception-handling anti-pattern finding."""

    path: str
    line: int
    col: int
    rule: str
    message: str

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def _iter_handler_nodes(statements: Sequence[ast.stmt]) -> Iterable[ast.AST]:
    """Yield AST nodes within an except handler, without entering nested defs/classes."""
    stack: list[ast.AST] = list(statements)
    while stack:
        node = stack.pop()
        yield node
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        for child in ast.iter_child_nodes(node):
            stack.append(child)


def _is_broad_exception_type(expr: ast.expr | None) -> bool:
    """Return True if the except type catches Exception or BaseException."""
    if expr is None:
        return False
    if isinstance(expr, ast.Name):
        return expr.id in BROAD_EXCEPTION_NAMES
    if isinstance(expr, ast.Attribute):
        return expr.attr in BROAD_EXCEPTION_NAMES
    if isinstance(expr, ast.Tuple):
        return any(_is_broad_exception_type(elt) for elt in expr.elts)
    return False


def _is_logging_or_output_call(node: ast.Call) -> bool:
    """Return True if a Call looks like logging, warnings.warn, or print."""
    func = node.func
    if isinstance(func, ast.Name):
        return func.id == "print"
    if isinstance(func, ast.Attribute):
        if func.attr in LOGGING_METHODS:
            return True
        if (
            isinstance(func.value, ast.Name)
            and func.value.id == "warnings"
            and func.attr == "warn"
        ):
            return True
    return False


def _has_logging_or_reraise(body: Sequence[ast.stmt]) -> bool:
    """Return True if an except body logs/warns/prints or contains a raise."""
    for node in _iter_handler_nodes(body):
        if isinstance(node, ast.Raise):
            return True
        if isinstance(node, ast.Call) and _is_logging_or_output_call(node):
            return True
    return False


def _is_swallowed_body(body: Sequence[ast.stmt]) -> bool:
    """Return True if an except body consists solely of pass or continue."""
    return bool(body) and all(
        isinstance(stmt, (ast.Pass, ast.Continue)) for stmt in body
    )


def scan_source(source: str, path: str = "<string>") -> list[Finding]:
    """Scan Python source code and return sorted Finding objects."""
    tree = ast.parse(source, filename=path)
    findings: list[Finding] = []

    for node in ast.walk(tree):
        if not isinstance(node, ast.ExceptHandler):
            continue

        line = node.lineno
        col = node.col_offset + 1

        if node.type is None:
            findings.append(
                Finding(
                    path=path,
                    line=line,
                    col=col,
                    rule=RULE_BARE_EXCEPT,
                    message="Bare 'except:' catches all exceptions including SystemExit and KeyboardInterrupt",
                )
            )

        if _is_swallowed_body(node.body):
            findings.append(
                Finding(
                    path=path,
                    line=line,
                    col=col,
                    rule=RULE_SWALLOWED_EXCEPT,
                    message="Swallowed exception: except block only contains pass or continue",
                )
            )

        if _is_broad_exception_type(node.type) and not _has_logging_or_reraise(node.body):
            findings.append(
                Finding(
                    path=path,
                    line=line,
                    col=col,
                    rule=RULE_BROAD_EXCEPT,
                    message="Broad except Exception/BaseException without logging or re-raise",
                )
            )

        for inner in _iter_handler_nodes(node.body):
            if isinstance(inner, ast.Raise) and inner.exc is not None and inner.cause is None:
                findings.append(
                    Finding(
                        path=path,
                        line=inner.lineno,
                        col=inner.col_offset + 1,
                        rule=RULE_RAISE_WITHOUT_FROM,
                        message="Exception raised inside except block without 'from' clause",
                    )
                )

    findings.sort(key=lambda f: (f.path, f.line, f.col, f.rule))
    return findings


def scan_file(file_path: str | Path) -> list[Finding]:
    """Read and scan a single Python file."""
    path_obj = Path(file_path)
    source = path_obj.read_text(encoding="utf-8")
    return scan_source(source, path=str(file_path))


def _matches_ignore(path_str: str, ignore_patterns: Sequence[str]) -> bool:
    """Check if a file path matches any --ignore glob pattern."""
    if not ignore_patterns:
        return False
    norm_path = path_str.replace(os.sep, "/")
    if norm_path.startswith("./"):
        norm_path = norm_path[2:]
    basename = os.path.basename(norm_path)
    parts = norm_path.split("/")

    for pattern in ignore_patterns:
        pat = pattern.replace(os.sep, "/")
        if pat.startswith("./"):
            pat = pat[2:]
        if (
            fnmatch.fnmatch(norm_path, pat)
            or fnmatch.fnmatch(basename, pat)
            or any(fnmatch.fnmatch(part, pat.rstrip("/")) for part in parts)
        ):
            return True
    return False


def collect_python_files(
    targets: Sequence[str],
    ignore_patterns: Sequence[str] = (),
) -> list[str]:
    """Collect Python files from target paths, applying ignore globs."""
    collected: list[str] = []
    seen: set[str] = set()

    for target in targets:
        target_path = Path(target)
        if not target_path.exists():
            raise FileNotFoundError(f"Target path does not exist: {target}")

        if target_path.is_file():
            file_str = str(target_path)
            if not _matches_ignore(file_str, ignore_patterns) and file_str not in seen:
                seen.add(file_str)
                collected.append(file_str)
        elif target_path.is_dir():
            for root, dirs, files in os.walk(target_path):
                dirs[:] = sorted(
                    d
                    for d in dirs
                    if d != "__pycache__"
                    and not _matches_ignore(os.path.join(root, d), ignore_patterns)
                )
                for filename in sorted(files):
                    if not filename.endswith(".py"):
                        continue
                    full_path = os.path.join(root, filename)
                    if (
                        not _matches_ignore(full_path, ignore_patterns)
                        and full_path not in seen
                    ):
                        seen.add(full_path)
                        collected.append(full_path)

    return collected


def scan_paths(
    targets: Sequence[str],
    ignore_patterns: Sequence[str] = (),
) -> tuple[list[str], list[Finding]]:
    """Scan target files/directories and return (scanned_files, findings)."""
    files = collect_python_files(targets, ignore_patterns=ignore_patterns)
    all_findings: list[Finding] = []
    for file_path in files:
        all_findings.extend(scan_file(file_path))
    all_findings.sort(key=lambda f: (f.path, f.line, f.col, f.rule))
    return files, all_findings
