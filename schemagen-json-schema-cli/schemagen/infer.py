"""Core JSON Schema (Draft 2020-12) inference engine."""

from __future__ import annotations

import csv
import io
import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DRAFT_2020_12 = "https://json-schema.org/draft/2020-12/schema"
_INT_RE = re.compile(r"^[+-]?(?:0|[1-9]\d*)$")


class SchemaParseError(Exception):
    """Raised when input data cannot be parsed in the requested format."""


@dataclass(frozen=True)
class InferenceOptions:
    """Configuration options for schema inference."""

    infer_bounds: bool = False
    infer_enums: bool = False
    max_enum_values: int = 10
    title: str | None = None
    strict: bool = False


@dataclass
class InferenceResult:
    """Result of inferring a JSON Schema from samples."""

    schema: dict[str, Any]
    warnings: list[str] = field(default_factory=list)
    detected_format: str = "json"
    sample_count: int = 0


def _coerce_csv_value(raw: str | None) -> Any:
    if raw is None or raw == "":
        return None
    lower = raw.lower()
    if lower == "true":
        return True
    if lower == "false":
        return False
    if _INT_RE.match(raw):
        return int(raw)
    try:
        num = float(raw)
        if math.isfinite(num):
            return num
    except ValueError:
        pass
    return raw


def _detect_format(text: str, filename: str | None) -> str:
    if filename and filename != "-":
        suffix = Path(filename).suffix.lower()
        if suffix == ".json":
            return "json"
        if suffix in {".jsonl", ".ndjson"}:
            return "jsonl"
        if suffix == ".csv":
            return "csv"

    stripped = text.strip()
    if not stripped:
        return "json"
    try:
        json.loads(stripped)
        return "json"
    except json.JSONDecodeError:
        pass

    lines = [line for line in stripped.splitlines() if line.strip()]
    if lines:
        try:
            for line in lines:
                json.loads(line)
            return "jsonl"
        except json.JSONDecodeError:
            pass

    if "," in stripped or "\n" in stripped:
        return "csv"
    return "json"


def load_samples(
    text: str,
    input_format: str = "auto",
    filename: str | None = None,
) -> tuple[list[Any], str]:
    """Parse input text into a list of sample values and the resolved format."""
    fmt = input_format.lower()
    if fmt == "auto":
        fmt = _detect_format(text, filename)

    if fmt == "json":
        if not text.strip():
            raise SchemaParseError("Empty JSON input.")
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise SchemaParseError(f"Invalid JSON input: {exc}") from exc
        return [data], "json"

    if fmt == "jsonl":
        samples: list[Any] = []
        for idx, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                samples.append(json.loads(stripped))
            except json.JSONDecodeError as exc:
                raise SchemaParseError(f"Invalid JSONL on line {idx}: {exc}") from exc
        return samples, "jsonl"

    if fmt == "csv":
        if not text.strip():
            return [], "csv"
        try:
            reader = csv.DictReader(io.StringIO(text))
            if reader.fieldnames is None:
                return [], "csv"
            samples = []
            for idx, row in enumerate(reader, start=2):
                if None in row:
                    raise SchemaParseError(
                        f"Malformed CSV row {idx}: extra columns beyond header."
                    )
                coerced = {key: _coerce_csv_value(val) for key, val in row.items()}
                samples.append(coerced)
        except csv.Error as exc:
            raise SchemaParseError(f"Invalid CSV input: {exc}") from exc
        return samples, "csv"

    raise SchemaParseError(f"Unsupported input format: {input_format}")


