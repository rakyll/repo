"""Core dataset cleaning, normalization, and format conversion logic."""

from __future__ import annotations

import csv
import io
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterable, Sequence

SUPPORTED_FORMATS = ("csv", "tsv", "json", "jsonl")
DEFAULT_NULL_TOKENS = ("", "null", "none", "na", "n/a", "nan", "nil")

_EXT_TO_FORMAT = {
    ".csv": "csv",
    ".tsv": "tsv",
    ".json": "json",
    ".jsonl": "jsonl",
    ".ndjson": "jsonl",
}


@dataclass
class CleanConfig:
    """Configuration for dataset cleaning and conversion."""

    input_format: str = "auto"
    output_format: str = "auto"
    trim: bool = True
    normalize_nulls: bool = True
    null_tokens: tuple[str, ...] = DEFAULT_NULL_TOKENS
    null_case_insensitive: bool = True
    null_output: str = ""
    flatten: bool = False
    flatten_sep: str = "."
    rename: dict[str, str] = field(default_factory=dict)
    select: list[str] | None = None
    dedupe: bool = False
    dedupe_by: list[str] | None = None
    drop_empty_rows: bool = False
    compact: bool = False


@dataclass
class CleanSummary:
    """Deterministic summary of dataset cleaning operations."""

    input_format: str
    output_format: str
    rows_in: int
    rows_out: int
    rows_deduped: int
    empty_rows_dropped: int
    columns_in: list[str]
    columns_out: list[str]
    cells_trimmed: int
    nulls_standardized: int
    flattened: bool
    renamed_columns: dict[str, str]
    selected_columns: list[str] | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def infer_format_from_path(path: str | Path | None) -> str | None:
    """Infer dataset format from a file path extension."""
    if path is None or str(path) == "-":
        return None
    ext = Path(path).suffix.lower()
    return _EXT_TO_FORMAT.get(ext)


def detect_format_from_content(text: str) -> str:
    """Heuristically and deterministically detect format from raw text."""
    stripped = text.lstrip()
    if not stripped:
        return "csv"

    if stripped.startswith("["):
        try:
            parsed = json.loads(stripped)
            if isinstance(parsed, list):
                return "json"
        except json.JSONDecodeError:
            pass

    if stripped.startswith("{"):
        lines = [ln for ln in stripped.splitlines() if ln.strip()]
        if len(lines) > 1:
            all_json_lines = True
            for ln in lines:
                try:
                    json.loads(ln)
                except json.JSONDecodeError:
                    all_json_lines = False
                    break
            if all_json_lines:
                return "jsonl"
        try:
            parsed = json.loads(stripped)
            if isinstance(parsed, dict):
                return "json"
        except json.JSONDecodeError:
            pass

    first_line = stripped.splitlines()[0]
    if "\t" in first_line:
        return "tsv"
    return "csv"


def resolve_input_format(
    requested: str,
    input_path: str | Path | None,
    text: str,
) -> str:
    """Resolve input format from explicit flag, path extension, or content."""
    fmt = requested.lower()
    if fmt != "auto":
        if fmt not in SUPPORTED_FORMATS:
            raise ValueError(f"Unsupported input format: {requested!r}")
        return fmt
    by_ext = infer_format_from_path(input_path)
    if by_ext is not None:
        return by_ext
    return detect_format_from_content(text)


def resolve_output_format(
    requested: str,
    output_path: str | Path | None,
    input_format: str,
) -> str:
    """Resolve output format from explicit flag, path extension, or input format."""
    fmt = requested.lower()
    if fmt != "auto":
        if fmt not in SUPPORTED_FORMATS:
            raise ValueError(f"Unsupported output format: {requested!r}")
        return fmt
    by_ext = infer_format_from_path(output_path)
    if by_ext is not None:
        return by_ext
    return input_format


def _parse_delimited(text: str, delimiter: str) -> tuple[list[str], list[dict[str, Any]]]:
    if not text.strip():
        return [], []
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    rows_raw = list(reader)
    if not rows_raw:
        return [], []

    headers = list(rows_raw[0])
    records: list[dict[str, Any]] = []
    for raw in rows_raw[1:]:
        while len(raw) > len(headers):
            headers.append(f"col_{len(headers) + 1}")
        rec: dict[str, Any] = {}
        for idx, col in enumerate(headers):
            rec[col] = raw[idx] if idx < len(raw) else ""
        records.append(rec)
    return headers, records


def _parse_json(text: str) -> tuple[list[str], list[dict[str, Any]]]:
    if not text.strip():
        return [], []
    data = json.loads(text)
    if isinstance(data, dict):
        records = [data]
    elif isinstance(data, list):
        for idx, item in enumerate(data):
            if not isinstance(item, dict):
                raise ValueError(
                    f"JSON array element at index {idx} must be an object, got {type(item).__name__}"
                )
        records = list(data)
    else:
        raise ValueError(f"JSON input must be an array of objects or an object, got {type(data).__name__}")
    return _collect_columns(records), records


