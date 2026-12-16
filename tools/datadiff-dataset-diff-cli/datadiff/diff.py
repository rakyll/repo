"""Core dataset diffing logic for datadiff."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from datadiff.parser import Dataset


class DiffError(Exception):
    """Raised when datasets cannot be diffed due to invalid keys or options."""


@dataclass
class SchemaDrift:
    """Column-level differences between left and right datasets."""

    added_columns: list[str] = field(default_factory=list)
    removed_columns: list[str] = field(default_factory=list)

    @property
    def has_drift(self) -> bool:
        return bool(self.added_columns or self.removed_columns)

    def to_dict(self) -> dict[str, list[str]]:
        return {
            "added_columns": list(self.added_columns),
            "removed_columns": list(self.removed_columns),
        }


@dataclass
class FieldChange:
    """A single field-level change within a matched row."""

    column: str
    left: Any
    right: Any

    def to_dict(self) -> dict[str, Any]:
        return {
            "column": self.column,
            "left": self.left,
            "right": self.right,
        }


@dataclass
class RowChange:
    """Row-level changes for a single key present in both datasets."""

    key: dict[str, Any]
    changes: list[FieldChange]

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": dict(self.key),
            "changes": [c.to_dict() for c in self.changes],
        }


@dataclass
class DiffResult:
    """Complete diff result between two datasets."""

    keys: list[str]
    schema_drift: SchemaDrift
    added_rows: list[dict[str, Any]] = field(default_factory=list)
    removed_rows: list[dict[str, Any]] = field(default_factory=list)
    changed_rows: list[RowChange] = field(default_factory=list)

    @property
    def has_diff(self) -> bool:
        return (
            self.schema_drift.has_drift
            or bool(self.added_rows)
            or bool(self.removed_rows)
            or bool(self.changed_rows)
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "has_diff": self.has_diff,
            "keys": list(self.keys),
            "summary": {
                "added_columns": len(self.schema_drift.added_columns),
                "removed_columns": len(self.schema_drift.removed_columns),
                "added_rows": len(self.added_rows),
                "removed_rows": len(self.removed_rows),
                "changed_rows": len(self.changed_rows),
            },
            "schema_drift": self.schema_drift.to_dict(),
            "added_rows": self.added_rows,
            "removed_rows": self.removed_rows,
            "changed_rows": [r.to_dict() for r in self.changed_rows],
        }


def _to_finite_float(value: Any) -> float | None:
    """Convert numeric or numeric-string values (excluding booleans) to finite float."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        num = float(value)
        return num if math.isfinite(num) else None
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        try:
            num = float(stripped)
        except ValueError:
            return None
        return num if math.isfinite(num) else None
    return None


def values_equal(left: Any, right: Any, tolerance: float | None = None) -> bool:
    """Compare two field values, optionally using a numeric tolerance."""
    if tolerance is not None:
        left_num = _to_finite_float(left)
        right_num = _to_finite_float(right)
        if left_num is not None and right_num is not None:
            return abs(left_num - right_num) <= tolerance

    if isinstance(left, bool) or isinstance(right, bool):
        return type(left) is type(right) and left == right

    return left == right


def _index_rows(
    dataset: Dataset,
    keys: list[str],
    side: str,
) -> dict[tuple[Any, ...], dict[str, Any]]:
    col_set = set(dataset.columns)
    missing_cols = [k for k in keys if k not in col_set]
    if missing_cols:
        raise DiffError(
            f"Key column(s) {missing_cols} not found in {side} dataset columns {dataset.columns}."
        )

    index: dict[tuple[Any, ...], dict[str, Any]] = {}
    for row_idx, row in enumerate(dataset.rows, start=1):
        for k in keys:
            if k not in row:
                raise DiffError(
                    f"Row {row_idx} in {side} dataset is missing key field '{k}'."
                )
        key_tuple = tuple(row[k] for k in keys)
        if key_tuple in index:
            key_repr = {k: row[k] for k in keys}
            raise DiffError(f"Duplicate key {key_repr} found in {side} dataset.")
        index[key_tuple] = row
    return index


def _filter_row(row: dict[str, Any], ignore_set: set[str]) -> dict[str, Any]:
    if not ignore_set:
        return dict(row)
    return {k: v for k, v in row.items() if k not in ignore_set}


def diff_datasets(
    left: Dataset,
    right: Dataset,
    keys: list[str],
    ignore_cols: list[str] | set[str] | None = None,
    tolerance: float | None = None,
) -> DiffResult:
    """Diff two datasets by key column(s), detecting schema drift and row/field changes."""
    if not keys:
        raise DiffError("At least one key column must be specified.")
    if len(set(keys)) != len(keys):
        raise DiffError(f"Duplicate key column names specified: {keys}.")

    ignore_set = set(ignore_cols or ())
    ignored_keys = [k for k in keys if k in ignore_set]
    if ignored_keys:
        raise DiffError(f"Cannot ignore key column(s): {ignored_keys}.")

    if tolerance is not None:
        if not math.isfinite(tolerance) or tolerance < 0:
            raise DiffError("Tolerance must be a non-negative finite number.")

    left_index = _index_rows(left, keys, "left")
    right_index = _index_rows(right, keys, "right")

    left_cols = [c for c in left.columns if c not in ignore_set]
    right_cols = [c for c in right.columns if c not in ignore_set]
    left_col_set = set(left_cols)
    right_col_set = set(right_cols)

    schema_drift = SchemaDrift(
        added_columns=[c for c in right_cols if c not in left_col_set],
        removed_columns=[c for c in left_cols if c not in right_col_set],
    )

    key_set = set(keys)
    common_cols = [c for c in left_cols if c in right_col_set and c not in key_set]

    removed_rows: list[dict[str, Any]] = []
    changed_rows: list[RowChange] = []
    for key_tuple, left_row in left_index.items():
        if key_tuple not in right_index:
            removed_rows.append(_filter_row(left_row, ignore_set))
            continue

        right_row = right_index[key_tuple]
        field_changes: list[FieldChange] = []
        for col in common_cols:
            in_left = col in left_row
            in_right = col in right_row
            if not in_left and not in_right:
                continue
            left_val = left_row.get(col)
            right_val = right_row.get(col)
            if in_left != in_right or not values_equal(left_val, right_val, tolerance=tolerance):
                field_changes.append(FieldChange(column=col, left=left_val, right=right_val))

        if field_changes:
            changed_rows.append(
                RowChange(
                    key={k: left_row[k] for k in keys},
                    changes=field_changes,
                )
            )

    added_rows = [
        _filter_row(right_row, ignore_set)
        for key_tuple, right_row in right_index.items()
        if key_tuple not in left_index
    ]

    return DiffResult(
        keys=list(keys),
        schema_drift=schema_drift,
        added_rows=added_rows,
        removed_rows=removed_rows,
        changed_rows=changed_rows,
    )
