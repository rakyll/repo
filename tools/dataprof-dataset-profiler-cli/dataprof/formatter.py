"""Output formatters for DataProf reports (terminal table, Markdown, JSON)."""

from __future__ import annotations

import json
from typing import Any


def _fmt_num(value: float | None, precision: int = 4) -> str:
    if value is None:
        return "-"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return f"{value:.{precision}g}"


def _fmt_pct(rate: float) -> str:
    return f"{rate * 100:.1f}%"


def _fmt_top_values(top_values: list[dict[str, Any]], max_len: int = 32) -> str:
    if not top_values:
        return "-"
    parts = [f"{item['value']} ({item['count']})" for item in top_values]
    joined = ", ".join(parts)
    if len(joined) > max_len and max_len > 3:
        return joined[: max_len - 3] + "..."
    return joined


def format_json(report: dict[str, Any]) -> str:
    """Format report as pretty-printed JSON."""
    return json.dumps(report, indent=2)


def format_markdown(report: dict[str, Any]) -> str:
    """Format report as a Markdown document."""
    lines: list[str] = [
        f"# DataProf Report: `{report['source']}`",
        "",
        f"- **Format:** `{report['format']}`",
        f"- **Rows:** {report['row_count']}",
        f"- **Columns:** {report['column_count']}",
        f"- **Flagged Columns:** {report['flagged_column_count']}",
        "",
    ]

    columns = report.get("columns", [])
    if not columns:
        lines.append("_No columns found in dataset._")
        return "\n".join(lines)

    headers = [
        "Column",
        "Type",
        "Null Rate",
        "Cardinality",
        "Min",
        "Max",
        "Mean",
        "Median",
        "Stddev",
        f"Top-{report.get('top_k', 5)}",
        "Flags",
    ]
    lines.append("| " + " | ".join(headers) + " |")
    lines.append("| " + " | ".join(["---"] * len(headers)) + " |")

    for col in columns:
        stats = col.get("numeric_stats") or {}
        null_str = f"{col['null_count']} ({_fmt_pct(col['null_rate'])})"
        top_str = _fmt_top_values(col.get("top_values", []), max_len=60).replace("|", "\\|")
        flags_str = ", ".join(col.get("quality_flags", [])) or "-"
        name_str = str(col["name"]).replace("|", "\\|")

        row_cells = [
            name_str,
            col["inferred_type"],
            null_str,
            str(col["cardinality"]),
            _fmt_num(stats.get("min")),
            _fmt_num(stats.get("max")),
            _fmt_num(stats.get("mean")),
            _fmt_num(stats.get("median")),
            _fmt_num(stats.get("stddev")),
            top_str,
            flags_str,
        ]
        lines.append("| " + " | ".join(row_cells) + " |")

    return "\n".join(lines)


def format_table(report: dict[str, Any]) -> str:
    """Format report as an aligned terminal table."""
    lines: list[str] = [
        f"Dataset: {report['source']} (format={report['format']}, "
        f"rows={report['row_count']}, columns={report['column_count']}, "
        f"flagged={report['flagged_column_count']})",
        "",
    ]

    columns = report.get("columns", [])
    if not columns:
        lines.append("(no columns)")
        return "\n".join(lines)

    headers = [
        "Column",
        "Type",
        "Nulls",
        "Card",
        "Min",
        "Max",
        "Mean",
        "Median",
        "Stddev",
        f"Top-{report.get('top_k', 5)}",
        "Flags",
    ]

    table_rows: list[list[str]] = []
    for col in columns:
        stats = col.get("numeric_stats") or {}
        table_rows.append(
            [
                str(col["name"]),
                str(col["inferred_type"]),
                f"{col['null_count']} ({_fmt_pct(col['null_rate'])})",
                str(col["cardinality"]),
                _fmt_num(stats.get("min")),
                _fmt_num(stats.get("max")),
                _fmt_num(stats.get("mean")),
                _fmt_num(stats.get("median")),
                _fmt_num(stats.get("stddev")),
                _fmt_top_values(col.get("top_values", []), max_len=36),
                ", ".join(col.get("quality_flags", [])) or "-",
            ]
        )

    widths = [len(h) for h in headers]
    for row in table_rows:
        for i, cell in enumerate(row):
            if len(cell) > widths[i]:
                widths[i] = len(cell)

    def _render_row(cells: list[str]) -> str:
        return " | ".join(cell.ljust(widths[i]) for i, cell in enumerate(cells))

    separator = "-+-".join("-" * w for w in widths)
    lines.append(_render_row(headers))
    lines.append(separator)
    for row in table_rows:
        lines.append(_render_row(row))

    return "\n".join(lines)


def format_report(report: dict[str, Any], output_format: str = "table") -> str:
    """Dispatch report formatting by output format ('table', 'markdown', 'md', 'json')."""
    fmt = output_format.lower()
    if fmt == "table":
        return format_table(report)
    if fmt in {"markdown", "md"}:
        return format_markdown(report)
    if fmt == "json":
        return format_json(report)
    raise ValueError(f"Unsupported output format '{output_format}'. Choose from: table, markdown, json.")
