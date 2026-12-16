"""Deterministic test data generation from JSON Schema (Draft 2020-12)."""

from __future__ import annotations

import copy
import math
import random
import string
from typing import Any

_ALPHABET = string.ascii_lowercase + string.digits


class SchemaError(ValueError):
    """Raised when a JSON Schema is invalid or unsatisfiable."""


def _resolve_ref(
    schema: dict[str, Any],
    root_schema: dict[str, Any],
    seen_refs: set[str],
) -> dict[str, Any]:
    """Resolve local JSON Pointer $ref (e.g. '#/$defs/Address')."""
    ref = schema.get("$ref")
    if not isinstance(ref, str):
        return schema
    if ref in seen_refs:
        raise SchemaError(f"Cyclic $ref detected: {ref}")
    if not ref.startswith("#/"):
        raise SchemaError(f"Unsupported $ref (only local '#/' refs are supported): {ref}")

    parts = ref[2:].split("/")
    target: Any = root_schema
    for raw_part in parts:
        part = raw_part.replace("~1", "/").replace("~0", "~")
        if isinstance(target, dict) and part in target:
            target = target[part]
        else:
            raise SchemaError(f"Unresolvable $ref: {ref}")

    if not isinstance(target, dict):
        raise SchemaError(f"$ref target must be a schema object: {ref}")

    merged = dict(target)
    for k, v in schema.items():
        if k != "$ref":
            merged[k] = v
    seen_refs.add(ref)
    if "$ref" in merged:
        return _resolve_ref(merged, root_schema, seen_refs)
    return merged


def _infer_type(schema: dict[str, Any]) -> str:
    """Infer a JSON Schema type when 'type' is omitted."""
    if "properties" in schema or "required" in schema:
        return "object"
    if "items" in schema or "prefixItems" in schema:
        return "array"
    if any(
        k in schema
        for k in ("minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum")
    ):
        return "number"
    if "minLength" in schema or "maxLength" in schema:
        return "string"
    return "string"


def _generate_string(schema: dict[str, Any], rng: random.Random) -> str:
    min_len = schema.get("minLength", 0)
    max_len = schema.get("maxLength")

    if not isinstance(min_len, int) or min_len < 0:
        raise SchemaError(f"Invalid minLength: {min_len!r}")
    if max_len is not None and (not isinstance(max_len, int) or max_len < 0):
        raise SchemaError(f"Invalid maxLength: {max_len!r}")

    if max_len is None:
        effective_min = max(min_len, 1) if min_len == 0 else min_len
        effective_max = max(effective_min, effective_min + 12)
    else:
        effective_min = min_len
        effective_max = max_len

    if effective_min > effective_max:
        raise SchemaError(
            f"minLength ({effective_min}) cannot exceed maxLength ({effective_max})"
        )

    length = rng.randint(effective_min, effective_max)
    return "".join(rng.choice(_ALPHABET) for _ in range(length))


def _generate_integer(schema: dict[str, Any], rng: random.Random) -> int:
    minimum = schema.get("minimum")
    maximum = schema.get("maximum")
    excl_min = schema.get("exclusiveMinimum")
    excl_max = schema.get("exclusiveMaximum")

    low: int | None = None
    high: int | None = None

    if minimum is not None:
        low = math.ceil(minimum)
    if excl_min is not None and not isinstance(excl_min, bool):
        excl_low = math.floor(excl_min) + 1
        low = excl_low if low is None else max(low, excl_low)

    if maximum is not None:
        high = math.floor(maximum)
    if excl_max is not None and not isinstance(excl_max, bool):
        excl_high = math.ceil(excl_max) - 1
        high = excl_high if high is None else min(high, excl_high)

    if low is None and high is None:
        low, high = 0, 100
    elif low is None:
        assert high is not None
        low = min(0, high - 100)
    elif high is None:
        high = max(100, low + 100)

    if low > high:
        raise SchemaError(f"Unsatisfiable integer bounds: [{low}, {high}]")

    return rng.randint(low, high)


def _generate_number(schema: dict[str, Any], rng: random.Random) -> float:
    minimum = schema.get("minimum")
    maximum = schema.get("maximum")
    excl_min = schema.get("exclusiveMinimum")
    excl_max = schema.get("exclusiveMaximum")

    low: float | None = None
    low_exclusive = False
    high: float | None = None
    high_exclusive = False

    if minimum is not None:
        low = float(minimum)
    if excl_min is not None and not isinstance(excl_min, bool):
        excl_val = float(excl_min)
        if low is None or excl_val >= low:
            low = excl_val
            low_exclusive = True

    if maximum is not None:
        high = float(maximum)
    if excl_max is not None and not isinstance(excl_max, bool):
        excl_val = float(excl_max)
        if high is None or excl_val <= high:
            high = excl_val
            high_exclusive = True

    if low is None and high is None:
        low, high = 0.0, 100.0
    elif low is None:
        assert high is not None
        low = min(0.0, high - 100.0)
    elif high is None:
        high = max(100.0, low + 100.0)

    if low > high or (low == high and (low_exclusive or high_exclusive)):
        raise SchemaError(f"Unsatisfiable number bounds: ({low}, {high})")

    if low == high:
        return low

    # Sample strictly inside (low, high) when exclusive bounds apply.
    for _ in range(16):
        raw = rng.uniform(low, high)
        val = round(raw, 4)
        if (val > low or (not low_exclusive and val >= low)) and (
            val < high or (not high_exclusive and val <= high)
        ):
            return val
        if (raw > low or (not low_exclusive and raw >= low)) and (
            raw < high or (not high_exclusive and raw <= high)
        ):
            return raw

    return (low + high) / 2.0


