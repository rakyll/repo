"""Core linting engine comparing Markdown documentation against Python AST."""

from __future__ import annotations

import ast
import builtins
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from .ignore import is_ignored
from .md_parser import parse_markdown
from .py_indexer import RepoIndex, index_repository

_CALL_SYMBOL_RE = re.compile(
    r"^([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*)\([^()]*\)$"
)
_DOTTED_SYMBOL_RE = re.compile(
    r"^([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+)$"
)

_NON_SYMBOL_EXTENSIONS = frozenset({
    "py", "md", "markdown", "json", "txt", "yml", "yaml", "toml", "cfg", "ini",
    "sh", "bash", "zsh", "js", "ts", "jsx", "tsx", "css", "html", "xml",
    "csv", "log", "lock", "whl", "gz", "tar", "zip", "exe", "so", "dll",
    "com", "org", "net", "io", "dev", "ai", "edu", "gov", "local", "localhost",
})

_BUILTIN_NAMES = frozenset(dir(builtins))


@dataclass(frozen=True)
class Finding:
    """A single documentation drift or syntax issue."""

    file: str
    line: int
    kind: str
    message: str
    detail: str = ""

    def to_dict(self) -> dict[str, object]:
        return {
            "file": self.file,
            "line": self.line,
            "kind": self.kind,
            "message": self.message,
            "detail": self.detail,
        }


@dataclass
class LintResult:
    """Aggregated result of linting a repository."""

    root: str
    python_files_scanned: int = 0
    markdown_files_scanned: int = 0
    findings: list[Finding] = field(default_factory=list)

    @property
    def exit_code(self) -> int:
        return 1 if self.findings else 0

    def summary_by_kind(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for f in self.findings:
            counts[f.kind] = counts.get(f.kind, 0) + 1
        return counts

    def to_dict(self) -> dict[str, object]:
        return {
            "root": self.root,
            "python_files_scanned": self.python_files_scanned,
            "markdown_files_scanned": self.markdown_files_scanned,
            "findings": [f.to_dict() for f in self.findings],
            "summary": {
                "total": len(self.findings),
                "by_kind": self.summary_by_kind(),
            },
        }


def _extract_inline_symbol(span: str, index: RepoIndex) -> str | None:
    """Return a Python symbol name if *span* looks like an inline Python symbol ref."""
    call_m = _CALL_SYMBOL_RE.match(span)
    if call_m:
        sym = call_m.group(1)
        root_name = sym.split(".", 1)[0]
        if root_name in _BUILTIN_NAMES:
            return None
        if root_name in sys.stdlib_module_names and not index.is_repo_module_or_package(root_name):
            return None
        return sym

    dot_m = _DOTTED_SYMBOL_RE.match(span)
    if dot_m:
        sym = dot_m.group(1)
        parts = sym.split(".")
        if parts[-1].lower() in _NON_SYMBOL_EXTENSIONS:
            return None
        root_name = parts[0]
        if root_name in sys.stdlib_module_names and not index.is_repo_module_or_package(root_name):
            return None
        return sym

    return None


def _check_python_fence(
    rel_posix: str,
    code: str,
    content_start_line: int,
    index: RepoIndex,
    findings: list[Finding],
) -> None:
    try:
        tree = ast.parse(code, filename=rel_posix)
    except SyntaxError as exc:
        err_line = content_start_line + (exc.lineno - 1 if exc.lineno else 0)
        findings.append(
            Finding(
                file=rel_posix,
                line=err_line,
                kind="invalid-python-syntax",
                message=f"Invalid Python syntax in code fence: {exc.msg}",
                detail=exc.msg or "",
            )
        )
        return

    # Validate imports from repository modules/packages against repo AST
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if index.is_repo_module_or_package(alias.name):
                    if not index.has_symbol(alias.name):
                        findings.append(
                            Finding(
                                file=rel_posix,
                                line=content_start_line + node.lineno - 1,
                                kind="missing-symbol",
                                message=f"Referenced Python module '{alias.name}' not found in repo AST",
                                detail=alias.name,
                            )
                        )
        elif isinstance(node, ast.ImportFrom) and node.module:
            if index.is_repo_module_or_package(node.module):
                if not index.has_symbol(node.module):
                    findings.append(
                        Finding(
                            file=rel_posix,
                            line=content_start_line + node.lineno - 1,
                            kind="missing-symbol",
                            message=f"Referenced Python module '{node.module}' not found in repo AST",
                            detail=node.module,
                        )
                    )
                    continue
                for alias in node.names:
                    if alias.name == "*":
                        continue
                    qualified = f"{node.module}.{alias.name}"
                    if not index.has_symbol(qualified):
                        findings.append(
                            Finding(
                                file=rel_posix,
                                line=content_start_line + node.lineno - 1,
                                kind="missing-symbol",
                                message=f"Referenced Python symbol '{qualified}' not found in repo AST",
                                detail=qualified,
                            )
                        )


def _check_json_fence(
    rel_posix: str,
    code: str,
    content_start_line: int,
    findings: list[Finding],
) -> None:
    try:
        json.loads(code)
    except json.JSONDecodeError as exc:
        err_line = content_start_line + max(0, exc.lineno - 1)
        findings.append(
            Finding(
                file=rel_posix,
                line=err_line,
                kind="invalid-json-syntax",
                message=f"Invalid JSON in code fence: {exc.msg}",
                detail=exc.msg,
            )
        )


def lint_repository(root: Path, ignore_globs: Iterable[str] = ()) -> LintResult:
    """Lint Markdown documentation in *root* against Python AST and argparse flags."""
    resolved_root = root.resolve()
    ignore_list = list(ignore_globs)

    index = index_repository(resolved_root, ignore_list)
    valid_flags = index.long_flags | {"--help"}

    result = LintResult(
        root=str(resolved_root),
        python_files_scanned=index.python_files_scanned,
    )

    md_paths = sorted(
        p
        for p in resolved_root.rglob("*")
        if p.is_file() and p.suffix.lower() in {".md", ".markdown"}
    )

    for md_path in md_paths:
        rel_posix = md_path.relative_to(resolved_root).as_posix()
        if is_ignored(rel_posix, ignore_list):
            continue

        try:
            text = md_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue

        result.markdown_files_scanned += 1
        parsed = parse_markdown(text)

        # 1. Check documented --flags against argparse options
        for occ in parsed.flags:
            if occ.value not in valid_flags:
                result.findings.append(
                    Finding(
                        file=rel_posix,
                        line=occ.line,
                        kind="unknown-flag",
                        message=f"Documented CLI flag '{occ.value}' not found in argparse options",
                        detail=occ.value,
                    )
                )

        # 2. Check inline Python symbol references against repo AST
        for occ in parsed.inline_codes:
            sym = _extract_inline_symbol(occ.value, index)
            if sym and not index.has_symbol(sym):
                result.findings.append(
                    Finding(
                        file=rel_posix,
                        line=occ.line,
                        kind="missing-symbol",
                        message=f"Inline Python symbol '{sym}' not found in repo AST",
                        detail=sym,
                    )
                )

        # 3. Check fenced python/json blocks
        for fence in parsed.fences:
            if fence.language in {"python", "py"}:
                _check_python_fence(
                    rel_posix,
                    fence.content,
                    fence.content_start_line,
                    index,
                    result.findings,
                )
            elif fence.language == "json":
                _check_json_fence(
                    rel_posix,
                    fence.content,
                    fence.content_start_line,
                    result.findings,
                )

    result.findings.sort(key=lambda f: (f.file, f.line, f.kind, f.detail))
    return result
