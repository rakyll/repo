# DataSQL (`datasql`)

A zero-dependency, stdlib-only Python 3 CLI that loads CSV, JSON, and JSONL/NDJSON files into in-memory `sqlite3` tables for read-only SQL queries. Complements `tools/datamask-pii-redactor-cli`.

## Features

- **Multi-format ingestion**: Load `.csv`, `.json` (object or array of objects), and `.jsonl` / `.ndjson` files.
- **Multi-file table aliases**: Pass positional files (alias derived from filename) or explicit `--table ALIAS=PATH` mappings.
- **Automatic type inference**: Infers `INTEGER`, `REAL`, `TEXT`, and `NULL` per column with safe type widening across rows.
- **Read-only SQL execution**: Enforces read-only queries via `PRAGMA query_only = ON` and a SQLite authorizer (`SELECT` / `WITH` / read-only `PRAGMA`s only; mutations and DDL are denied).
- **Joins & aggregations**: Full in-memory SQLite support for `JOIN`, `GROUP BY`, `HAVING`, CTEs, window functions, and aggregate functions.
- **Multiple output formats**: `table` (default), `csv`, `json`, and `jsonl`.

## Requirements

- Python 3.9+ (stdlib only, no third-party dependencies)

## Installation

From the project directory:

```bash
python3 -m pip install --no-deps .
```

Or run directly without installing:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m datasql --help
```

## Usage

```text
datasql [FILES...] [-t ALIAS=PATH ...] [-q SQL] [-f {csv,json,jsonl,table}] [-o OUTPUT] [--schema]
```

### Examples

Query a single CSV file with derived table alias (`users`):

```bash
datasql users.csv -q "SELECT id, name FROM users WHERE age >= 30 ORDER BY id"
```

Join multiple files with explicit aliases and aggregate results:

```bash
datasql \
  --table u=users.csv \
  --table o=orders.jsonl \
  -q "SELECT u.name, COUNT(o.id) AS order_count, SUM(o.total) AS total_spent FROM u JOIN o ON u.id = o.user_id GROUP BY u.id, u.name ORDER BY total_spent DESC" \
  -f json
```

Inspect inferred schemas without running a query:

```bash
datasql users.csv orders.jsonl --schema
```

Export query results to CSV:

```bash
datasql events.json -q "SELECT event_type, COUNT(*) AS cnt FROM events GROUP BY event_type" -f csv -o summary.csv
```

## Running Tests

Run the offline unit test suite without generating bytecode caches:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```
