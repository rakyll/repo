"""AST-based flakiness hazard scanner for Python test files."""

import ast
import io
import os
import re
import tokenize
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

from flakeguard.models import RULES, Finding, ScanResult

IGNORE_COMMENT_RE = re.compile(
    r"#\s*flakeguard:\s*ignore(?:\s*\[([A-Za-z0-9_,\s]+)\])?",
    re.IGNORECASE,
)

SKIP_DIRS: Set[str] = {
    "__pycache__",
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    ".tox",
    ".eggs",
    "build",
    "dist",
    "node_modules",
}

SLEEP_CALLS: Set[str] = {"time.sleep"}

RANDOM_VALUE_CALLS: Set[str] = {
    "random.random",
    "random.randint",
    "random.randrange",
    "random.choice",
    "random.choices",
    "random.sample",
    "random.shuffle",
    "random.uniform",
    "random.gauss",
    "random.normalvariate",
    "random.expovariate",
    "random.triangular",
    "random.betavariate",
    "random.gammavariate",
    "random.lognormvariate",
    "random.paretovariate",
    "random.weibullvariate",
    "random.vonmisesvariate",
    "random.getrandbits",
    "random.randbytes",
}

WALL_CLOCK_CALLS: Set[str] = {
    "time.time",
    "time.time_ns",
    "datetime.datetime.now",
    "datetime.datetime.utcnow",
    "datetime.datetime.today",
    "datetime.date.today",
}

OPTIONAL_ARG_WALL_CLOCK_CALLS: Set[str] = {
    "time.localtime",
    "time.gmtime",
    "time.ctime",
}

NETWORK_CALLS: Set[str] = {
    "urllib.request.urlopen",
    "urllib.request.urlretrieve",
    "urllib.request.build_opener",
    "http.client.HTTPConnection",
    "http.client.HTTPSConnection",
    "socket.socket",
    "socket.create_connection",
    "socket.getaddrinfo",
    "socket.gethostbyname",
    "socket.gethostbyaddr",
    "socket.getfqdn",
}

SUBPROCESS_CALLS: Set[str] = {
    "subprocess.run",
    "subprocess.Popen",
    "subprocess.call",
    "subprocess.check_call",
    "subprocess.check_output",
    "subprocess.getoutput",
    "subprocess.getstatusoutput",
    "os.system",
    "os.popen",
}

PATCH_CALL_NAMES: Set[str] = {
    "patch",
    "mock.patch",
    "unittest.mock.patch",
    "patch.object",
    "mock.patch.object",
    "unittest.mock.patch.object",
    "patch.multiple",
    "mock.patch.multiple",
    "unittest.mock.patch.multiple",
}


def extract_ignore_map(source: str) -> Dict[int, Optional[Set[str]]]:
    """Parse inline `# flakeguard: ignore` comments mapped by 1-based line number.

    A value of `None` means all rules are ignored on that line.
    A `set[str]` means only the listed rule IDs are ignored on that line.
    """
    ignores: Dict[int, Optional[Set[str]]] = {}
    try:
        tokens = tokenize.generate_tokens(io.StringIO(source).readline)
        for tok_type, tok_str, start, _, _ in tokens:
            if tok_type == tokenize.COMMENT:
                _record_ignore_comment(ignores, start[0], tok_str)
    except tokenize.TokenError:
        for lineno, line in enumerate(source.splitlines(), start=1):
            if "#" in line:
                _record_ignore_comment(ignores, lineno, line[line.index("#") :])
    return ignores


def _record_ignore_comment(
    ignores: Dict[int, Optional[Set[str]]], lineno: int, comment: str
) -> None:
    match = IGNORE_COMMENT_RE.search(comment)
    if not match:
        return
    rule_list = match.group(1)
    if not rule_list:
        ignores[lineno] = None
        return
    parsed = {part.strip().upper() for part in rule_list.split(",") if part.strip()}
    if not parsed:
        ignores[lineno] = None
        return
    existing = ignores.get(lineno)
    if existing is None and lineno in ignores:
        return
    if existing is None:
        ignores[lineno] = parsed
    else:
        existing.update(parsed)


def _is_none_expr(node: ast.AST) -> bool:
    return isinstance(node, ast.Constant) and node.value is None


def _dotted_name(node: ast.AST, aliases: Dict[str, str]) -> Optional[str]:
    if isinstance(node, ast.Name):
        return aliases.get(node.id, node.id)
    if isinstance(node, ast.Attribute):
        prefix = _dotted_name(node.value, aliases)
        if prefix:
            return f"{prefix}.{node.attr}"
    return None


