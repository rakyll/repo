"""AST-based static security scanner for unsafe Python sinks."""

from __future__ import annotations

import ast
import io
import os
import re
import tokenize
from dataclasses import asdict, dataclass
from enum import IntEnum
from pathlib import Path
from typing import Iterable


class Severity(IntEnum):
    """Ordered severity levels for security findings."""

    LOW = 1
    MEDIUM = 2
    HIGH = 3
    CRITICAL = 4

    @classmethod
    def from_str(cls, value: str) -> "Severity":
        normalized = value.strip().upper()
        try:
            return cls[normalized]
        except KeyError as exc:
            valid = ", ".join(s.name.lower() for s in cls)
            raise ValueError(f"Invalid severity {value!r}; expected one of: {valid}") from exc

    def __str__(self) -> str:
        return self.name.lower()


@dataclass(frozen=True)
class Finding:
    """Represents a single security finding produced by the scanner."""

    rule_id: str
    severity: Severity
    message: str
    file_path: str
    line: int
    column: int = 0
    rule_name: str = ""

    def to_dict(self) -> dict[str, object]:
        data = asdict(self)
        data["severity"] = str(self.severity)
        return data


DEFAULT_EXCLUDED_DIRS = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "__pycache__",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        ".venv",
        "venv",
        "env",
        "node_modules",
        "build",
        "dist",
    }
)

_IGNORE_RE = re.compile(
    r"#\s*secaudit\s*:\s*ignore(?:\s*\[([^\]]+)\])?",
    re.IGNORECASE,
)

_SUBPROCESS_FUNCS = frozenset(
    {"run", "Popen", "call", "check_call", "check_output"}
)
_DESERIALIZE_MODULES = frozenset({"pickle", "_pickle", "cPickle", "marshal"})
_DESERIALIZE_FUNCS = frozenset({"load", "loads"})
_WEAK_HASHES = frozenset({"md5", "sha1"})
_SQL_EXECUTE_METHODS = frozenset({"execute", "executemany"})


def _extract_ignore_map(source: str) -> dict[int, set[str] | None]:
    """Return mapping of 1-based line numbers to ignored rule IDs (None = all)."""
    ignores: dict[int, set[str] | None] = {}
    try:
        tokens = tokenize.generate_tokens(io.StringIO(source).readline)
        for tok_type, tok_str, start, _, _ in tokens:
            if tok_type == tokenize.COMMENT:
                match = _IGNORE_RE.search(tok_str)
                if match:
                    lineno = start[0]
                    raw_rules = match.group(1)
                    if raw_rules:
                        rules = {
                            r.strip().upper()
                            for r in raw_rules.split(",")
                            if r.strip()
                        }
                        existing = ignores.get(lineno)
                        if existing is None and lineno in ignores:
                            continue
                        if existing is None:
                            ignores[lineno] = rules
                        else:
                            existing.update(rules)
                    else:
                        ignores[lineno] = None
    except tokenize.TokenError:
        pass
    return ignores


def _is_ignored(ignores: dict[int, set[str] | None], line: int, rule_id: str) -> bool:
    if line not in ignores:
        return False
    allowed = ignores[line]
    if allowed is None:
        return True
    return rule_id.upper() in allowed


