"""Contract assertion evaluators for status, latency, headers, and JSON bodies."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .variables import resolve_json_path


@dataclass
class AssertionResult:
    """Outcome of a single contract assertion."""

    passed: bool
    kind: str
    message: str


def _json_type_name(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def _matches_type(value: Any, expected_type: str) -> bool:
    actual = _json_type_name(value)
    if expected_type == "number":
        return actual in ("integer", "number")
    return actual == expected_type


def check_status(actual_status: int, expected: Any) -> AssertionResult:
    """Validate HTTP status code against an int or list of ints."""
    if isinstance(expected, int) and not isinstance(expected, bool):
        ok = actual_status == expected
        return AssertionResult(
            passed=ok,
            kind="status",
            message=f"status == {expected}" if ok else f"expected status {expected}, got {actual_status}",
        )
    if isinstance(expected, list) and all(isinstance(x, int) and not isinstance(x, bool) for x in expected):
        ok = actual_status in expected
        return AssertionResult(
            passed=ok,
            kind="status",
            message=f"status in {expected}" if ok else f"expected status in {expected}, got {actual_status}",
        )
    return AssertionResult(
        passed=False,
        kind="status",
        message=f"invalid status expectation: {expected!r}",
    )


def check_latency(elapsed_ms: float, max_latency_ms: Any) -> AssertionResult:
    """Validate response latency against max_latency_ms budget."""
    if not isinstance(max_latency_ms, (int, float)) or isinstance(max_latency_ms, bool) or max_latency_ms < 0:
        return AssertionResult(
            passed=False,
            kind="latency",
            message=f"invalid max_latency_ms value: {max_latency_ms!r}",
        )
    ok = elapsed_ms <= float(max_latency_ms)
    return AssertionResult(
        passed=ok,
        kind="latency",
        message=(
            f"latency {elapsed_ms:.2f}ms <= {max_latency_ms}ms"
            if ok
            else f"latency {elapsed_ms:.2f}ms exceeded budget {max_latency_ms}ms"
        ),
    )


def _evaluate_operators(
    target_label: str,
    found: bool,
    actual: Any,
    ops: dict[str, Any],
    kind: str,
) -> list[AssertionResult]:
    results: list[AssertionResult] = []
    known_ops = {
        "exists",
        "eq",
        "ne",
        "type",
        "contains",
        "regex",
        "gt",
        "gte",
        "lt",
        "lte",
        "length",
        "min_length",
        "max_length",
    }
    unknown = set(ops.keys()) - known_ops
    if unknown:
        results.append(
            AssertionResult(
                passed=False,
                kind=kind,
                message=f"{target_label}: unknown assertion operator(s): {', '.join(sorted(unknown))}",
            )
        )
        return results

    if "exists" in ops:
        want_exists = bool(ops["exists"])
        ok = found == want_exists
        results.append(
            AssertionResult(
                passed=ok,
                kind=kind,
                message=(
                    f"{target_label} exists={want_exists}"
                    if ok
                    else f"{target_label}: expected exists={want_exists}, got exists={found}"
                ),
            )
        )
        if not found:
            return results

    if not found:
        results.append(
            AssertionResult(
                passed=False,
                kind=kind,
                message=f"{target_label}: not found",
            )
        )
        return results

    if "eq" in ops:
        expected = ops["eq"]
        ok = actual == expected and type(actual) is not bool if isinstance(expected, int) and not isinstance(expected, bool) else actual == expected
        if isinstance(actual, bool) != isinstance(expected, bool):
            ok = False
        results.append(
            AssertionResult(
                passed=ok,
                kind=kind,
                message=f"{target_label} == {expected!r}" if ok else f"{target_label}: expected {expected!r}, got {actual!r}",
            )
        )

    if "ne" in ops:
        unexpected = ops["ne"]
        ok = actual != unexpected or (isinstance(actual, bool) != isinstance(unexpected, bool))
        results.append(
            AssertionResult(
                passed=ok,
                kind=kind,
                message=f"{target_label} != {unexpected!r}" if ok else f"{target_label}: expected != {unexpected!r}, got {actual!r}",
            )
        )

    if "type" in ops:
        expected_type = ops["type"]
        ok = isinstance(expected_type, str) and _matches_type(actual, expected_type)
        results.append(
            AssertionResult(
                passed=ok,
                kind=kind,
                message=(
                    f"{target_label} type is {expected_type}"
                    if ok
                    else f"{target_label}: expected type {expected_type}, got {_json_type_name(actual)}"
                ),
            )
        )

    if "contains" in ops:
        needle = ops["contains"]
        ok = False
        if isinstance(actual, str) and isinstance(needle, str):
            ok = needle in actual
        elif isinstance(actual, (list, dict)):
            ok = needle in actual
        results.append(
            AssertionResult(
                passed=ok,
                kind=kind,
                message=(
                    f"{target_label} contains {needle!r}"
                    if ok
                    else f"{target_label}: expected {actual!r} to contain {needle!r}"
                ),
            )
        )

    if "regex" in ops:
        pattern = ops["regex"]
        if not isinstance(pattern, str) or not isinstance(actual, str):
            results.append(
                AssertionResult(
                    passed=False,
                    kind=kind,
                    message=f"{target_label}: regex requires string value and pattern, got {_json_type_name(actual)}",
                )
            )
        else:
            try:
                ok = re.search(pattern, actual) is not None
                results.append(
                    AssertionResult(
                        passed=ok,
                        kind=kind,
                        message=(
                            f"{target_label} matches /{pattern}/"
                            if ok
                            else f"{target_label}: {actual!r} did not match /{pattern}/"
                        ),
                    )
                )
            except re.error as exc:
                results.append(
                    AssertionResult(
                        passed=False,
                        kind=kind,
                        message=f"{target_label}: invalid regex {pattern!r}: {exc}",
                    )
                )

    for cmp_op, fn in (
        ("gt", lambda a, b: a > b),
        ("gte", lambda a, b: a >= b),
        ("lt", lambda a, b: a < b),
        ("lte", lambda a, b: a <= b),
    ):
        if cmp_op in ops:
            bound = ops[cmp_op]
            if (
                isinstance(actual, (int, float))
                and not isinstance(actual, bool)
                and isinstance(bound, (int, float))
                and not isinstance(bound, bool)
            ):
                ok = fn(actual, bound)
                results.append(
                    AssertionResult(
                        passed=ok,
                        kind=kind,
                        message=(
                            f"{target_label} {cmp_op} {bound}"
                            if ok
                            else f"{target_label}: expected {actual} {cmp_op} {bound}"
                        ),
                    )
                )
            else:
                results.append(
                    AssertionResult(
                        passed=False,
                        kind=kind,
                        message=f"{target_label}: {cmp_op} requires numeric values, got {actual!r} and {bound!r}",
                    )
                )

    if "length" in ops:
        expected_len = ops["length"]
        if isinstance(actual, (str, list, dict)) and isinstance(expected_len, int) and not isinstance(expected_len, bool):
            ok = len(actual) == expected_len
            results.append(
                AssertionResult(
                    passed=ok,
                    kind=kind,
                    message=(
                        f"{target_label} length == {expected_len}"
                        if ok
                        else f"{target_label}: expected length {expected_len}, got {len(actual)}"
                    ),
                )
            )
        else:
            results.append(
                AssertionResult(
                    passed=False,
                    kind=kind,
                    message=f"{target_label}: length requires sized value and int",
                )
            )

    if "min_length" in ops:
        min_len = ops["min_length"]
        if isinstance(actual, (str, list, dict)) and isinstance(min_len, int) and not isinstance(min_len, bool):
            ok = len(actual) >= min_len
            results.append(
                AssertionResult(
                    passed=ok,
                    kind=kind,
                    message=(
                        f"{target_label} length >= {min_len}"
                        if ok
                        else f"{target_label}: expected length >= {min_len}, got {len(actual)}"
                    ),
                )
            )
        else:
            results.append(
                AssertionResult(
                    passed=False,
                    kind=kind,
                    message=f"{target_label}: min_length requires sized value and int",
                )
            )

    if "max_length" in ops:
        max_len = ops["max_length"]
        if isinstance(actual, (str, list, dict)) and isinstance(max_len, int) and not isinstance(max_len, bool):
            ok = len(actual) <= max_len
            results.append(
                AssertionResult(
                    passed=ok,
                    kind=kind,
                    message=(
                        f"{target_label} length <= {max_len}"
                        if ok
                        else f"{target_label}: expected length <= {max_len}, got {len(actual)}"
                    ),
                )
            )
        else:
            results.append(
                AssertionResult(
                    passed=False,
                    kind=kind,
                    message=f"{target_label}: max_length requires sized value and int",
                )
            )

    return results


def check_headers(actual_headers: dict[str, str], expected_headers: Any) -> list[AssertionResult]:
    """Validate response headers (case-insensitive keys)."""
    if not isinstance(expected_headers, dict):
        return [
            AssertionResult(
                passed=False,
                kind="header",
                message=f"expect.headers must be an object, got {type(expected_headers).__name__}",
            )
        ]

    lowered = {k.lower(): v for k, v in actual_headers.items()}
    results: list[AssertionResult] = []
    for name, rule in expected_headers.items():
        found = name.lower() in lowered
        actual = lowered.get(name.lower())
        if isinstance(rule, dict):
            results.extend(_evaluate_operators(f"header[{name}]", found, actual, rule, kind="header"))
        else:
            results.extend(_evaluate_operators(f"header[{name}]", found, actual, {"eq": rule}, kind="header"))
    return results


def check_json(json_body: Any, json_parsed: bool, json_spec: Any) -> list[AssertionResult]:
    """Validate parsed JSON response body against list or dict assertion specs."""
    if not json_parsed:
        return [
            AssertionResult(
                passed=False,
                kind="json",
                message="response body is not valid JSON",
            )
        ]

    results: list[AssertionResult] = []
    if isinstance(json_spec, list):
        for idx, item in enumerate(json_spec):
            if not isinstance(item, dict) or "path" not in item:
                results.append(
                    AssertionResult(
                        passed=False,
                        kind="json",
                        message=f"json assertion #{idx} must be an object with 'path'",
                    )
                )
                continue
            path = str(item["path"])
            ops = {k: v for k, v in item.items() if k != "path"}
            if not ops:
                ops = {"exists": True}
            found, actual = resolve_json_path(json_body, path)
            results.extend(_evaluate_operators(f"json[{path}]", found, actual, ops, kind="json"))
        return results

    if isinstance(json_spec, dict):
        for path, rule in json_spec.items():
            found, actual = resolve_json_path(json_body, str(path))
            if isinstance(rule, dict):
                results.extend(_evaluate_operators(f"json[{path}]", found, actual, rule, kind="json"))
            else:
                results.extend(_evaluate_operators(f"json[{path}]", found, actual, {"eq": rule}, kind="json"))
        return results

    return [
        AssertionResult(
            passed=False,
            kind="json",
            message=f"expect.json must be a list or object, got {type(json_spec).__name__}",
        )
    ]