def _generate_array(
    schema: dict[str, Any],
    rng: random.Random,
    root_schema: dict[str, Any],
    seen_refs: set[str],
) -> list[Any]:
    min_items = schema.get("minItems", 0)
    max_items = schema.get("maxItems")

    if not isinstance(min_items, int) or min_items < 0:
        raise SchemaError(f"Invalid minItems: {min_items!r}")
    if max_items is not None and (not isinstance(max_items, int) or max_items < 0):
        raise SchemaError(f"Invalid maxItems: {max_items!r}")

    if max_items is None:
        effective_max = max(min_items, min_items + 3)
    else:
        effective_max = max_items

    if min_items > effective_max:
        raise SchemaError(
            f"minItems ({min_items}) cannot exceed maxItems ({effective_max})"
        )

    length = rng.randint(min_items, effective_max)
    prefix_items = schema.get("prefixItems")
    items_schema = schema.get("items", {"type": "string"})

    result: list[Any] = []
    for idx in range(length):
        if isinstance(prefix_items, list) and idx < len(prefix_items):
            subschema = prefix_items[idx]
        else:
            subschema = items_schema
        result.append(generate_value(subschema, rng, root_schema, set(seen_refs)))
    return result


def _generate_object(
    schema: dict[str, Any],
    rng: random.Random,
    root_schema: dict[str, Any],
    seen_refs: set[str],
) -> dict[str, Any]:
    properties = schema.get("properties", {})
    if not isinstance(properties, dict):
        raise SchemaError("'properties' must be an object")

    required_raw = schema.get("required", [])
    if not isinstance(required_raw, list):
        raise SchemaError("'required' must be an array")
    required = set(required_raw)

    result: dict[str, Any] = {}

    # Always generate required keys first, in deterministic order.
    for key in required_raw:
        prop_schema = properties.get(key, {"type": "string"})
        result[key] = generate_value(prop_schema, rng, root_schema, set(seen_refs))

    # For optional properties, deterministically decide whether to include each.
    for key, prop_schema in properties.items():
        if key in required:
            continue
        if rng.random() < 0.75:
            result[key] = generate_value(prop_schema, rng, root_schema, set(seen_refs))

    return result


def generate_value(
    schema: dict[str, Any] | bool,
    rng: random.Random,
    root_schema: dict[str, Any] | None = None,
    seen_refs: set[str] | None = None,
) -> Any:
    """Generate a single deterministic value matching the given JSON Schema."""
    if isinstance(schema, bool):
        if schema:
            return {}
        raise SchemaError("Cannot generate a value for boolean schema 'false'")

    if not isinstance(schema, dict):
        raise SchemaError(f"Schema must be an object or boolean, got {type(schema).__name__}")

    root = root_schema if root_schema is not None else schema
    refs = set(seen_refs) if seen_refs is not None else set()

    if "$ref" in schema:
        schema = _resolve_ref(schema, root, refs)

    if "const" in schema:
        return copy.deepcopy(schema["const"])

    if "enum" in schema:
        choices = schema["enum"]
        if not isinstance(choices, list) or not choices:
            raise SchemaError("'enum' must be a non-empty array")
        return copy.deepcopy(rng.choice(choices))

    schema_type = schema.get("type")
    if isinstance(schema_type, list):
        if not schema_type:
            raise SchemaError("'type' array must not be empty")
        chosen_type = rng.choice(schema_type)
    elif isinstance(schema_type, str):
        chosen_type = schema_type
    elif schema_type is None:
        chosen_type = _infer_type(schema)
    else:
        raise SchemaError(f"Invalid 'type' value: {schema_type!r}")

    if chosen_type == "object":
        return _generate_object(schema, rng, root, refs)
    if chosen_type == "array":
        return _generate_array(schema, rng, root, refs)
    if chosen_type == "string":
        return _generate_string(schema, rng)
    if chosen_type == "integer":
        return _generate_integer(schema, rng)
    if chosen_type == "number":
        return _generate_number(schema, rng)
    if chosen_type == "boolean":
        return rng.choice([True, False])
    if chosen_type == "null":
        return None

    raise SchemaError(f"Unsupported JSON Schema type: {chosen_type!r}")


def generate_fixtures(
    schema: dict[str, Any] | bool,
    count: int = 1,
    seed: int = 0,
) -> list[Any]:
    """Generate `count` deterministic fixture records from `schema`."""
    if count < 0:
        raise ValueError(f"count must be >= 0, got {count}")
    rng = random.Random(seed)
    root = schema if isinstance(schema, dict) else {}
    return [generate_value(schema, rng, root_schema=root) for _ in range(count)]
