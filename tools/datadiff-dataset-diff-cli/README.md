# DataDiff Dataset Diff CLI (`datadiff`)

A zero-dependency, Python 3 standard-library CLI tool complementing `tools/datasql-csv-json-query-cli` for diffing two CSV or JSONL datasets by key column(s).

## Features

- **CSV & JSONL support**: Auto-detects `.csv`, `.jsonl`, and `.ndjson` files (with `--left-format` / `--right-format` overrides), including cross-format CSV vs JSONL comparisons.
- **Schema drift detection**: Reports added and removed columns between the left (baseline) and right (target) datasets.
- **Keyed row-level diffing**: Matches rows by single or composite keys (`--key id` or `--key org,id`) and reports added rows, removed rows, and per-field changes.
- **Numeric tolerance**: Optional `--tolerance` for floating-point/numeric comparisons.
- **Column filtering**: Exclude volatile or irrelevant columns from both schema drift and row comparisons with `--ignore-cols`.
- **Output formats & CI exit codes**: Human-readable `--format text` (default) or machine-readable `--format json`, with exit codes `0` (no diff), `1` (diff found), and `2` (error).

## Usage

```bash
python3 -m datadiff left.csv right.csv --key id
```

### Options

| Flag | Description |
| --- | --- |
| `--key COL[,COL...]` | Required key column(s) to match rows (comma-separated or repeatable). |
| `--ignore-cols COL[,COL...]` | Column(s) to ignore in schema drift and row comparison. |
| `--tolerance FLOAT` | Non-negative numeric tolerance for field comparisons. |
| `--format {text,json}` | Output format (`text` by default). |
| `--left-format {csv,jsonl}` | Override format detection for the left dataset. |
| `--right-format {csv,jsonl}` | Override format detection for the right dataset. |
| `--version` | Show CLI version and exit. |

### Examples

Diff two CSV files by composite key, ignoring `updated_at`, with numeric tolerance:

```bash
python3 -m datadiff baseline.csv candidate.csv \
  --key tenant_id,user_id \
  --ignore-cols updated_at \
  --tolerance 0.001 \
  --format json
```

### Exit Codes

- `0`: No differences found.
- `1`: Differences found (schema drift and/or row additions, removals, or field changes).
- `2`: Error (missing file, malformed input, missing/duplicate key, invalid arguments).

## Running Tests

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```
