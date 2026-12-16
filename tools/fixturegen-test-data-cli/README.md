# fixturegen

`fixturegen` is a zero-dependency, Python 3 standard-library CLI tool that generates deterministic **JSON**, **JSONL**, and **CSV** test fixtures from a **JSON Schema (Draft 2020-12)**. It complements `tools/schemagen-json-schema-cli`.

## Features

- **Zero external dependencies**: uses only the Python 3 standard library.
- **Deterministic output**: controlled via `--seed`.
- **Output formats**: `json`, `jsonl`, and `csv` via `--format`, written to stdout or `--out`.
- **JSON Schema Draft 2020-12 support**:
  - Types: `object`, `array`, `string`, `integer`, `number`, `boolean`, `null`, and type arrays (e.g. `["string", "null"]`).
  - Object `properties`, `required` keys, and nested objects/arrays.
  - `enum` and `const` constraints.
  - Bounds: `minimum`, `maximum`, `exclusiveMinimum`, `exclusiveMaximum`, `minLength`, `maxLength`, `minItems`, `maxItems`.
  - Local `$ref` pointers (e.g. `#/$defs/...`).

## Usage

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m fixturegen.cli schema.json --count 5 --seed 42 --format jsonl --out fixtures.jsonl
```

Or if installed as a package (`pip install --no-build-isolation -e .`):

```bash
fixturegen schema.json --count 10 --seed 123 --format csv --out fixtures.csv
```

### Options

| Option | Default | Description |
| --- | --- | --- |
| `schema` | *(required)* | Path to a JSON Schema file, or `-` to read from stdin. |
| `--seed` | `0` | Integer random seed for deterministic fixture generation. |
| `--count` | `1` | Number of fixture records to generate (`>= 1`). |
| `--format` | `json` | Output format: `json`, `jsonl`, or `csv`. |
| `--out` | stdout | File path to write generated output. |

## Running Tests

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```
