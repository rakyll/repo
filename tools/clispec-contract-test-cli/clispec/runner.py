"""Suite loader and isolated test runner for clispec."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
from pathlib import Path, PurePosixPath
import shlex
import subprocess
import tempfile
import time
from typing import Any

from clispec.assertions import AssertionFailure, evaluate_assertions, validate_expect_spec


DEFAULT_TIMEOUT_SECONDS = 10.0

_ALLOWED_SUITE_KEYS = {"name", "description", "command", "timeout", "env", "cases"}
_ALLOWED_CASE_KEYS = {
    "name",
    "description",
    "command",
    "args",
    "stdin",
    "env",
    "inherit_env",
    "files",
    "timeout",
    "expect",
}


class SuiteError(Exception):
    """Raised when a contract suite file is missing, unreadable, or invalid."""


@dataclass(frozen=True)
class CaseResult:
    """Outcome of executing a single contract test case."""

    name: str
    passed: bool
    duration_ms: float
    exit_code: int | None
    timed_out: bool = False
    error: str | None = None
    failures: list[AssertionFailure] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "name": self.name,
            "status": "passed" if self.passed else "failed",
            "duration_ms": round(self.duration_ms, 2),
            "exit_code": self.exit_code,
            "timed_out": self.timed_out,
            "failures": [f.to_dict() for f in self.failures],
        }
        if self.error is not None:
            payload["error"] = self.error
        return payload


@dataclass(frozen=True)
class SuiteResult:
    """Aggregated outcome of running a contract test suite."""

    suite_name: str
    cases: list[CaseResult]
    duration_ms: float

    @property
    def total_count(self) -> int:
        return len(self.cases)

    @property
    def passed_count(self) -> int:
        return sum(1 for c in self.cases if c.passed)

    @property
    def failed_count(self) -> int:
        return sum(1 for c in self.cases if not c.passed)

    @property
    def exit_code(self) -> int:
        return 0 if self.failed_count == 0 else 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "suite": self.suite_name,
            "summary": {
                "total": self.total_count,
                "passed": self.passed_count,
                "failed": self.failed_count,
                "duration_ms": round(self.duration_ms, 2),
                "exit_code": self.exit_code,
            },
            "cases": [c.to_dict() for c in self.cases],
        }


def _normalize_command(cmd: Any, label: str) -> list[str]:
    if isinstance(cmd, str):
        parts = shlex.split(cmd)
        if not parts:
            raise SuiteError(f"{label} must not be empty")
        return parts
    if isinstance(cmd, list) and cmd and all(isinstance(x, str) for x in cmd):
        return list(cmd)
    raise SuiteError(f"{label} must be a non-empty string or list of strings")


def _validate_env(env: Any, label: str) -> None:
    if not isinstance(env, dict):
        raise SuiteError(f"{label} must be an object")
    for k, v in env.items():
        if not isinstance(k, str) or not k:
            raise SuiteError(f"{label} keys must be non-empty strings")
        if v is not None and not isinstance(v, (str, int, float, bool)):
            raise SuiteError(
                f"{label}.{k} must be a string, number, boolean, or null"
            )


def _validate_timeout(timeout: Any, label: str) -> None:
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
        raise SuiteError(f"{label} must be a positive number")


def _validate_seed_files(files: Any, label: str) -> None:
    if not isinstance(files, dict):
        raise SuiteError(f"{label} must be an object mapping relative paths to contents")
    for rel_path, content in files.items():
        if not isinstance(rel_path, str) or not rel_path:
            raise SuiteError(f"{label} keys must be non-empty relative file paths")
        if not isinstance(content, str):
            raise SuiteError(f"{label}.{rel_path} content must be a string")
        posix = PurePosixPath(rel_path)
        if posix.is_absolute() or rel_path.startswith("\\"):
            raise SuiteError(f"{label}.{rel_path} must be a relative path")
        if ".." in posix.parts:
            raise SuiteError(f"{label}.{rel_path} must not contain '..' path traversal")


def validate_suite(suite: Any, source_name: str = "<suite>") -> dict[str, Any]:
    """Validate parsed suite JSON and return it if valid, else raise SuiteError."""
    if not isinstance(suite, dict):
        raise SuiteError(f"{source_name}: suite root must be a JSON object")

    unknown = set(suite.keys()) - _ALLOWED_SUITE_KEYS
    if unknown:
        raise SuiteError(f"{source_name}: unknown suite keys: {sorted(unknown)}")

    if "name" in suite and not isinstance(suite["name"], str):
        raise SuiteError(f"{source_name}: suite 'name' must be a string")

    if "command" in suite:
        _normalize_command(suite["command"], f"{source_name}: suite.command")

    if "timeout" in suite:
        _validate_timeout(suite["timeout"], f"{source_name}: suite.timeout")

    if "env" in suite:
        _validate_env(suite["env"], f"{source_name}: suite.env")

    cases = suite.get("cases")
    if not isinstance(cases, list) or not cases:
        raise SuiteError(f"{source_name}: suite 'cases' must be a non-empty array")

    for idx, case in enumerate(cases):
        if not isinstance(case, dict):
            raise SuiteError(f"{source_name}: cases[{idx}] must be a JSON object")

        unknown_case = set(case.keys()) - _ALLOWED_CASE_KEYS
        if unknown_case:
            raise SuiteError(
                f"{source_name}: cases[{idx}] has unknown keys: {sorted(unknown_case)}"
            )

        name = case.get("name")
        if not isinstance(name, str) or not name.strip():
            raise SuiteError(f"{source_name}: cases[{idx}].name must be a non-empty string")

        if "command" in case:
            _normalize_command(case["command"], f"case '{name}'.command")
        elif "command" not in suite:
            raise SuiteError(
                f"case '{name}' must define 'command' when suite.command is not set"
            )

        if "args" in case:
            args = case["args"]
            if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
                raise SuiteError(f"case '{name}'.args must be a list of strings")

        if "stdin" in case and not isinstance(case["stdin"], str):
            raise SuiteError(f"case '{name}'.stdin must be a string")

        if "env" in case:
            _validate_env(case["env"], f"case '{name}'.env")

        if "inherit_env" in case and not isinstance(case["inherit_env"], bool):
            raise SuiteError(f"case '{name}'.inherit_env must be a boolean")

        if "files" in case:
            _validate_seed_files(case["files"], f"case '{name}'.files")

        if "timeout" in case:
            _validate_timeout(case["timeout"], f"case '{name}'.timeout")

        if "expect" not in case:
            raise SuiteError(f"case '{name}' must define 'expect'")
        try:
            validate_expect_spec(case["expect"], case_name=name)
        except ValueError as exc:
            raise SuiteError(str(exc)) from exc

    return suite


def load_suite(path: str | Path) -> dict[str, Any]:
    """Load and validate a JSON contract suite file."""
    suite_path = Path(path)
    if not suite_path.is_file():
        raise SuiteError(f"suite file not found: {suite_path}")
    try:
        raw = suite_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise SuiteError(f"failed to read suite file {suite_path}: {exc}") from exc

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SuiteError(f"invalid JSON in suite file {suite_path}: {exc}") from exc

    return validate_suite(data, source_name=str(suite_path))


def _build_env(suite: dict[str, Any], case: dict[str, Any]) -> dict[str, str]:
    inherit = case.get("inherit_env", True)
    env: dict[str, str] = os.environ.copy() if inherit else {}

    for layer in (suite.get("env", {}), case.get("env", {})):
        for key, val in layer.items():
            if val is None:
                env.pop(key, None)
            else:
                env[key] = str(val)
    return env


def _write_seed_files(workspace: Path, files: dict[str, str]) -> None:
    resolved_root = workspace.resolve()
    for rel_path, content in files.items():
        target = (resolved_root / rel_path).resolve()
        if resolved_root not in target.parents and target != resolved_root:
            raise SuiteError(f"seed file path escapes workspace: {rel_path}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")


def _run_case(
    suite: dict[str, Any],
    case: dict[str, Any],
    default_timeout: float,
) -> CaseResult:
    name: str = case["name"]
    base_cmd = _normalize_command(
        case["command"] if "command" in case else suite["command"],
        f"case '{name}'.command",
    )
    cmd = base_cmd + list(case.get("args", []))
    stdin_data: str | None = case.get("stdin")
    timeout = float(case.get("timeout", suite.get("timeout", default_timeout)))
    env = _build_env(suite, case)

    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="clispec_") as tmpdir:
        workspace = Path(tmpdir)
        if "files" in case:
            _write_seed_files(workspace, case["files"])

        try:
            proc = subprocess.run(
                cmd,
                input=stdin_data,
                capture_output=True,
                text=True,
                cwd=workspace,
                env=env,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            elapsed_ms = (time.monotonic() - start) * 1000.0
            return CaseResult(
                name=name,
                passed=False,
                duration_ms=elapsed_ms,
                exit_code=None,
                timed_out=True,
                error=f"command timed out after {timeout}s",
                failures=[
                    AssertionFailure(
                        field="timeout",
                        message=f"timed out after {timeout}s",
                    )
                ],
            )
        except OSError as exc:
            elapsed_ms = (time.monotonic() - start) * 1000.0
            return CaseResult(
                name=name,
                passed=False,
                duration_ms=elapsed_ms,
                exit_code=None,
                timed_out=False,
                error=f"failed to execute command {cmd[0]!r}: {exc}",
                failures=[
                    AssertionFailure(
                        field="execution",
                        message=f"failed to execute command {cmd[0]!r}: {exc}",
                    )
                ],
            )

    elapsed_ms = (time.monotonic() - start) * 1000.0
    failures = evaluate_assertions(
        case["expect"],
        actual_exit_code=proc.returncode,
        stdout=proc.stdout,
        stderr=proc.stderr,
    )
    return CaseResult(
        name=name,
        passed=len(failures) == 0,
        duration_ms=elapsed_ms,
        exit_code=proc.returncode,
        timed_out=False,
        failures=failures,
    )


def run_suite(
    suite: dict[str, Any],
    default_timeout: float | None = None,
    name_filter: str | None = None,
    fail_fast: bool = False,
) -> SuiteResult:
    """Execute all matching cases in a validated suite and return SuiteResult."""
    effective_timeout = (
        float(default_timeout)
        if default_timeout is not None
        else DEFAULT_TIMEOUT_SECONDS
    )
    if effective_timeout <= 0:
        raise SuiteError("CLI --timeout must be a positive number")

    suite_name = suite.get("name") or "clispec-suite"
    cases_to_run = suite["cases"]
    if name_filter:
        cases_to_run = [c for c in cases_to_run if name_filter in c["name"]]
        if not cases_to_run:
            raise SuiteError(f"no test cases matched filter {name_filter!r}")

    suite_start = time.monotonic()
    results: list[CaseResult] = []
    for case in cases_to_run:
        res = _run_case(suite, case, effective_timeout)
        results.append(res)
        if fail_fast and not res.passed:
            break

    total_ms = (time.monotonic() - suite_start) * 1000.0
    return SuiteResult(
        suite_name=suite_name,
        cases=results,
        duration_ms=total_ms,
    )
