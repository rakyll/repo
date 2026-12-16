"""Declarative JSON route specification loader and validator."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

VALID_METHODS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"})
ALLOWED_ROUTE_KEYS = frozenset({"method", "path", "status", "headers", "body", "delay"})
ALLOWED_TOP_LEVEL_KEYS = frozenset({"routes"})


class SpecError(Exception):
    """Raised when a route specification is invalid."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        super().__init__("; ".join(errors))


@dataclass(frozen=True)
class Route:
    """A single validated mock HTTP route."""

    method: str
    path: str
    status: int = 200
    headers: dict[str, str] = field(default_factory=dict)
    body: Any = ""
    delay: float = 0.0

    @property
    def has_query(self) -> bool:
        return "?" in self.path

    def response_headers_and_body(self) -> tuple[dict[str, str], bytes]:
        """Return normalized headers (preserving user headers) and encoded body bytes."""
        headers = dict(self.headers)
        lower_keys = {k.lower() for k in headers}

        if self.body is None:
            body_bytes = b""
        elif isinstance(self.body, str):
            body_bytes = self.body.encode("utf-8")
            if "content-type" not in lower_keys and body_bytes:
                headers["Content-Type"] = "text/plain; charset=utf-8"
        else:
            body_bytes = json.dumps(self.body).encode("utf-8")
            if "content-type" not in lower_keys:
                headers["Content-Type"] = "application/json; charset=utf-8"

        return headers, body_bytes


@dataclass(frozen=True)
class RouteSpec:
    """Validated collection of routes."""

    routes: tuple[Route, ...]

    def match(self, method: str, request_target: str) -> tuple[Route | None, list[str]]:
        """Match an incoming method and request target.

        Returns (matched_route, allowed_methods_for_path).
        """
        norm_method = method.upper()
        parsed_path = urlparse(request_target).path
        allowed: list[str] = []

        for route in self.routes:
            path_matches = (
                request_target == route.path if route.has_query else parsed_path == route.path
            )
            if path_matches:
                if route.method not in allowed:
                    allowed.append(route.method)
                if route.method == norm_method:
                    return route, allowed

        return None, allowed


def validate_spec(data: Any) -> RouteSpec:
    """Validate parsed JSON data against the stubhttp route spec schema."""
    errors: list[str] = []

    if isinstance(data, dict):
        unknown_top = set(data.keys()) - ALLOWED_TOP_LEVEL_KEYS
        if unknown_top:
            errors.append(
                f"Unknown top-level field(s): {', '.join(sorted(unknown_top))}"
            )
        if "routes" not in data:
            errors.append("Top-level object must contain a 'routes' array")
            raise SpecError(errors)
        raw_routes = data["routes"]
    elif isinstance(data, list):
        raw_routes = data
    else:
        raise SpecError(["Spec root must be a JSON object with 'routes' or a JSON array"])

    if not isinstance(raw_routes, list):
        raise SpecError(["'routes' must be a JSON array"])

    routes: list[Route] = []
    seen_keys: set[tuple[str, str]] = set()

    for idx, item in enumerate(raw_routes):
        prefix = f"routes[{idx}]"
        if not isinstance(item, dict):
            errors.append(f"{prefix}: route entry must be a JSON object")
            continue

        unknown_keys = set(item.keys()) - ALLOWED_ROUTE_KEYS
        if unknown_keys:
            errors.append(
                f"{prefix}: unknown field(s): {', '.join(sorted(unknown_keys))}"
            )

        # method
        raw_method = item.get("method")
        if not isinstance(raw_method, str) or not raw_method.strip():
            errors.append(f"{prefix}.method: must be a non-empty HTTP method string")
            method = ""
        else:
            method = raw_method.strip().upper()
            if method not in VALID_METHODS:
                errors.append(
                    f"{prefix}.method: unsupported HTTP method '{raw_method}' "
                    f"(expected one of {', '.join(sorted(VALID_METHODS))})"
                )

        # path
        raw_path = item.get("path")
        if not isinstance(raw_path, str) or not raw_path.startswith("/"):
            errors.append(f"{prefix}.path: must be a string starting with '/'")
            path = ""
        elif any(ch.isspace() for ch in raw_path):
            errors.append(f"{prefix}.path: must not contain whitespace")
            path = ""
        else:
            path = raw_path

        # status
        raw_status = item.get("status", 200)
        if isinstance(raw_status, bool) or not isinstance(raw_status, int):
            errors.append(f"{prefix}.status: must be an integer between 100 and 599")
            status = 200
        elif not (100 <= raw_status <= 599):
            errors.append(f"{prefix}.status: {raw_status} is out of range (100..599)")
            status = raw_status
        else:
            status = raw_status

        # headers
        raw_headers = item.get("headers", {})
        headers: dict[str, str] = {}
        if not isinstance(raw_headers, dict):
            errors.append(f"{prefix}.headers: must be a JSON object of string key/value pairs")
        else:
            for hk, hv in raw_headers.items():
                if not isinstance(hk, str) or not hk.strip():
                    errors.append(f"{prefix}.headers: header name must be a non-empty string")
                elif not isinstance(hv, str):
                    errors.append(
                        f"{prefix}.headers['{hk}']: header value must be a string"
                    )
                else:
                    headers[hk] = hv

        # body
        body = item.get("body", "")

        # delay
        raw_delay = item.get("delay", 0.0)
        if isinstance(raw_delay, bool) or not isinstance(raw_delay, (int, float)):
            errors.append(f"{prefix}.delay: must be a non-negative number")
            delay = 0.0
        elif math.isnan(raw_delay) or math.isinf(raw_delay) or raw_delay < 0:
            errors.append(f"{prefix}.delay: must be a finite non-negative number")
            delay = 0.0
        else:
            delay = float(raw_delay)

        if method and path:
            key = (method, path)
            if key in seen_keys:
                errors.append(f"{prefix}: duplicate route for {method} {path}")
            else:
                seen_keys.add(key)

        routes.append(
            Route(
                method=method,
                path=path,
                status=status,
                headers=headers,
                body=body,
                delay=delay,
            )
        )

    if errors:
        raise SpecError(errors)

    return RouteSpec(routes=tuple(routes))


def load_spec(path: str | Path) -> RouteSpec:
    """Load and validate a route spec from a JSON file."""
    spec_path = Path(path)
    try:
        raw_text = spec_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise SpecError([f"Unable to read spec file '{spec_path}': {exc}"]) from exc

    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise SpecError([f"Invalid JSON in '{spec_path}': {exc}"]) from exc

    return validate_spec(data)