def _extract_patch_targets(
    call_node: ast.Call, aliases: Dict[str, str]
) -> Set[str]:
    """Extract mocked target strings from a unittest.mock.patch / patch.object call."""
    func_name = _dotted_name(call_node.func, aliases)
    if not func_name:
        return set()

    # Check both canonical name and raw suffix for patch helpers
    is_patch_object = func_name.endswith("patch.object")
    is_patch = func_name in PATCH_CALL_NAMES or func_name.endswith(".patch")
    if not (is_patch or is_patch_object):
        return set()

    targets: Set[str] = set()
    if is_patch_object:
        if len(call_node.args) >= 2:
            obj_name = _dotted_name(call_node.args[0], aliases)
            attr_node = call_node.args[1]
            if obj_name and isinstance(attr_node, ast.Constant) and isinstance(attr_node.value, str):
                targets.add(f"{obj_name}.{attr_node.value}")
            elif isinstance(attr_node, ast.Constant) and isinstance(attr_node.value, str):
                targets.add(attr_node.value)
    else:
        if call_node.args:
            first = call_node.args[0]
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                targets.add(first.value)
        for kw in call_node.keywords:
            if kw.arg == "target" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                targets.add(kw.value.value)
    return targets


def _extract_monkeypatch_targets(
    call_node: ast.Call, aliases: Dict[str, str]
) -> Set[str]:
    """Extract mocked target strings from pytest `monkeypatch.setattr(...)`."""
    func_name = _dotted_name(call_node.func, aliases)
    if func_name != "monkeypatch.setattr":
        return set()

    targets: Set[str] = set()
    if len(call_node.args) >= 2:
        first, second = call_node.args[0], call_node.args[1]
        if isinstance(first, ast.Constant) and isinstance(first.value, str):
            targets.add(first.value)
        else:
            obj_name = _dotted_name(first, aliases)
            if obj_name and isinstance(second, ast.Constant) and isinstance(second.value, str):
                targets.add(f"{obj_name}.{second.value}")
    elif len(call_node.args) == 1:
        first = call_node.args[0]
        if isinstance(first, ast.Constant) and isinstance(first.value, str):
            targets.add(first.value)
    return targets


def _is_mocked(canonical: str, active_mocks: Set[str]) -> bool:
    """Return True if `canonical` is covered by any active mock/patch target."""
    leaf = canonical.rsplit(".", 1)[-1]
    for target in active_mocks:
        if target == canonical:
            return True
        if canonical.startswith(target + "."):
            return True
        if target.endswith("." + canonical):
            return True
        if target.endswith("." + leaf):
            return True
    return False


