"""Read-only SQLite query execution for DataSQL."""

from __future__ import annotations

from dataclasses import dataclass
import sqlite3
from typing import Any


class QueryError(Exception):
    """Raised when a SQL query is invalid or violates read-only constraints."""


@dataclass(frozen=True)
class QueryResult:
    """Result set returned by a read-only SQL query."""

    columns: list[str]
    rows: list[tuple[Any, ...]]


_ALLOWED_ACTIONS = {
    sqlite3.SQLITE_SELECT,
    sqlite3.SQLITE_READ,
    sqlite3.SQLITE_FUNCTION,
}

# SQLITE_RECURSIVE may not exist on older Python/SQLite builds; add defensively.
if hasattr(sqlite3, "SQLITE_RECURSIVE"):
    _ALLOWED_ACTIONS.add(sqlite3.SQLITE_RECURSIVE)

_ALLOWED_READONLY_PRAGMAS = {"table_info", "table_xinfo", "table_list", "database_list"}


def _readonly_authorizer(
    action: int,
    arg1: str | None,
    arg2: str | None,
    db_name: str | None,
    trigger_name: str | None,
) -> int:
    """SQLite authorizer that permits only read-only query operations."""
    if action in _ALLOWED_ACTIONS:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_PRAGMA and arg1 and arg1.lower() in _ALLOWED_READONLY_PRAGMAS:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def enforce_readonly(conn: sqlite3.Connection) -> None:
    """Enable SQLite read-only protections on an existing connection."""
    conn.set_authorizer(None)
    conn.execute("PRAGMA query_only = ON;")
    conn.set_authorizer(_readonly_authorizer)


def execute_readonly_query(conn: sqlite3.Connection, sql: str) -> QueryResult:
    """Execute a read-only SQL query and return columns and rows."""
    stripped = sql.strip()
    if not stripped:
        raise QueryError("SQL query must not be empty.")

    enforce_readonly(conn)

    try:
        cursor = conn.execute(stripped)
        if cursor.description is None:
            raise QueryError("Query did not return a result set.")
        columns = [desc[0] for desc in cursor.description]
        rows = cursor.fetchall()
        return QueryResult(columns=columns, rows=rows)
    except sqlite3.Error as exc:
        raise QueryError(f"SQL execution failed: {exc}") from exc
