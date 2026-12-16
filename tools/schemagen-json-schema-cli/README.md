# schemagen

A zero-dependency, stdlib-only Python 3 CLI that infers **JSON Schema (Draft 2020-12)** from sample JSON, JSONL, or CSV files. Designed to complement `tools/structdiff-config-diff-cli`.

## Requirements

- Python 3.10+ (stdlib only, no external dependencies)

## Usage

Run directly as a module:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m schemagen <input> [options]
```

Use `-` as `<input>` to read from `stdin`.

### CLI Flags

| Flag | Default | Description |
| --- | --- | --- |
| `input` | *(required)* | Path to input file (`.json`, `.jsonl`, `.ndjson`, `.csv`), or `-` for `stdin`. |
| `--input-format` | `auto` | Input format: `auto`, `json`, `jsonl`, or `csv`. |
| `--title` | `None` | Optional `title` metadata added to the root JSON Schema. |
| `--infer-bounds` | `false` | Infer numeric `minimum`/`maximum`, string `minLength`/`maxLength`, and array `minItems`/`maxItems`. |
| `--infer-enums` | `false` | Infer bounded discrete `enum` value sets for scalar fields. |
| `--max-enum-values` | `10` | Maximum distinct values before skipping `enum` inference. |
| `--strict` | `false` | Exit with code `1` on inference warnings (empty input, empty arrays, or heterogeneous types). |
| `--out` | `-` | Output file path, or `-` to write to `stdout`. |

## Examples

### 1. Infer schema from JSONL with bounds, enums, and title

```bash
python3 -m schemagen events.jsonl \
  --title "Event" \
  --infer-bounds \
  --infer-enums \
  --out event.schema.json
```

Sample `events.jsonl`:

```json
{"id": 1, "status": "open", "tags": ["a"]}
{"id": 2, "status": "closed", "tags": ["a", "b"], "note": "done"}
```

Generated Draft 2020-12 output:

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "Event",
  "type": "object",
  "properties": {
    "id": {
      "type": "integer",
      "minimum": 1,
      "maximum": 2,
      "enum": [1, 2]
    },
    "note": {
      "type": "string",
      "minLength": 4,
      "maxLength": 4,
      "enum": ["done"]
    },
    "status": {
      "type": "string",
      "minLength": 4,
      "maxLength": 6,
      "enum": ["closed", "open"]
    },
    "tags": {
      "type": "array",
      "minItems": 1,
      "maxItems": 2,
      "items": {
        "type": "string",
        "minLength": 1,
        "maxLength": 1,
        "enum": ["a", "b"]
      }
    }
  },
  "required": [
    "id",
    "status",
    "tags"
  ]
}
```

### 2. Infer schema from CSV

```bash
python3 -m schemagen users.csv --input-format csv --infer-bounds
```

CSV cell values are automatically coerced to `null` (empty), `boolean`, `integer`, `number`, or `string` when inferring types.

### 3. Strict mode validation

```bash
python3 -m schemagen mixed.jsonl --strict
```

## Exit Codes

| Code | Meaning |
| --- | --- |
| `0` | Success. |
| `1` | Strict mode warning (`--strict` enabled and input is empty, has empty arrays with unknown item types, or contains heterogeneous non-null type unions). |
| `2` | CLI usage error, file I/O error, or input parse error. |

## Running Tests

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```