def _parse_jsonl(text: str) -> tuple[list[str], list[dict[str, Any]]]:
    records: list[dict[str, Any]] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped:
            continue
        obj = json.loads(stripped)
        if not isinstance(obj, dict):
            raise ValueError(
                f"JSONL line {line_no} must be a JSON object, got {type(obj).__name__}"
            )
        records.append(obj)
    return _collect_columns(records), records


def _collect_columns(records: Sequence[dict[str, Any]]) -> list[str]:
    cols: list[str] = []
    seen: set[str] = set()
    for rec in records:
        for key in rec.keys():
            key_str = str(key)
            if key_str not in seen:
                seen.add(key_str)
                cols.append(key_str)
    return cols


def parse_dataset(text: str, fmt: str) -> tuple[list[str], list[dict[str, Any]]]:
    """Parse raw text in the specified format into (columns, records)."""
    if fmt == "csv":
        return _parse_delimited(text, ",")
    if fmt == "tsv":
        return _parse_delimited(text, "\t")
    if fmt == "json":
        return _parse_json(text)
    if fmt == "jsonl":
        return _parse_jsonl(text)
    raise ValueError(f"Unsupported format: {fmt!r}")


def flatten_dict(
    obj: dict[str, Any],
    sep: str = ".",
    prefix: str = "",
) -> dict[str, Any]:
    """Recursively flatten nested dictionaries deterministically."""
    result: dict[str, Any] = {}
    for key, value in obj.items():
        new_key = f"{prefix}{sep}{key}" if prefix else str(key)
        if isinstance(value, dict):
            if value:
                result.update(flatten_dict(value, sep=sep, prefix=new_key))
            else:
                result[new_key] = None
        else:
            result[new_key] = value
    return result


