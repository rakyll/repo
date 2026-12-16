# DataProf (`dataprof`)

A zero-dependency, Python 3 standard-library CLI for profiling **CSV**, **TSV**, **JSON**, and **JSONL** datasets, complementing `tools/datasql-csv-json-query-cli`.

## Features

- **Input formats:** CSV, TSV, JSON (array of objects), and JSONL/NDJSON (auto-detected by extension or content, or overridden via `--format`), plus stdin (`-`).
- **Per-column profiling:**
  - Inferred type (`int`, `float`, `bool`, `string`, `json`, `null`, or `mixed`) and observed types
  - Null count and null rate (`None`, empty/whitespace strings, `NaN`)
  - Cardinality (distinct non-null values)
  - Numeric statistics (`min`, `max`, `mean`, `median`, sample `stddev`) for numeric columns
  - Top-K most frequent non-null values (configurable via `--top-k`)
- **Data-quality flags:**
  - `mixed_types`: column contains incompatible non-null types (e.g. `int` and `string`, or `bool` and `int`)
  - `constant_column`: column has at least one non-null value and cardinality `1`
  - `all_null`: column has rows but zero non-null values
- **Report formats:**
  - `table` (aligned terminal table, default)
  - `markdown` / `md` (Markdown summary and table)
  - `json` (machine-readable structured JSON)

## Usage

Run directly from the repository without installation:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m dataprof data.csv
PYTHONDONTWRITEBYTECODE=1 ./bin/dataprof data.jsonl -o markdown -k 3
PYTHONDONTWRITEBYTECODE=1 python3 -m dataprof data.json -o json
cat data.csv | PYTHONDONTWRITEBYTECODE=1 python3 -m dataprof - -f csv -o table
```

### CLI Options

- `input`: Path to `.csv`, `.tsv`, `.json`, `.jsonl`/`.ndjson` file, or `-` for stdin.
- `-f, --format {auto,csv,json,jsonl}`: Input format (default: `auto`).
- `-o, --output {table,json,markdown,md}`: Output format (default: `table`).
- `-k, --top-k N`: Number of top values to display per column (default: `5`).
- `-d, --delimiter CHAR`: Custom CSV delimiter (default: `,` for `.csv`, `\t` for `.tsv`).
- `--version`: Show version and exit.

## Running Tests

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```