def _contains_str_constant(node: ast.AST) -> bool:
    """Return True if an expression contains a string literal constant."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return True
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _contains_str_constant(node.left) or _contains_str_constant(node.right)
    return False


def _is_dynamic_sql_expr(node: ast.AST) -> str | None:
    """Return description of dynamic SQL construction if unsafe, else None."""
    if isinstance(node, ast.JoinedStr):
        return "f-string interpolation"
    if isinstance(node, ast.Call):
        if isinstance(node.func, ast.Attribute) and node.func.attr == "format":
            return ".format() string formatting"
    if isinstance(node, ast.BinOp):
        if isinstance(node.op, ast.Mod):
            return "'%' string interpolation"
        if isinstance(node.op, ast.Add) and _contains_str_constant(node):
            return "string concatenation"
    return None


class _SinkVisitor(ast.NodeVisitor):
    """AST visitor that detects unsafe sinks while tracking import aliases."""

    def __init__(self, file_path: str, ignores: dict[int, set[str] | None]) -> None:
        self.file_path = file_path
        self.ignores = ignores
        self.findings: list[Finding] = []
        # Maps local alias -> module name (e.g. {"pk": "pickle"})
        self.module_aliases: dict[str, str] = {}
        # Maps local alias -> (module_name, attr_name) (e.g. {"loads": ("pickle", "loads")})
        self.symbol_aliases: dict[str, tuple[str, str]] = {}

    def _add_finding(
        self,
        node: ast.AST,
        rule_id: str,
        rule_name: str,
        severity: Severity,
        message: str,
    ) -> None:
        line = getattr(node, "lineno", 1)
        col = getattr(node, "col_offset", 0)
        if _is_ignored(self.ignores, line, rule_id):
            return
        self.findings.append(
            Finding(
                rule_id=rule_id,
                rule_name=rule_name,
                severity=severity,
                message=message,
                file_path=self.file_path,
                line=line,
                column=col,
            )
        )

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            local_name = alias.asname or alias.name.split(".")[0]
            self.module_aliases[local_name] = alias.name
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if node.module:
            for alias in node.names:
                local_name = alias.asname or alias.name
                self.symbol_aliases[local_name] = (node.module, alias.name)
        self.generic_visit(node)

    def _resolve_call_target(self, func: ast.AST) -> tuple[str | None, str | None]:
        """Resolve call target to (module_name, symbol_name)."""
        if isinstance(func, ast.Name):
            if func.id in self.symbol_aliases:
                return self.symbol_aliases[func.id]
            return (None, func.id)
        if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
            base = func.value.id
            mod = self.module_aliases.get(base, base)
            return (mod, func.attr)
        return (None, None)

    def visit_Call(self, node: ast.Call) -> None:
        mod, name = self._resolve_call_target(node.func)

        # SEC001: eval / exec
        if (mod is None and name in ("eval", "exec")) or (
            mod == "builtins" and name in ("eval", "exec")
        ):
            self._add_finding(
                node,
                rule_id="SEC001",
                rule_name="unsafe-eval-exec",
                severity=Severity.HIGH,
                message=f"Use of {name}() can execute arbitrary code.",
            )

        # SEC002: pickle / marshal load / loads
        elif mod in _DESERIALIZE_MODULES and name in _DESERIALIZE_FUNCS:
            self._add_finding(
                node,
                rule_id="SEC002",
                rule_name="unsafe-deserialization",
                severity=Severity.HIGH,
                message=f"Use of {mod}.{name}() on untrusted data can lead to code execution.",
            )

        # SEC003: subprocess with shell=True
        elif mod == "subprocess" and name in _SUBPROCESS_FUNCS:
            for kw in node.keywords:
                if (
                    kw.arg == "shell"
                    and isinstance(kw.value, ast.Constant)
                    and kw.value.value is True
                ):
                    self._add_finding(
                        node,
                        rule_id="SEC003",
                        rule_name="subprocess-shell-true",
                        severity=Severity.HIGH,
                        message=f"subprocess.{name}() called with shell=True risks command injection.",
                    )
                    break

        # SEC004: weak hashes (hashlib.md5, hashlib.sha1, hashlib.new('md5'|'sha1'))
        elif mod == "hashlib" and name in _WEAK_HASHES:
            self._add_finding(
                node,
                rule_id="SEC004",
                rule_name="weak-hash",
                severity=Severity.MEDIUM,
                message=f"Use of weak hash algorithm hashlib.{name}().",
            )
        elif mod == "hashlib" and name == "new":
            algo = self._extract_hashlib_new_algo(node)
            if algo and algo.lower() in _WEAK_HASHES:
                self._add_finding(
                    node,
                    rule_id="SEC004",
                    rule_name="weak-hash",
                    severity=Severity.MEDIUM,
                    message=f"Use of weak hash algorithm hashlib.new({algo!r}).",
                )

        # SEC005: tempfile.mktemp
        elif mod == "tempfile" and name == "mktemp":
            self._add_finding(
                node,
                rule_id="SEC005",
                rule_name="insecure-mktemp",
                severity=Severity.MEDIUM,
                message="Use of tempfile.mktemp() is vulnerable to race conditions; use mkstemp() or NamedTemporaryFile().",
            )

        # SEC006: SQL dynamic string formatting in .execute() / .executemany()
        if isinstance(node.func, ast.Attribute) and node.func.attr in _SQL_EXECUTE_METHODS:
            sql_arg = self._extract_sql_arg(node)
            if sql_arg is not None:
                reason = _is_dynamic_sql_expr(sql_arg)
                if reason is not None:
                    self._add_finding(
                        node,
                        rule_id="SEC006",
                        rule_name="sql-injection-formatting",
                        severity=Severity.HIGH,
                        message=(
                            f"Potential SQL injection in .{node.func.attr}() "
                            f"via {reason}; use parameterized queries."
                        ),
                    )

        self.generic_visit(node)

    @staticmethod
    def _extract_hashlib_new_algo(node: ast.Call) -> str | None:
        if node.args and isinstance(node.args[0], ast.Constant):
            val = node.args[0].value
            if isinstance(val, str):
                return val
        for kw in node.keywords:
            if kw.arg == "name" and isinstance(kw.value, ast.Constant):
                val = kw.value.value
                if isinstance(val, str):
                    return val
        return None

    @staticmethod
    def _extract_sql_arg(node: ast.Call) -> ast.AST | None:
        if node.args:
            return node.args[0]
        for kw in node.keywords:
            if kw.arg in ("sql", "query", "statement"):
                return kw.value
        return None


def scan_source(source: str, file_path: str = "<string>") -> list[Finding]:
    """Scan Python source code string and return a list of findings."""
    tree = ast.parse(source, filename=file_path)
    ignores = _extract_ignore_map(source)
    visitor = _SinkVisitor(file_path=file_path, ignores=ignores)
    visitor.visit(tree)
    visitor.findings.sort(key=lambda f: (f.file_path, f.line, f.column, f.rule_id))
    return visitor.findings


def scan_file(path: str | os.PathLike[str]) -> list[Finding]:
    """Scan a single Python file and return findings."""
    file_path = str(path)
    with open(file_path, "r", encoding="utf-8", errors="replace") as fh:
        source = fh.read()
    return scan_source(source, file_path=file_path)


def iter_python_files(
    paths: Iterable[str | os.PathLike[str]],
    excluded_dirs: frozenset[str] = DEFAULT_EXCLUDED_DIRS,
) -> list[Path]:
    """Discover Python files from one or more file/directory paths."""
    discovered: list[Path] = []
    seen: set[Path] = set()
    for raw in paths:
        target = Path(raw)
        if not target.exists():
            raise FileNotFoundError(f"Path does not exist: {raw}")
        if target.is_file():
            resolved = target.resolve()
            if resolved not in seen:
                seen.add(resolved)
                discovered.append(target)
        elif target.is_dir():
            for root, dirs, files in os.walk(target):
                dirs[:] = sorted(d for d in dirs if d not in excluded_dirs)
                for fname in sorted(files):
                    if fname.endswith(".py"):
                        fpath = Path(root) / fname
                        resolved = fpath.resolve()
                        if resolved not in seen:
                            seen.add(resolved)
                            discovered.append(fpath)
    return discovered


def scan_path(
    paths: Iterable[str | os.PathLike[str]],
    excluded_dirs: frozenset[str] = DEFAULT_EXCLUDED_DIRS,
) -> tuple[list[Finding], list[tuple[str, str]]]:
    """Scan all Python files under the given paths.

    Returns:
        (findings, errors) where errors is a list of (file_path, error_message).
    """
    findings: list[Finding] = []
    errors: list[tuple[str, str]] = []
    for py_file in iter_python_files(paths, excluded_dirs=excluded_dirs):
        try:
            findings.extend(scan_file(py_file))
        except SyntaxError as exc:
            errors.append((str(py_file), f"SyntaxError: {exc.msg} (line {exc.lineno})"))
        except OSError as exc:
            errors.append((str(py_file), f"OSError: {exc}"))
    findings.sort(key=lambda f: (f.file_path, f.line, f.column, f.rule_id))
    return findings, errors
