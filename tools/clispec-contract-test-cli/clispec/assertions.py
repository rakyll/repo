"""Assertion validation and evaluation for clispec contract tests."""

from __future__ import annotations

from dataclasses import dataclass
import json
import re
from typing import Any


_ALLOWED_EXPECT_KEYS = {"exit_code", "stdout", "stderr"}
_ALLOWED_STREAM_KEYS = {"equals", "contains", "not_contains", "regex", "not_regex", "json"}
_ALLOWED_JSON_KEYS = {"equals", "subset", "fields", "exists", "not_exists"}


@dataclass(frozen=True)
class AssertionFailure:
    """Represents a single failed assertion in a test case."""

    field: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {"field": self.field, "message": self.message}


def _as_str_list(value: Any, label: str) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return value
    raise ValueError(f"{label} must be a string or a list of strings")


def validate_expect_spec(expect: Any, case_name: str = "") -> None:
    """Validate an expectation spec dict, raising ValueError if invalid."""
    prefix = f"case '{case_name}': " if case_name else ""
    if not isinstance(expect, dict):
        raise ValueError(f"{prefix}expect must be a JSON object")

    unknown_top = set(expect.keys()) - _ALLOWED_EXPECT_KEYS
    if unknown_top:
        raise ValueError(f"{prefix}unknown expect keys: {sorted(unknown_top)}")

    if "exit_code" in expect:
        ec = expect["exit_code"]
        if isinstance(ec, bool) or not isinstance(ec, int):
            raise ValueError(f"{prefix}expect.exit_code must be an integer")

    for stream_name in ("stdout", "stderr"):
        if stream_name not in expect:
            continue
        spec = expect[stream_name]
        if isinstance(spec, str):
            continue
        if not isinstance(spec, dict):
            raise ValueError(f"{prefix}expect.{stream_name} must be a string or object")

        unknown_stream = set(spec.keys()) - _ALLOWED_STREAM_KEYS
        if unknown_stream:
            raise ValueError(
                f"{prefix}unknown expect.{stream_name} keys: {sorted(unknown_stream)}"
            )

        if "equals" in spec and not isinstance(spec["equals"], str):
            raise ValueError(f"{prefix}expect.{stream_name}.equals must be a string")

        for list_key in ("contains", "not_contains"):
            if list_key in spec:
                _as_str_list(spec[list_key], f"{prefix}expect.{stream_name}.{list_key}")

        for regex_key in ("regex", "not_regex"):
            if regex_key in spec:
                patterns = _as_str_list(
                    spec[regex_key], f"{prefix}expect.{stream_name}.{regex_key}"
                )
                for pattern in patterns:
                    try:
                        re.compile(pattern)
                    except re.error as exc:
                        raise ValueError(
                            f"{prefix}invalid regex in expect.{stream_name}.{regex_key} "
                            f"({pattern!r}): {exc}"
                        ) from exc

        if "json" in spec:
            _validate_json_spec(spec["json"], f"{prefix}expect.{stream_name}.json")


def _validate_json_spec(json_spec: Any, label: str) -> None:
    if not isinstance(json_spec, dict):
        raise ValueError(f"{label} must be an object")
    unknown_json = set(json_spec.keys()) - _ALLOWED_JSON_KEYS
    if unknown_json:
        raise ValueError(f"{label} has unknown keys: {sorted(unknown_json)}")

    if "fields" in json_spec:
        fields = json_spec["fields"]
        if not isinstance(fields, dict) or not all(
            isinstance(k, str) and k != "" for k in fields.keys()
        ):
            raise ValueError(f"{label}.fields must be an object with non-empty string keys")

    for path_list_key in ("exists", "not_exists"):
        if path_list_key in json_spec:
            paths = json_spec[path_list_key]
            if not isinstance(paths, list) or not all(
                isinstance(p, str) and p != "" for p in paths
            ):
                raise ValueError(
                    f"{label}.{path_list_key} must be a list of non-empty strings"
                )


def _json_equal(expected: Any, actual: Any) -> bool:
    """Strict JSON value equality (distinguishes bool from int)."""
    if type(expected) is not type(actual):
        # Allow int vs float only if not bool? Keep strict JSON types, except int/float?
        # In JSON, 1 and 1.0 can differ, but strict type check is safest for bool vs int.
        if isinstance(expected, bool) or isinstance(actual, bool):
            return False
        if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
            return expected == actual
        return False
    if isinstance(expected, dict):
        if expected.keys() != actual.keys():
            return False
        return all(_json_equal(expected[k], actual[k]) for k in expected)
    if isinstance(expected, list):
        if len(expected) != len(actual):
            return False
        return all(_json_equal(e, a) for e, a in zip(expected, actual))
    return expected == actual


def _find_subset_mismatch(expected: Any, actual: Any, path: str) -> str | None:
    """Return a mismatch description if expected is not a subset of actual."""
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            return f"{path}: expected object, got {type(actual).__name__}"
        for key, exp_val in expected.items():
            if key not in actual:
                return f"{path}.{key}: missing key"
            mismatch = _find_subset_mismatch(exp_val, actual[key], f"{path}.{key}")
            if mismatch is not None:
                return mismatch
        return None

    if isinstance(expected, list):
        if not isinstance(actual, list):
            return f"{path}: expected array, got {type(actual).__name__}"
        if len(expected) != len(actual):
            return f"{path}: expected array length {len(expected)}, got {len(actual)}"
        for idx, (exp_item, act_item) in enumerate(zip(expected, actual)):
            mismatch = _find_subset_mismatch(exp_item, act_item, f"{path}[{idx}]")
            if mismatch is not None:
                return mismatch
        return None

    if not _json_equal(expected, actual):
        return f"{path}: expected {expected!r}, got {actual!r}"
    return None


