"""AST-based static scanner for common Python asyncio bugs."""

from __future__ import annotations

import ast
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

SKIP_DIRS = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "__pycache__",
        ".venv",
        "venv",
        "env",
        ".env",
        "node_modules",
        ".tox",
        ".nox",
        ".eggs",
        "build",
        "dist",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
    }
)

SUBPROCESS_BLOCKING_FUNCS = frozenset(
    {"run", "call", "check_call", "check_output", "Popen"}
)

REQUESTS_BLOCKING_FUNCS = frozenset(
    {
        "get",
        "post",
        "put",
        "delete",
        "patch",
        "head",
        "options",
        "request",
        "Session",
    }
)

ASYNCIO_COROUTINE_FUNCS = frozenset(
    {
        "sleep",
        "gather",
        "wait_for",
        "wait",
        "shield",
        "open_connection",
        "start_server",
        "to_thread",
    }
)


@dataclass(frozen=True)
class Finding:
    """Represents a single asyncio audit finding."""

    path: str
    line: int
    col: int
    rule: str
    message: str
    symbol: str = ""

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass
class ScanResult:
    """Aggregated scan results across one or more Python files."""

    files_scanned: int
    findings: list[Finding]
    errors: list[str]


def _dotted_name(node: ast.AST) -> str | None:
    """Return dotted attribute name (e.g. 'urllib.request.urlopen') or None."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _dotted_name(node.value)
        if base is not None:
            return f"{base}.{node.attr}"
    return None


class _ImportTable:
    """Tracks module and symbol aliases imported in a Python module."""

    def __init__(self, tree: ast.Module) -> None:
        # alias -> canonical module or symbol name
        self.modules: dict[str, str] = {}
        self.symbols: dict[str, str] = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    bound = alias.asname or alias.name.split(".")[0]
                    if alias.asname:
                        self.modules[bound] = alias.name
                    else:
                        self.modules[bound] = bound
                        # Also record full dotted path if e.g. `import urllib.request`
                        self.modules[alias.name] = alias.name
            elif isinstance(node, ast.ImportFrom) and node.module:
                for alias in node.names:
                    if alias.name == "*":
                        continue
                    bound = alias.asname or alias.name
                    self.symbols[bound] = f"{node.module}.{alias.name}"

    def resolve_call(self, func: ast.AST) -> str | None:
        """Resolve a call target AST node to a canonical dotted name if possible."""
        dotted = _dotted_name(func)
        if dotted is None:
            return None
        parts = dotted.split(".")
        head = parts[0]
        if head in self.symbols:
            canonical_head = self.symbols[head]
            if len(parts) == 1:
                return canonical_head
            return f"{canonical_head}.{'.'.join(parts[1:])}"
        if head in self.modules:
            canonical_mod = self.modules[head]
            if len(parts) == 1:
                return canonical_mod
            # Handle `import urllib.request` where modules['urllib'] == 'urllib'
            return f"{canonical_mod}.{'.'.join(parts[1:])}"
        return dotted


def _collect_async_defs(tree: ast.Module) -> tuple[set[str], set[str]]:
    """Collect module/local async def names and class async method names."""
    async_funcs: set[str] = set()
    async_methods: set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, ast.AsyncFunctionDef):
                    async_methods.add(item.name)
                    async_funcs.add(f"{node.name}.{item.name}")
        elif isinstance(node, ast.AsyncFunctionDef):
            async_funcs.add(node.name)

    return async_funcs, async_methods


def _build_parent_map(tree: ast.AST) -> dict[int, ast.AST]:
    parents: dict[int, ast.AST] = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[id(child)] = parent
    return parents


def _is_coroutine_consumed(call: ast.Call, parents: dict[int, ast.AST]) -> bool:
    """Return True if a coroutine call is awaited, returned, yielded, or passed."""
    cur: ast.AST = call
    while id(cur) in parents:
        parent = parents[id(cur)]
        if isinstance(parent, (ast.Await, ast.Return, ast.Yield, ast.YieldFrom)):
            return True
        if isinstance(parent, ast.Call):
            # Passed as an argument or keyword value (not as the callee itself)
            if cur is not parent.func:
                return True
            return False
        if isinstance(parent, (ast.List, ast.Tuple, ast.Set, ast.Dict, ast.Starred)):
            cur = parent
            continue
        if isinstance(parent, ast.keyword):
            cur = parent
            continue
        return False
    return False


class _AsyncScanner(ast.NodeVisitor):
    def __init__(
        self,
        path: str,
        tree: ast.Module,
        imports: _ImportTable,
        async_funcs: set[str],
        async_methods: set[str],
        parents: dict[int, ast.AST],
    ) -> None:
        self.path = path
        self.imports = imports
        self.async_funcs = async_funcs
        self.async_methods = async_methods
        self.parents = parents
        self.findings: list[Finding] = []
        self._in_async = False
        self._taskgroup_vars: set[str] = set()

    def _add(self, node: ast.AST, rule: str, message: str, symbol: str = "") -> None:
        self.findings.append(
            Finding(
                path=self.path,
                line=getattr(node, "lineno", 1),
                col=getattr(node, "col_offset", 0) + 1,
                rule=rule,
                message=message,
                symbol=symbol,
            )
        )

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        prev = self._in_async
        self._in_async = True
        self.generic_visit(node)
        self._in_async = prev

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        prev = self._in_async
        self._in_async = False
        self.generic_visit(node)
        self._in_async = prev

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        prev = self._in_async
        self._in_async = False
        self.generic_visit(node)
        self._in_async = prev

    def visit_AsyncWith(self, node: ast.AsyncWith) -> None:
        added: list[str] = []
        for item in node.items:
            if isinstance(item.context_expr, ast.Call):
                resolved = self.imports.resolve_call(item.context_expr.func)
                if resolved in ("asyncio.TaskGroup", "TaskGroup") and isinstance(
                    item.optional_vars, ast.Name
                ):
                    self._taskgroup_vars.add(item.optional_vars.id)
                    added.append(item.optional_vars.id)
        self.generic_visit(node)
        for name in added:
            self._taskgroup_vars.discard(name)

    def _check_blocking_call(self, node: ast.Call, resolved: str | None) -> None:
        if not self._in_async or resolved is None:
            return

        if resolved == "time.sleep":
            self._add(
                node,
                "blocking-call",
                "Blocking call 'time.sleep()' inside async def; use 'await asyncio.sleep()' instead.",
                symbol="time.sleep",
            )
            return

        if resolved.startswith("subprocess."):
            attr = resolved.split(".", 1)[1]
            if attr in SUBPROCESS_BLOCKING_FUNCS:
                self._add(
                    node,
                    "blocking-call",
                    f"Blocking call '{resolved}()' inside async def; use 'asyncio.create_subprocess_exec()' or 'asyncio.to_thread()'.",
                    symbol=resolved,
                )
            return

        if resolved.startswith("requests."):
            attr = resolved.split(".", 1)[1]
            if attr in REQUESTS_BLOCKING_FUNCS:
                self._add(
                    node,
                    "blocking-call",
                    f"Blocking HTTP call '{resolved}()' inside async def; use an async HTTP client or 'asyncio.to_thread()'.",
                    symbol=resolved,
                )
            return

        if resolved == "urllib.request.urlopen":
            self._add(
                node,
                "blocking-call",
                "Blocking call 'urllib.request.urlopen()' inside async def; use an async HTTP client or 'asyncio.to_thread()'.",
                symbol="urllib.request.urlopen",
            )
            return

        if resolved == "open" and isinstance(node.func, ast.Name):
            self._add(
                node,
                "blocking-call",
                "Blocking call 'open()' inside async def; offload file I/O with 'asyncio.to_thread()' or use an async file library.",
                symbol="open",
            )

    def _is_bare_statement(self, node: ast.Call) -> bool:
        parent = self.parents.get(id(node))
        return isinstance(parent, ast.Expr)

    def _check_bare_create_task(self, node: ast.Call, resolved: str | None) -> None:
        if not self._is_bare_statement(node):
            return

        dotted = _dotted_name(node.func)
        if dotted is None:
            return

        # Ignore TaskGroup.create_task() because TaskGroup retains a strong reference
        if "." in dotted:
            owner = dotted.split(".")[0]
            if owner in self._taskgroup_vars:
                return

        if resolved in ("asyncio.create_task", "create_task") or dotted.endswith(
            ".create_task"
        ):
            self._add(
                node,
                "bare-create-task",
                f"Bare '{dotted}()' call discards the Task reference; assign it to a variable or track it in a set to prevent premature GC.",
                symbol=resolved or dotted,
            )

    def _is_known_coroutine(self, node: ast.Call, resolved: str | None) -> str | None:
        if resolved and resolved.startswith("asyncio."):
            func_name = resolved.split(".", 1)[1]
            if func_name in ASYNCIO_COROUTINE_FUNCS:
                return resolved

        dotted = _dotted_name(node.func)
        if dotted is None:
            return None

        if dotted in self.async_funcs:
            return dotted

        if "." in dotted:
            parts = dotted.split(".")
            if parts[0] in ("self", "cls") and parts[1] in self.async_methods:
                return dotted

        return None

    def _check_unawaited_coroutine(self, node: ast.Call, resolved: str | None) -> None:
        coro_name = self._is_known_coroutine(node, resolved)
        if coro_name is None:
            return

        if _is_coroutine_consumed(node, self.parents):
            return

        # If assigned to a simple variable, check if that variable is ever awaited/returned/passed
        parent = self.parents.get(id(node))
        if isinstance(parent, ast.Assign) and len(parent.targets) == 1:
            target = parent.targets[0]
            if isinstance(target, ast.Name) and self._var_used_as_coro(target.id):
                return

        self._add(
            node,
            "unawaited-coroutine",
            f"Coroutine '{coro_name}()' called without 'await' or passing/returning the coroutine object.",
            symbol=coro_name,
        )

    def _var_used_as_coro(self, var_name: str) -> bool:
        """Check whether `var_name` appears in an Await, Return, Yield, or Call arg."""
        # Walk up to enclosing function/module scope
        for node_id, parent in self.parents.items():
            if isinstance(parent, (ast.Await, ast.Return, ast.Yield, ast.YieldFrom)):
                val = getattr(parent, "value", None)
                if isinstance(val, ast.Name) and val.id == var_name:
                    return True
            elif isinstance(parent, ast.Call):
                for arg in parent.args:
                    if isinstance(arg, ast.Name) and arg.id == var_name:
                        return True
                for kw in parent.keywords:
                    if isinstance(kw.value, ast.Name) and kw.value.id == var_name:
                        return True
        return False

    def visit_Call(self, node: ast.Call) -> None:
        resolved = self.imports.resolve_call(node.func)
        self._check_blocking_call(node, resolved)
        self._check_bare_create_task(node, resolved)
        self._check_unawaited_coroutine(node, resolved)
        self.generic_visit(node)


def scan_source(source: str, path: str = "<string>") -> list[Finding]:
    """Scan Python source code string and return sorted asyncio findings."""
    tree = ast.parse(source, filename=path)
    imports = _ImportTable(tree)
    async_funcs, async_methods = _collect_async_defs(tree)
    parents = _build_parent_map(tree)
    scanner = _AsyncScanner(
        path=path,
        tree=tree,
        imports=imports,
        async_funcs=async_funcs,
        async_methods=async_methods,
        parents=parents,
    )
    scanner.visit(tree)
    return sorted(
        scanner.findings, key=lambda f: (f.path, f.line, f.col, f.rule)
    )


def _iter_python_files(paths: Iterable[Path]) -> list[Path]:
    files: list[Path] = []
    seen: set[Path] = set()
    for raw_path in paths:
        if raw_path.is_file():
            resolved = raw_path.resolve()
            if resolved not in seen:
                seen.add(resolved)
                files.append(raw_path)
        elif raw_path.is_dir():
            for child in sorted(raw_path.rglob("*.py")):
                if any(part in SKIP_DIRS for part in child.parts):
                    continue
                resolved = child.resolve()
                if resolved not in seen:
                    seen.add(resolved)
                    files.append(child)
    return sorted(files, key=lambda p: str(p))


def scan_path(path: str | Path) -> ScanResult:
    """Scan a single file or directory."""
    return scan_paths([path])


def scan_paths(paths: Iterable[str | Path]) -> ScanResult:
    """Scan one or more files or directories for asyncio bugs."""
    path_objs = [Path(p) for p in paths]
    py_files = _iter_python_files(path_objs)
    findings: list[Finding] = []
    errors: list[str] = []
    files_scanned = 0

    for py_file in py_files:
        try:
            source = py_file.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            errors.append(f"{py_file}: {exc}")
            continue
        try:
            file_findings = scan_source(source, path=str(py_file))
        except SyntaxError as exc:
            errors.append(f"{py_file}:{exc.lineno}: SyntaxError: {exc.msg}")
            continue
        files_scanned += 1
        findings.extend(file_findings)

    findings.sort(key=lambda f: (f.path, f.line, f.col, f.rule))
    return ScanResult(files_scanned=files_scanned, findings=findings, errors=errors)