def _canonical_value(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return json.dumps(value, sort_keys=True, ensure_ascii=False)
    return value


def _serialize_cell(value: Any, null_output: str) -> str:
    if value is None:
        return null_output
    if isinstance(value, (dict, list)):
        return json.dumps(value, sort_keys=True, ensure_ascii=False)
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def serialize_dataset(
    columns: Sequence[str],
    records: Sequence[dict[str, Any]],
    fmt: str,
    *,
    null_output: str = "",
    compact: bool = False,
) -> str:
    """Serialize cleaned records and columns to the target format."""
    if fmt in ("csv", "tsv"):
        if not columns:
            return ""
        delimiter = "," if fmt == "csv" else "\t"
        buf = io.StringIO()
        writer = csv.writer(buf, delimiter=delimiter, lineterminator="\n")
        writer.writerow(list(columns))
        for rec in records:
            writer.writerow([_serialize_cell(rec.get(col), null_output) for col in columns])
        return buf.getvalue()

    ordered_records = [{col: rec.get(col) for col in columns} for rec in records]
    if fmt == "json":
        indent = None if compact else 2
        return json.dumps(ordered_records, indent=indent, ensure_ascii=False) + "\n"
    if fmt == "jsonl":
        if not ordered_records:
            return ""
        return "".join(
            json.dumps(rec, ensure_ascii=False) + "\n" for rec in ordered_records
        )
    raise ValueError(f"Unsupported output format: {fmt!r}")


def clean_dataset(
    text: str,
    config: CleanConfig | None = None,
    *,
    input_path: str | Path | None = None,
    output_path: str | Path | None = None,
) -> tuple[str, CleanSummary]:
    """Clean, normalize, and convert a dataset, returning (output_text, summary)."""
    cfg = config or CleanConfig()
    in_fmt = resolve_input_format(cfg.input_format, input_path, text)
    out_fmt = resolve_output_format(cfg.output_format, output_path, in_fmt)

    columns_in, raw_records = parse_dataset(text, in_fmt)
    rows_in = len(raw_records)

    records = [dict(rec) for rec in raw_records]
    if cfg.flatten:
        records = [flatten_dict(rec, sep=cfg.flatten_sep) for rec in records]
        columns = _collect_columns(records)
    else:
        columns = list(columns_in)

    # Trim whitespace on headers and string cells
    cells_trimmed = 0
    if cfg.trim:
        trimmed_columns: list[str] = []
        seen_cols: set[str] = set()
        for col in columns:
            t_col = col.strip()
            if t_col in seen_cols:
                raise ValueError(f"Duplicate column name after trimming: {t_col!r}")
            seen_cols.add(t_col)
            trimmed_columns.append(t_col)
        columns = trimmed_columns

        new_records: list[dict[str, Any]] = []
        for rec in records:
            new_rec: dict[str, Any] = {}
            for k, v in rec.items():
                tk = str(k).strip()
                if isinstance(v, str):
                    tv = v.strip()
                    if tv != v:
                        cells_trimmed += 1
                    new_rec[tk] = tv
                else:
                    new_rec[tk] = v
            new_records.append(new_rec)
        records = new_records

    # Standardize null tokens
    nulls_standardized = 0
    if cfg.normalize_nulls:
        if cfg.null_case_insensitive:
            null_set = {tok.lower() for tok in cfg.null_tokens}
        else:
            null_set = set(cfg.null_tokens)

        for rec in records:
            for col in list(rec.keys()):
                val = rec[col]
                if isinstance(val, str):
                    key = val.lower() if cfg.null_case_insensitive else val
                    if key in null_set:
                        rec[col] = None
                        nulls_standardized += 1

    # Rename columns
    if cfg.rename:
        renamed_cols: list[str] = []
        seen_renamed: set[str] = set()
        for col in columns:
            target = cfg.rename.get(col, col)
            if target in seen_renamed:
                raise ValueError(f"Column rename collision on target name: {target!r}")
            seen_renamed.add(target)
            renamed_cols.append(target)
        columns = renamed_cols

        renamed_records: list[dict[str, Any]] = []
        for rec in records:
            new_rec = {}
            for k, v in rec.items():
                new_rec[cfg.rename.get(k, k)] = v
            renamed_records.append(new_rec)
        records = renamed_records

    # Select columns
    if cfg.select is not None:
        columns = list(cfg.select)
        records = [{col: rec.get(col) for col in columns} for rec in records]
    else:
        records = [{col: rec.get(col) for col in columns} for rec in records]

    # Drop empty rows
    empty_rows_dropped = 0
    if cfg.drop_empty_rows:
        non_empty: list[dict[str, Any]] = []
        for rec in records:
            if all(rec.get(col) is None or rec.get(col) == "" for col in columns):
                empty_rows_dropped += 1
            else:
                non_empty.append(rec)
        records = non_empty

    # Deduplicate rows deterministically (preserving first occurrence)
    rows_deduped = 0
    if cfg.dedupe:
        dedupe_cols = cfg.dedupe_by if cfg.dedupe_by is not None else columns
        for col in dedupe_cols:
            if col not in columns:
                raise ValueError(f"Dedupe column {col!r} not found in output columns {columns}")
        seen_keys: set[tuple[Any, ...]] = set()
        deduped: list[dict[str, Any]] = []
        for rec in records:
            key = tuple(_canonical_value(rec.get(col)) for col in dedupe_cols)
            if key in seen_keys:
                rows_deduped += 1
            else:
                seen_keys.add(key)
                deduped.append(rec)
        records = deduped

    output_text = serialize_dataset(
        columns,
        records,
        out_fmt,
        null_output=cfg.null_output,
        compact=cfg.compact,
    )

    summary = CleanSummary(
        input_format=in_fmt,
        output_format=out_fmt,
        rows_in=rows_in,
        rows_out=len(records),
        rows_deduped=rows_deduped,
        empty_rows_dropped=empty_rows_dropped,
        columns_in=columns_in,
        columns_out=columns,
        cells_trimmed=cells_trimmed,
        nulls_standardized=nulls_standardized,
        flattened=cfg.flatten,
        renamed_columns=dict(cfg.rename),
        selected_columns=list(cfg.select) if cfg.select is not None else None,
    )
    return output_text, summary


def format_summary(summary: CleanSummary, fmt: str = "text") -> str:
    """Format a CleanSummary as 'text' or 'json'."""
    if fmt == "json":
        return json.dumps(summary.to_dict(), indent=2, ensure_ascii=False) + "\n"
    if fmt == "text":
        lines = [
            "DataNorm Cleaning Summary",
            f"  Format:            {summary.input_format} -> {summary.output_format}",
            f"  Rows:              {summary.rows_in} in -> {summary.rows_out} out",
            f"  Rows deduplicated: {summary.rows_deduped}",
            f"  Empty rows dropped:{' '}{summary.empty_rows_dropped}",
            f"  Columns ({len(summary.columns_in)} -> {len(summary.columns_out)}): {', '.join(summary.columns_out) if summary.columns_out else '(none)'}",
            f"  Cells trimmed:     {summary.cells_trimmed}",
            f"  Nulls normalized:  {summary.nulls_standardized}",
            f"  Flattened JSON:    {'yes' if summary.flattened else 'no'}",
        ]
        if summary.renamed_columns:
            renames = ", ".join(f"{k}->{v}" for k, v in summary.renamed_columns.items())
            lines.append(f"  Renamed columns:   {renames}")
        if summary.selected_columns is not None:
            lines.append(f"  Selected columns:  {', '.join(summary.selected_columns)}")
        return "\n".join(lines) + "\n"
    raise ValueError(f"Unsupported summary format: {fmt!r}")