def _resolve_json_path(data: Any, path: str) -> tuple[bool, Any]:
    """Resolve a dot-separated path (supporting dict keys and list indices)."""
    current = data
    for segment in path.split("."):
        if isinstance(current, dict):
            if segment not in current:
                return False, None
            current = current[segment]
        elif isinstance(current, list):
            if not segment.isdigit():
                return False, None
            idx = int(segment)
            if idx < 0 or idx >= len(current):
                return False, None
            current = current[idx]
        else:
            return False, None
    return True, current


def _evaluate_stream(
    stream_name: str,
    spec: str | dict[str, Any],
    actual: str,
) -> list[AssertionFailure]:
    failures: list[AssertionFailure] = []
    if isinstance(spec, str):
        if actual != spec:
            failures.append(
                AssertionFailure(
                    field=stream_name,
                    message=f"expected exact {spec!r}, got {actual!r}",
                )
            )
        return failures

    if "equals" in spec:
        expected = spec["equals"]
        if actual != expected:
            failures.append(
                AssertionFailure(
                    field=f"{stream_name}.equals",
                    message=f"expected {expected!r}, got {actual!r}",
                )
            )

    if "contains" in spec:
        for substr in _as_str_list(spec["contains"], f"{stream_name}.contains"):
            if substr not in actual:
                failures.append(
                    AssertionFailure(
                        field=f"{stream_name}.contains",
                        message=f"expected output to contain {substr!r}; got {actual!r}",
                    )
                )

    if "not_contains" in spec:
        for substr in _as_str_list(spec["not_contains"], f"{stream_name}.not_contains"):
            if substr in actual:
                failures.append(
                    AssertionFailure(
                        field=f"{stream_name}.not_contains",
                        message=f"expected output NOT to contain {substr!r}; got {actual!r}",
                    )
                )

    if "regex" in spec:
        for pattern in _as_str_list(spec["regex"], f"{stream_name}.regex"):
            if re.search(pattern, actual) is None:
                failures.append(
                    AssertionFailure(
                        field=f"{stream_name}.regex",
                        message=f"pattern {pattern!r} did not match {actual!r}",
                    )
                )

    if "not_regex" in spec:
        for pattern in _as_str_list(spec["not_regex"], f"{stream_name}.not_regex"):
            if re.search(pattern, actual) is not None:
                failures.append(
                    AssertionFailure(
                        field=f"{stream_name}.not_regex",
                        message=f"pattern {pattern!r} unexpectedly matched {actual!r}",
                    )
                )

    if "json" in spec:
        failures.extend(_evaluate_json(stream_name, spec["json"], actual))

    return failures


def _evaluate_json(
    stream_name: str,
    json_spec: dict[str, Any],
    actual_text: str,
) -> list[AssertionFailure]:
    failures: list[AssertionFailure] = []
    try:
        parsed = json.loads(actual_text)
    except json.JSONDecodeError as exc:
        return [
            AssertionFailure(
                field=f"{stream_name}.json",
                message=f"invalid JSON output ({exc}): {actual_text!r}",
            )
        ]

    if "equals" in json_spec:
        expected = json_spec["equals"]
        if not _json_equal(expected, parsed):
            failures.append(
                AssertionFailure(
                    field=f"{stream_name}.json.equals",
                    message=f"expected {expected!r}, got {parsed!r}",
                )
            )

    if "subset" in json_spec:
        mismatch = _find_subset_mismatch(json_spec["subset"], parsed, "$")
        if mismatch is not None:
            failures.append(
                AssertionFailure(
                    field=f"{stream_name}.json.subset",
                    message=mismatch,
                )
            )

    if "fields" in json_spec:
        for path, expected_val in json_spec["fields"].items():
            found, actual_val = _resolve_json_path(parsed, path)
            if not found:
                failures.append(
                    AssertionFailure(
                        field=f"{stream_name}.json.fields.{path}",
                        message=f"path {path!r} not found in JSON output",
                    )
                )
            elif not _json_equal(expected_val, actual_val):
                failures.append(
                    AssertionFailure(
                        field=f"{stream_name}.json.fields.{path}",
                        message=f"expected {expected_val!r}, got {actual_val!r}",
                    )
                )

    if "exists" in json_spec:
        for path in json_spec["exists"]:
            found, _ = _resolve_json_path(parsed, path)
            if not found:
                failures.append(
                    AssertionFailure(
                        field=f"{stream_name}.json.exists",
                        message=f"expected path {path!r} to exist",
                    )
                )

    if "not_exists" in json_spec:
        for path in json_spec["not_exists"]:
            found, _ = _resolve_json_path(parsed, path)
            if found:
                failures.append(
                    AssertionFailure(
                        field=f"{stream_name}.json.not_exists",
                        message=f"expected path {path!r} NOT to exist",
                    )
                )

    return failures


def evaluate_assertions(
    expect: dict[str, Any],
    actual_exit_code: int,
    stdout: str,
    stderr: str,
) -> list[AssertionFailure]:
    """Evaluate all assertions in `expect` against observed process output."""
    failures: list[AssertionFailure] = []

    if "exit_code" in expect:
        expected_ec = expect["exit_code"]
        if actual_exit_code != expected_ec:
            failures.append(
                AssertionFailure(
                    field="exit_code",
                    message=f"expected {expected_ec}, got {actual_exit_code}",
                )
            )

    if "stdout" in expect:
        failures.extend(_evaluate_stream("stdout", expect["stdout"], stdout))

    if "stderr" in expect:
        failures.extend(_evaluate_stream("stderr", expect["stderr"], stderr))

    return failures
