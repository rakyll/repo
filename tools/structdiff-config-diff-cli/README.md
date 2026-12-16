# structdiff

A zero-dependency, Python 3.11+ standard-library CLI (`structdiff`) for semantic diffs of **JSON**, **TOML**, **INI**, and **CSV** files by key/row path rather than raw text lines. Designed to complement `tools/patchsplit-diff-chunker-cli`.

## Features

- **Semantic path-based diffing**: Reports `added`, `removed`, and `changed` paths instead of line-level hunks.
- **Supported formats**: JSON (`.json`), TOML (`.toml`), INI (`.ini`, `.cfg`, `.conf`), and CSV (`.csv`) with automatic extension detection or `--input-format` override.
- **Path filtering**: Repeatable `--ignore-path` supporting exact paths, subtree prefixes, and `fnmatch` glob patterns (e.g. `metadata.timestamp`, `*.updated_at`, `items[*].id`).
- **Order-insensitive comparison**: `--ignore-order` compares JSON/TOML lists and CSV rows regardless of element/row ordering.
- **Output formats**: Human-readable `--format text` (default) or machine-readable `--format json`.
- **CI-friendly exit codes**: `--strict` exits with `1` when semantic differences are detected.

## Requirements

- Python 3.11 or newer (uses standard-library `tomllib`, `json`, `configparser`, `csv`).

## Installation

Run directly from source without installing:

```bash
python3 -m structdiff left.json right.json
```

Or install in editable mode (offline, no third-party dependencies):

```bash
pip install --no-build-isolation --no-deps -e .
structdiff left.json right.json
```

## CLI Usage

```text
structdiff [-h] [--ignore-path PATTERN] [--ignore-order]
           [--format {text,json}]
           [--input-format {auto,json,toml,ini,csv}]
           [--strict] [--version]
           left right
```

### Flags

| Flag | Description |
| --- | --- |
| `left`, `right` | Paths to the original and modified files to compare. |
| `--ignore-path PATTERN` | Key/row path or glob pattern to ignore. Can be passed multiple times. |
| `--ignore-order` | Compare lists and CSV rows without regard to order. |
| `--format {text,json}` | Output format (`text` by default). |
| `--input-format {auto,json,toml,ini,csv}` | Override input format instead of auto-detecting from file extension. |
| `--strict` | Exit with status `1` if differences are found. |
| `--version` | Show the `structdiff` version and exit. |

### Exit Codes

| Code | Meaning |
| --- | --- |
| `0` | No differences found (or differences found without `--strict`). |
| `1` | Differences found when `--strict` is enabled. |
| `2` | CLI usage error, file I/O error, or parse/format detection error. |

## Examples

Compare two JSON configs while ignoring timestamps and list order:

```bash
python3 -m structdiff old.json new.json --ignore-path metadata.updated_at --ignore-order --strict
```

Compare two CSV exports as JSON output:

```bash
python3 -m structdiff users_v1.csv users_v2.csv --ignore-order --format json
```

Compare two `.conf` files explicitly as INI:

```bash
python3 -m structdiff app_a.conf app_b.conf --input-format ini --strict
```

## Running Tests

Run the offline `unittest` suite with bytecode generation disabled:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```
