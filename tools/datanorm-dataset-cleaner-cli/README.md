# DataNorm Dataset Cleaner CLI (`datanorm`)

A stdlib-only Python 3 CLI and library for cleaning, normalizing, and converting **CSV**, **TSV**, **JSON**, and **JSONL** datasets, complementing `tools/dataprof-dataset-profiler-cli`.

## Features

- **Zero external dependencies**: uses only the Python 3 standard library.
- **Deterministic I/O**: supports CSV, TSV, JSON, JSONL, and `stdin`/`stdout` with automatic format inference.
- **Whitespace trimming**: trims leading/trailing whitespace from headers and string values (enabled by default; disable with `--no-trim`).
- **Null token standardization**: normalizes configurable null tokens (`""`, `null`, `none`, `na`, `n/a`, `nan`, `nil` by default) to `null` in JSON/JSONL or a configurable `--null-output` string in CSV/TSV.
- **Nested JSON flattening**: recursively flattens nested JSON objects with `--flatten` and configurable `--flatten-sep` (default `.`).
- **Column operations**: rename columns (`--rename OLD=NEW`) and select/reorder columns (`--select col1,col2`).
- **Deterministic deduplication**: remove duplicate rows preserving first-seen order (`--dedupe` or `--dedupe-by col1,col2`), and optionally drop empty rows (`--drop-empty-rows`).
- **Cleaning summary**: emit a structured `text` or `json` summary to `stderr`, `stdout`, or a file (`--summary`, `--summary-output`).

## Usage

```bash
# Clean a CSV file and convert to JSONL, writing a text summary to stderr
python3 -m datanorm input.csv -o output.jsonl --dedupe --summary text

# Read nested JSON from stdin, flatten, rename/select columns, and output CSV
cat users.json | python3 -m datanorm -t csv --flatten \
  --rename user.name=name --select id,name,role --summary json

# Normalize custom null tokens and deduplicate by key columns
python3 -m datanorm data.tsv -o clean.tsv --null-tokens "NA,MISSING,-" --dedupe-by id
```

### CLI Options

| Option | Description |
| --- | --- |
| `input` | Input file path, or `-` / omitted for `stdin` |
| `-o`, `--output` | Output file path, or `-` / omitted for `stdout` |
| `-f`, `--input-format` | `auto` (default), `csv`, `tsv`, `json`, `jsonl` |
| `-t`, `--output-format` | `auto` (default), `csv`, `tsv`, `json`, `jsonl` |
| `--no-trim` | Disable whitespace trimming |
| `--no-null-normalize` | Disable null token standardization |
| `--null-tokens` | Comma-separated null tokens (overrides defaults) |
| `--null-case-sensitive` | Match null tokens case-sensitively |
| `--null-output` | Null string for CSV/TSV output (default: `""`) |
| `--flatten` | Flatten nested JSON objects |
| `--flatten-sep` | Separator for flattened keys (default: `.`) |
| `--rename OLD=NEW` | Rename a column (repeatable) |
| `--select COLS` | Comma-separated columns to select and order |
| `--dedupe` | Deduplicate rows preserving first occurrence |
| `--dedupe-by COLS` | Comma-separated key columns for deduplication |
| `--drop-empty-rows` | Drop rows where all output columns are null/empty |
| `--compact` | Emit compact JSON without indentation |
| `--summary` | `none` (default), `text`, or `json` |
| `--summary-output` | `stderr` (default), `stdout`, or file path |

## Running Tests

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```
