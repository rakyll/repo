"""Variable interpolation, JSON path resolution, and capture utilities."""

from __future__ import annotations

import re
from typing import Any

_VAR_PATTERN = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_.-]*)\s*\}\}")
_EXACT_VAR_PATTERN = re.compile(r"^\{\{\s*([A-Za-z_][A-Za-z0-9_.-]*)\s*\}\}$")


class VariableError(ValueError):
    """Raised when variable interpolation or capture fails."""


def interpolate_value(value: Any, variables: dict[str, Any]) -> Any:
    """Recursively interpolate {{var}} placeholders in strings, lists, and dicts."""
    if isinstance(value, str):
        exact = _EXACT_VAR_PATTERN.match(value)
        if exact:
            name = exact.group(1)
            if name not in variables:
                raise VariableError(f"Undefined variable: {name}")
            return variables[name]

        def _replace(match: re.Match[str]) -> str:
            name = match.group(1)
            if name not in variables:
                raise VariableError(f"Undefined variable: {name}")
            return str(variables[name])

        return _VAR_PATTERN.sub(_replace, value)

    if isinstance(value, list):
        return [interpolate_value(item, variables) for item in value]

    if isinstance(value, dict):
        return {
            interpolate_value(k, variables) if isinstance(k, str) else k: interpolate_value(v, variables)
            for k, v in value.items()
        }

    return value


def parse_json_path(path: str) -> list[str | int]:
    """Parse dotted/bracketed path (e.g. '$.items[0].id' or 'items.0.id') into tokens."""
    cleaned = path.strip()
    if cleaned.startswith("$."):
        cleaned = cleaned[2:]
    elif cleaned == "$":
        return []
    elif cleaned.startswith("$["):
        cleaned = cleaned[1:]

    if not cleaned:
        return []

    tokens: list[str | int] = []
    # Split on dots while preserving [index] segments
    for segment in cleaned.split("."):
        if not segment:
            continue
        # Handle key[0][1] or [0]
        parts = re.findall(r"([^\[\]]+)|\[(\d+)\]", segment)
        if not parts:
            raise VariableError(f"Invalid JSON path segment: {segment!r}")
        for key_part, idx_part in parts:
            if key_part:
                if key_part.isdigit() and tokens and isinstance(tokens[-1], str):
                    # Allow numeric index as dotted segment like items.0.id
                    tokens.append(int(key_part))
                else:
                    tokens.append(key_part)
            elif idx_part:
                tokens.append(int(idx_part))
    return tokens


_MISSING = object()


def resolve_json_path(data: Any, path: str) -> tuple[bool, Any]:
    """Resolve a path in parsed JSON data. Returns (found, value)."""
    tokens = parse_json_path(path)
    current = data
    for token in tokens:
        if isinstance(token, int):
            if isinstance(current, list) and 0 <= token < len(current):
                current = current[token]
            elif isinstance(current, dict) and str(token) in current:
                current = current[str(token)]
            else:
                return False, None
        else:
            if isinstance(current, dict) and token in current:
                current = current[token]
            else:
                return False, None
    return True, current


def extract_capture(
    spec: Any,
    status: int,
    headers: dict[str, str],
    json_body: Any,
    json_parsed: bool,
) -> Any:
    """Extract a captured value from an HTTP response."""
    if isinstance(spec, str):
        if spec == "status":
            spec_dict: dict[str, Any] = {"from": "status"}
        elif spec.startswith("json:"):
            spec_dict = {"from": "json", "path": spec[5:]}
        elif spec.startswith("header:"):
            spec_dict = {"from": "header", "name": spec[7:]}
        else:
            raise VariableError(f"Invalid capture shorthand: {spec!r}")
    elif isinstance(spec, dict):
        spec_dict = spec
    else:
        raise VariableError(f"Capture spec must be string or object, got {type(spec).__name__}")

    source = spec_dict.get("from")
    has_default = "default" in spec_dict
    default_val = spec_dict.get("default")

    if source == "status":
        return status

    if source == "header":
        header_name = spec_dict.get("name")
        if not header_name or not isinstance(header_name, str):
            raise VariableError("Header capture requires 'name'")
        lowered = {k.lower(): v for k, v in headers.items()}
        if header_name.lower() in lowered:
            return lowered[header_name.lower()]
        if has_default:
            return default_val
        raise VariableError(f"Capture header not found: {header_name}")

    if source == "json":
        path = spec_dict.get("path")
        if path is None or not isinstance(path, str):
            raise VariableError("JSON capture requires 'path'")
        if not json_parsed:
            if has_default:
                return default_val
            raise VariableError(f"Cannot capture JSON path '{path}': response body is not valid JSON")
        found, value = resolve_json_path(json_body, path)
        if found:
            return value
        if has_default:
            return default_val
        raise VariableError(f"Capture JSON path not found: {path}")

    raise VariableError(f"Unsupported capture source: {source!r}")
