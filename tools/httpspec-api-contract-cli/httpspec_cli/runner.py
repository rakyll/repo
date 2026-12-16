"""HTTP contract suite runner built on urllib.request."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .assertions import (
    AssertionResult,
    check_headers,
    check_json,
    check_latency,
    check_status,
)
from .variables import VariableError, extract_capture, interpolate_value


@dataclass
class ContractResult:
    """Execution result for a single contract step."""

    name: str
    method: str
    url: str
    passed: bool
    status: int | None = None
    latency_ms: float = 0.0
    assertions: list[AssertionResult] = field(default_factory=list)
    captured: dict[str, Any] = field(default_factory=dict)
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "method": self.method,
            "url": self.url,
            "passed": self.passed,
            "status": self.status,
            "latency_ms": round(self.latency_ms, 2),
            "assertions": [
                {"passed": a.passed, "kind": a.kind, "message": a.message}
                for a in self.assertions
            ],
            "captured": self.captured,
            "error": self.error,
        }


@dataclass
class SuiteResult:
    """Aggregate execution result for an entire contract suite."""

    suite_name: str
    base_url: str | None
    passed: bool
    total: int
    passed_count: int
    failed_count: int
    duration_ms: float
    contracts: list[ContractResult] = field(default_factory=list)
    variables: dict[str, Any] = field(default_factory=dict)
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "suite_name": self.suite_name,
            "base_url": self.base_url,
            "passed": self.passed,
            "total": self.total,
            "passed_count": self.passed_count,
            "failed_count": self.failed_count,
            "duration_ms": round(self.duration_ms, 2),
            "contracts": [c.to_dict() for c in self.contracts],
            "variables": self.variables,
            "error": self.error,
        }


def load_suite(path: str | Path) -> dict[str, Any]:
    """Load and validate basic structure of a JSON contract suite file."""
    suite_path = Path(path)
    if not suite_path.is_file():
        raise FileNotFoundError(f"Suite file not found: {suite_path}")
    with suite_path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError("Contract suite root must be a JSON object")
    return data


def _build_url(base_url: str | None, raw_path_or_url: str, query: dict[str, Any] | None) -> str:
    parsed = urllib.parse.urlsplit(raw_path_or_url)
    if parsed.scheme in ("http", "https"):
        url = raw_path_or_url
    elif base_url:
        base = base_url.rstrip("/")
        rel = raw_path_or_url if raw_path_or_url.startswith("/") else f"/{raw_path_or_url}"
        url = f"{base}{rel}"
    else:
        raise ValueError(
            f"Relative path {raw_path_or_url!r} requires 'base_url' in suite or --base-url flag"
        )

    if query:
        split = urllib.parse.urlsplit(url)
        existing_qs = urllib.parse.parse_qsl(split.query, keep_blank_values=True)
        extra_qs: list[tuple[str, str]] = []
        for k, v in query.items():
            if isinstance(v, list):
                for item in v:
                    extra_qs.append((str(k), str(item)))
            elif v is not None:
                extra_qs.append((str(k), str(v)))
        merged_qs = urllib.parse.urlencode(existing_qs + extra_qs)
        url = urllib.parse.urlunsplit((split.scheme, split.netloc, split.path, merged_qs, split.fragment))

    return url


def _prepare_body(request_spec: dict[str, Any], headers: dict[str, str]) -> bytes | None:
    has_json = "json" in request_spec and request_spec["json"] is not None
    has_body = "body" in request_spec and request_spec["body"] is not None
    if not has_json and not has_body:
        return None

    payload = request_spec["json"] if has_json else request_spec["body"]
    if has_json or isinstance(payload, (dict, list)):
        if not any(k.lower() == "content-type" for k in headers):
            headers["Content-Type"] = "application/json"
        return json.dumps(payload).encode("utf-8")
    if isinstance(payload, str):
        return payload.encode("utf-8")
    return json.dumps(payload).encode("utf-8")


def _perform_request(
    method: str,
    url: str,
    headers: dict[str, str],
    body_bytes: bytes | None,
    timeout_s: float,
) -> tuple[int, dict[str, str], bytes, float]:
    req = urllib.request.Request(url=url, data=body_bytes, headers=headers, method=method)
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            raw_body = resp.read()
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            resp_headers = {k: v for k, v in resp.headers.items()}
            return int(resp.status), resp_headers, raw_body, elapsed_ms
    except urllib.error.HTTPError as http_err:
        raw_body = http_err.read() if http_err.fp is not None else b""
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        resp_headers = {k: v for k, v in http_err.headers.items()} if http_err.headers else {}
        return int(http_err.code), resp_headers, raw_body, elapsed_ms


def run_suite(
    suite: dict[str, Any],
    base_url_override: str | None = None,
    var_overrides: dict[str, str] | None = None,
    timeout_override: float | None = None,
    bail: bool = False,
) -> SuiteResult:
    """Execute all contracts in a suite sequentially."""
    suite_start = time.perf_counter()
    suite_name = str(suite.get("name") or "Unnamed Contract Suite")
    base_url = base_url_override if base_url_override is not None else suite.get("base_url")
    if base_url is not None:
        base_url = str(base_url)

    default_timeout = float(
        timeout_override if timeout_override is not None else suite.get("timeout_s", 10.0)
    )
    default_headers = suite.get("headers") or {}
    if not isinstance(default_headers, dict):
        raise ValueError("Suite 'headers' must be a JSON object")

    variables: dict[str, Any] = {}
    suite_vars = suite.get("variables") or {}
    if not isinstance(suite_vars, dict):
        raise ValueError("Suite 'variables' must be a JSON object")
    variables.update(suite_vars)
    if var_overrides:
        variables.update(var_overrides)

    raw_contracts = suite.get("contracts")
    if raw_contracts is None:
        raw_contracts = suite.get("steps")
    if not isinstance(raw_contracts, list):
        raise ValueError("Suite must define a 'contracts' array")

    results: list[ContractResult] = []
    for idx, raw_contract in enumerate(raw_contracts):
        if not isinstance(raw_contract, dict):
            res = ContractResult(
                name=f"Contract #{idx + 1}",
                method="GET",
                url="",
                passed=False,
                error="Contract entry must be a JSON object",
            )
            results.append(res)
            if bail:
                break
            continue

        name = str(raw_contract.get("name") or f"Contract #{idx + 1}")
        req_spec = raw_contract.get("request")
        if not isinstance(req_spec, dict):
            res = ContractResult(
                name=name,
                method="GET",
                url="",
                passed=False,
                error="Contract must define a 'request' object",
            )
            results.append(res)
            if bail:
                break
            continue

        method = str(req_spec.get("method", "GET")).upper()
        raw_target = req_spec.get("url") if "url" in req_spec else req_spec.get("path", "/")

        try:
            interpolated_target = str(interpolate_value(raw_target, variables))
            interpolated_query = interpolate_value(req_spec.get("query"), variables)
            if interpolated_query is not None and not isinstance(interpolated_query, dict):
                raise ValueError("request.query must be an object")

            merged_headers_raw: dict[str, Any] = {**default_headers, **(req_spec.get("headers") or {})}
            interpolated_headers_any = interpolate_value(merged_headers_raw, variables)
            headers = {str(k): str(v) for k, v in interpolated_headers_any.items()}

            interpolated_req = dict(req_spec)
            if "json" in req_spec:
                interpolated_req["json"] = interpolate_value(req_spec["json"], variables)
            if "body" in req_spec:
                interpolated_req["body"] = interpolate_value(req_spec["body"], variables)

            url = _build_url(base_url, interpolated_target, interpolated_query)
            body_bytes = _prepare_body(interpolated_req, headers)
            req_timeout = float(req_spec.get("timeout_s", default_timeout))
        except (VariableError, ValueError) as exc:
            res = ContractResult(
                name=name,
                method=method,
                url=str(raw_target),
                passed=False,
                error=str(exc),
            )
            results.append(res)
            if bail:
                break
            continue

        try:
            status, resp_headers, resp_bytes, elapsed_ms = _perform_request(
                method=method,
                url=url,
                headers=headers,
                body_bytes=body_bytes,
                timeout_s=req_timeout,
            )
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            res = ContractResult(
                name=name,
                method=method,
                url=url,
                passed=False,
                error=f"Request failed: {exc}",
            )
            results.append(res)
            if bail:
                break
            continue

        json_parsed = False
        json_body: Any = None
        if resp_bytes:
            try:
                json_body = json.loads(resp_bytes.decode("utf-8"))
                json_parsed = True
            except (UnicodeDecodeError, json.JSONDecodeError):
                json_parsed = False

        assertions: list[AssertionResult] = []
        expect_raw = raw_contract.get("expect") or {}
        if not isinstance(expect_raw, dict):
            assertions.append(
                AssertionResult(passed=False, kind="expect", message="'expect' must be an object")
            )
        else:
            try:
                expect = interpolate_value(expect_raw, variables)
            except VariableError as exc:
                res = ContractResult(
                    name=name,
                    method=method,
                    url=url,
                    passed=False,
                    status=status,
                    latency_ms=elapsed_ms,
                    error=str(exc),
                )
                results.append(res)
                if bail:
                    break
                continue

            if "status" in expect and expect["status"] is not None:
                assertions.append(check_status(status, expect["status"]))
            if "max_latency_ms" in expect and expect["max_latency_ms"] is not None:
                assertions.append(check_latency(elapsed_ms, expect["max_latency_ms"]))
            if "headers" in expect and expect["headers"] is not None:
                assertions.extend(check_headers(resp_headers, expect["headers"]))
            if "json" in expect and expect["json"] is not None:
                assertions.extend(check_json(json_body, json_parsed, expect["json"]))

        captured: dict[str, Any] = {}
        capture_error: str | None = None
        capture_spec = raw_contract.get("capture") or {}
        if not isinstance(capture_spec, dict):
            capture_error = "'capture' must be an object"
        else:
            for var_name, spec in capture_spec.items():
                try:
                    val = extract_capture(
                        spec=spec,
                        status=status,
                        headers=resp_headers,
                        json_body=json_body,
                        json_parsed=json_parsed,
                    )
                    captured[str(var_name)] = val
                    variables[str(var_name)] = val
                except VariableError as exc:
                    capture_error = str(exc)
                    break

        all_assertions_ok = all(a.passed for a in assertions)
        contract_passed = all_assertions_ok and capture_error is None

        res = ContractResult(
            name=name,
            method=method,
            url=url,
            passed=contract_passed,
            status=status,
            latency_ms=elapsed_ms,
            assertions=assertions,
            captured=captured,
            error=capture_error,
        )
        results.append(res)
        if not contract_passed and bail:
            break

    total_ms = (time.perf_counter() - suite_start) * 1000.0
    passed_count = sum(1 for r in results if r.passed)
    failed_count = len(results) - passed_count
    suite_passed = failed_count == 0 and len(results) == len(raw_contracts)

    return SuiteResult(
        suite_name=suite_name,
        base_url=base_url,
        passed=suite_passed,
        total=len(results),
        passed_count=passed_count,
        failed_count=failed_count,
        duration_ms=total_ms,
        contracts=results,
        variables=variables,
    )