class _FlakeVisitor(ast.NodeVisitor):
    """AST visitor collecting flakiness hazards within a Python module."""

    def __init__(self, filename: str, ignores: Dict[int, Optional[Set[str]]]) -> None:
        self.filename = filename
        self.ignores = ignores
        self.findings: List[Finding] = []
        self.aliases: Dict[str, str] = {}
        self.mock_stack: List[Set[str]] = [set()]
        self.seed_stack: List[bool] = [False]

    def _active_mocks(self) -> Set[str]:
        merged: Set[str] = set()
        for layer in self.mock_stack:
            merged.update(layer)
        return merged

    def _is_seeded(self) -> bool:
        return any(self.seed_stack)

    def _add_finding(self, node: ast.AST, rule_id: str, message: str) -> None:
        lineno = getattr(node, "lineno", 1)
        col = getattr(node, "col_offset", 0) + 1
        ignored = self.ignores.get(lineno)
        if lineno in self.ignores:
            if ignored is None or rule_id in ignored:
                return
        rule = RULES[rule_id]
        self.findings.append(
            Finding(
                file=self.filename,
                line=lineno,
                col=col,
                severity=rule.severity,
                rule_id=rule_id,
                message=message,
            )
        )

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            bound = alias.asname if alias.asname else alias.name.split(".")[0]
            target = alias.name if alias.asname else alias.name.split(".")[0]
            self.aliases[bound] = target

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if not node.module:
            return
        for alias in node.names:
            if alias.name == "*":
                continue
            bound = alias.asname if alias.asname else alias.name
            self.aliases[bound] = f"{node.module}.{alias.name}"

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        class_mocks: Set[str] = set()
        for dec in node.decorator_list:
            if isinstance(dec, ast.Call):
                class_mocks.update(_extract_patch_targets(dec, self.aliases))
        self.mock_stack.append(class_mocks)
        self.seed_stack.append(False)
        self.generic_visit(node)
        self.seed_stack.pop()
        self.mock_stack.pop()

    def _visit_function(self, node: ast.AST, decorators: List[ast.expr]) -> None:
        func_mocks: Set[str] = set()
        for dec in decorators:
            if isinstance(dec, ast.Call):
                func_mocks.update(_extract_patch_targets(dec, self.aliases))
        self.mock_stack.append(func_mocks)
        self.seed_stack.append(False)
        self.generic_visit(node)
        self.seed_stack.pop()
        self.mock_stack.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_function(node, node.decorator_list)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_function(node, node.decorator_list)

    def _visit_with(self, node: ast.AST, items: List[ast.withitem]) -> None:
        with_mocks: Set[str] = set()
        for item in items:
            if isinstance(item.context_expr, ast.Call):
                with_mocks.update(_extract_patch_targets(item.context_expr, self.aliases))
        self.mock_stack.append(with_mocks)
        self.generic_visit(node)
        self.mock_stack.pop()

    def visit_With(self, node: ast.With) -> None:
        self._visit_with(node, node.items)

    def visit_AsyncWith(self, node: ast.AsyncWith) -> None:
        self._visit_with(node, node.items)

    def visit_Call(self, node: ast.Call) -> None:
        canonical = _dotted_name(node.func, self.aliases)
        if canonical:
            self._check_call(node, canonical)
        self.generic_visit(node)

    def _check_call(self, node: ast.Call, canonical: str) -> None:
        active_mocks = self._active_mocks()

        # Track pytest monkeypatch.setattr within the current scope
        monkey_targets = _extract_monkeypatch_targets(node, self.aliases)
        if monkey_targets:
            self.mock_stack[-1].update(monkey_targets)
            return

        # Track random.seed(...)
        if canonical == "random.seed":
            has_seed = bool(node.args and not _is_none_expr(node.args[0])) or any(
                kw.arg == "a" and not _is_none_expr(kw.value) for kw in node.keywords
            )
            if has_seed:
                self.seed_stack[-1] = True
            else:
                self._add_finding(
                    node,
                    "FG002",
                    "random.seed() called without a deterministic seed value.",
                )
            return

        # Check random.Random(...)
        if canonical == "random.Random":
            has_seed = bool(node.args and not _is_none_expr(node.args[0])) or any(
                kw.arg == "x" and not _is_none_expr(kw.value) for kw in node.keywords
            )
            if not has_seed:
                self._add_finding(
                    node,
                    "FG002",
                    "random.Random() instantiated without a deterministic seed.",
                )
            return

        # FG001: time.sleep
        if canonical in SLEEP_CALLS:
            if not _is_mocked(canonical, active_mocks):
                self._add_finding(
                    node,
                    "FG001",
                    f"Blocking sleep call '{canonical}()' can cause timing flakiness.",
                )
            return

        # FG002: unseeded random
        if canonical in RANDOM_VALUE_CALLS:
            if not self._is_seeded() and not _is_mocked(canonical, active_mocks):
                self._add_finding(
                    node,
                    "FG002",
                    f"Unseeded random call '{canonical}()' produces non-deterministic values.",
                )
            return

        # FG003: wall-clock time/datetime
        if canonical in WALL_CLOCK_CALLS:
            if not _is_mocked(canonical, active_mocks):
                self._add_finding(
                    node,
                    "FG003",
                    f"Wall-clock call '{canonical}()' depends on current system time.",
                )
            return

        if canonical in OPTIONAL_ARG_WALL_CLOCK_CALLS:
            has_secs_arg = bool(node.args) or any(kw.arg == "secs" for kw in node.keywords)
            if not has_secs_arg and not _is_mocked(canonical, active_mocks):
                self._add_finding(
                    node,
                    "FG003",
                    f"Wall-clock call '{canonical}()' without timestamp depends on current system time.",
                )
            return

        # FG004: unmocked network calls
        if canonical in NETWORK_CALLS:
            if not _is_mocked(canonical, active_mocks):
                self._add_finding(
                    node,
                    "FG004",
                    f"Unmocked network call '{canonical}()' introduces external network dependency.",
                )
            return

        # FG005: unmocked subprocess/shell calls
        if canonical in SUBPROCESS_CALLS:
            if not _is_mocked(canonical, active_mocks):
                self._add_finding(
                    node,
                    "FG005",
                    f"Unmocked subprocess/shell call '{canonical}()' depends on external environment.",
                )
            return


def scan_source(source: str, filename: str = "<string>") -> List[Finding]:
    """Scan Python source code string and return a list of Findings."""
    tree = ast.parse(source, filename=filename)
    ignores = extract_ignore_map(source)
    visitor = _FlakeVisitor(filename=filename, ignores=ignores)
    visitor.visit(tree)
    visitor.findings.sort(key=lambda f: (f.line, f.col, f.rule_id))
    return visitor.findings


def scan_file(path: Path) -> List[Finding]:
    """Read and scan a single Python file."""
    source = path.read_text(encoding="utf-8")
    return scan_source(source, filename=str(path))


def _iter_python_files(paths: Iterable[Path]) -> Tuple[List[Path], List[str]]:
    collected: List[Path] = []
    errors: List[str] = []
    seen: Set[Path] = set()

    for raw_path in paths:
        if not raw_path.exists():
            errors.append(f"Path not found: {raw_path}")
            continue
        if raw_path.is_file():
            resolved = raw_path.resolve()
            if resolved not in seen:
                seen.add(resolved)
                collected.append(raw_path)
            continue
        for root, dirnames, filenames in os.walk(raw_path):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            for fname in sorted(filenames):
                if fname.endswith(".py"):
                    candidate = Path(root) / fname
                    resolved = candidate.resolve()
                    if resolved not in seen:
                        seen.add(resolved)
                        collected.append(candidate)

    return collected, errors


def scan_paths(paths: Iterable[Path]) -> ScanResult:
    """Scan one or more files or directories and return a ScanResult."""
    files, errors = _iter_python_files(paths)
    result = ScanResult(errors=errors)

    for file_path in files:
        try:
            findings = scan_file(file_path)
        except (OSError, UnicodeDecodeError, SyntaxError) as exc:
            result.errors.append(f"{file_path}: {exc}")
            continue
        result.files_scanned += 1
        result.findings.extend(findings)

    return result