class _SchemaNode:
    """Mutable accumulator for inferring a JSON Schema node."""

    def __init__(self, max_enum_values: int = 10) -> None:
        self.count: int = 0
        self.types: set[str] = set()
        self.num_min: int | float | None = None
        self.num_max: int | float | None = None
        self.str_min_len: int | None = None
        self.str_max_len: int | None = None
        self.arr_min_items: int | None = None
        self.arr_max_items: int | None = None
        self.arr_count: int = 0
        self.obj_count: int = 0
        self.prop_nodes: dict[str, _SchemaNode] = {}
        self.prop_counts: dict[str, int] = {}
        self.item_node: _SchemaNode | None = None
        self._max_enum_values = max_enum_values
        self._enum_seen: dict[tuple[str, Any], Any] = {}
        self._enum_overflow: bool = False

    def observe(self, value: Any) -> None:
        self.count += 1
        if value is None:
            self.types.add("null")
            return
        if isinstance(value, bool):
            self.types.add("boolean")
            self._record_enum("boolean", value)
            return
        if isinstance(value, int):
            self.types.add("integer")
            self._update_num_bounds(value)
            self._record_enum("integer", value)
            return
        if isinstance(value, float):
            self.types.add("number")
            self._update_num_bounds(value)
            self._record_enum("number", value)
            return
        if isinstance(value, str):
            self.types.add("string")
            length = len(value)
            self.str_min_len = length if self.str_min_len is None else min(self.str_min_len, length)
            self.str_max_len = length if self.str_max_len is None else max(self.str_max_len, length)
            self._record_enum("string", value)
            return
        if isinstance(value, list):
            self.types.add("array")
            self.arr_count += 1
            length = len(value)
            self.arr_min_items = length if self.arr_min_items is None else min(self.arr_min_items, length)
            self.arr_max_items = length if self.arr_max_items is None else max(self.arr_max_items, length)
            if self.item_node is None:
                self.item_node = _SchemaNode(max_enum_values=self._max_enum_values)
            for item in value:
                self.item_node.observe(item)
            return
        if isinstance(value, dict):
            self.types.add("object")
            self.obj_count += 1
            for key, val in value.items():
                key_str = str(key)
                self.prop_counts[key_str] = self.prop_counts.get(key_str, 0) + 1
                if key_str not in self.prop_nodes:
                    self.prop_nodes[key_str] = _SchemaNode(max_enum_values=self._max_enum_values)
                self.prop_nodes[key_str].observe(val)
            return
        raise SchemaParseError(f"Unsupported value type for JSON Schema: {type(value).__name__}")

    def _update_num_bounds(self, value: int | float) -> None:
        self.num_min = value if self.num_min is None else min(self.num_min, value)
        self.num_max = value if self.num_max is None else max(self.num_max, value)

    def _record_enum(self, type_name: str, value: Any) -> None:
        if self._enum_overflow:
            return
        key = (type_name, value)
        if key not in self._enum_seen:
            if len(self._enum_seen) >= self._max_enum_values:
                self._enum_overflow = True
                self._enum_seen.clear()
                return
            self._enum_seen[key] = value

    def to_schema(self, options: InferenceOptions, warnings: list[str], path: str = "$") -> dict[str, Any]:
        schema: dict[str, Any] = {}
        resolved_types = set(self.types)
        if "integer" in resolved_types and "number" in resolved_types:
            resolved_types.discard("integer")

        ordered_types = sorted(t for t in resolved_types if t != "null")
        if "null" in resolved_types:
            ordered_types.append("null")

        non_null_types = [t for t in ordered_types if t != "null"]
        if len(non_null_types) > 1:
            warnings.append(
                f"Heterogeneous types at {path}: {', '.join(ordered_types)}."
            )

        if len(ordered_types) == 1:
            schema["type"] = ordered_types[0]
        elif len(ordered_types) > 1:
            schema["type"] = ordered_types

        if options.infer_bounds:
            if "integer" in resolved_types or "number" in resolved_types:
                if self.num_min is not None:
                    schema["minimum"] = self.num_min
                if self.num_max is not None:
                    schema["maximum"] = self.num_max
            if "string" in resolved_types:
                if self.str_min_len is not None:
                    schema["minLength"] = self.str_min_len
                if self.str_max_len is not None:
                    schema["maxLength"] = self.str_max_len
            if "array" in resolved_types:
                if self.arr_min_items is not None:
                    schema["minItems"] = self.arr_min_items
                if self.arr_max_items is not None:
                    schema["maxItems"] = self.arr_max_items

        if options.infer_enums and not self._enum_overflow and self._enum_seen:
            # Emit enum only when node has scalar observations and no object/array types
            if not ({"object", "array"} & resolved_types):
                enum_vals = [
                    val
                    for (_, val) in sorted(
                        self._enum_seen.keys(),
                        key=lambda item: (
                            item[0],
                            (0, item[1]) if item[0] in ("integer", "number") else (1, str(item[1])),
                        ),
                    )
                ]
                schema["enum"] = enum_vals

        if "object" in resolved_types:
            properties: dict[str, Any] = {}
            required: list[str] = []
            for key in sorted(self.prop_nodes.keys()):
                child_path = f"{path}.{key}"
                properties[key] = self.prop_nodes[key].to_schema(options, warnings, child_path)
                if self.prop_counts.get(key, 0) == self.obj_count:
                    required.append(key)
            schema["properties"] = properties
            if required:
                schema["required"] = required

        if "array" in resolved_types:
            if self.item_node is not None and self.item_node.count > 0:
                schema["items"] = self.item_node.to_schema(options, warnings, f"{path}[]")
            else:
                warnings.append(f"Array at {path} has no elements to infer item schema.")
                schema["items"] = {}

        return schema


def infer_schema(
    samples: list[Any],
    options: InferenceOptions | None = None,
    detected_format: str = "json",
) -> InferenceResult:
    """Infer a JSON Schema (Draft 2020-12) from a list of sample values."""
    opts = options or InferenceOptions()
    warnings: list[str] = []

    root: dict[str, Any] = {"$schema": DRAFT_2020_12}
    if opts.title:
        root["title"] = opts.title

    if not samples:
        warnings.append("Input contains no data samples.")
        return InferenceResult(
            schema=root,
            warnings=warnings,
            detected_format=detected_format,
            sample_count=0,
        )

    node = _SchemaNode(max_enum_values=opts.max_enum_values)
    for sample in samples:
        node.observe(sample)

    inferred = node.to_schema(opts, warnings, path="$")
    root.update(inferred)

    return InferenceResult(
        schema=root,
        warnings=warnings,
        detected_format=detected_format,
        sample_count=len(samples),
    )
