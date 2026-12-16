# httpspec — HTTP API Contract CLI

`httpspec` is a zero-dependency, Python 3 standard-library CLI for executing declarative JSON HTTP contract suites via `urllib.request`. It complements `tools/stubhttp-mock-server-cli` and `tools/clispec-contract-test-cli` by validating HTTP endpoints for status codes, headers, JSON response payloads, and latency budgets, with sequential variable capture and interpolation.

## Requirements

- Python 3.11+ (uses only the Python standard library; no external packages required)

## CLI Usage

```bash
# Run a contract suite (text report, exit code 0 on pass, 1 on fail/error)
./httpspec run suite.json

# Override base URL and pass variables
./httpspec run suite.json --base-url http://127.0.0.1:8080 --var token=secret

# Emit machine-readable JSON report
./httpspec run suite.json --format json

# Stop after first failed contract
./httpspec run suite.json --bail

# Validate suite JSON syntax and structure without sending requests
./httpspec validate suite.json --format json
```

You can also invoke it as a Python module:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m httpspec_cli run suite.json
```

### Flags

#### `httpspec run <suite>`

| Flag | Description |
| --- | --- |
| `--base-url URL` | Override `base_url` defined in the suite file |
| `--format text\|json` | Output report format (`text` by default) |
| `--var KEY=VALUE` | Set or override a suite variable (repeatable) |
| `--timeout SECONDS` | Override default request timeout in seconds (default `10.0`) |
| `--bail` | Stop executing remaining contracts after the first failure |

#### `httpspec validate <suite>`

| Flag | Description |
| --- | --- |
| `--format text\|json` | Output format (`text` by default) |

### Exit Codes

- `0`: All contracts in the suite passed (or `validate` succeeded).
- `1`: One or more contracts failed, a network/timeout/variable error occurred, or the suite file is invalid.

## JSON Suite Schema

```json
{
  "name": "Users API Contract Suite",
  "base_url": "http://127.0.0.1:8080",
  "timeout_s": 10.0,
  "headers": {
    "Accept": "application/json"
  },
  "variables": {
    "role": "admin"
  },
  "contracts": [
    {
      "name": "Create user",
      "request": {
        "method": "POST",
        "path": "/users",
        "query": { "invite": "true" },
        "headers": { "Content-Type": "application/json" },
        "body": { "name": "Ada Lovelace", "role": "{{role}}" }
      },
      "expect": {
        "status": 201,
        "max_latency_ms": 500,
        "headers": {
          "Content-Type": { "contains": "application/json" }
        },
        "json": [
          { "path": "id", "exists": true, "type": "string" },
          { "path": "name", "eq": "Ada Lovelace" },
          { "path": "role", "eq": "{{role}}" }
        ]
      },
      "capture": {
        "user_id": { "from": "json", "path": "id" },
        "request_id": { "from": "header", "name": "X-Request-Id" }
      }
    },
    {
      "name": "Get created user",
      "request": {
        "method": "GET",
        "path": "/users/{{user_id}}"
      },
      "expect": {
        "status": [200],
        "json": {
          "id": "{{user_id}}",
          "name": "Ada Lovelace"
        }
      }
    }
  ]
}
```

### Request Fields

- `method`: HTTP method (e.g. `GET`, `POST`, `PUT`, `PATCH`, `DELETE`, `HEAD`). Defaults to `GET`.
- `path` or `url`: Relative path (joined with `base_url`) or full `http(s)://` URL.
- `headers`: Object of request headers (merged with suite-level `headers`).
- `query`: Object of query parameters appended to the URL.
- `body` or `json`: Request payload. Dicts/lists are JSON-serialized as UTF-8 and automatically set `Content-Type: application/json` if not already specified.
- `timeout_s`: Optional per-contract timeout in seconds.

### Assertions (`expect`)

- `status`: Expected HTTP status code (`200`) or list of allowed codes (`[200, 204]`).
- `max_latency_ms`: Maximum allowed request/response duration in milliseconds.
- `headers`: Object mapping case-insensitive header names to a literal value (exact match) or an operator object.
- `json`: Either a list of `{ "path": "...", ...operators }` objects or an object mapping JSON paths to literal values or operator objects.

Supported JSON/header operators:

- `eq`: Exact equality
- `ne`: Not equal
- `exists`: Boolean (`true` or `false`)
- `type`: `"string"`, `"number"`, `"integer"`, `"boolean"`, `"array"`, `"object"`, or `"null"`
- `contains`: Substring (for strings) or element/key membership (for arrays/objects)
- `regex`: Regular expression match (`re.search`)
- `gt`, `gte`, `lt`, `lte`: Numeric comparisons
- `length`, `min_length`, `max_length`: Length checks for strings, arrays, or objects

JSON paths support dotted keys and array indexing, such as `data.id`, `$.items[0].id`, or `items.0.id`.

### Variable Capture & Interpolation

- Use `{{variable_name}}` in URLs, query parameters, headers, request bodies, and `expect` values.
- If a string value is exactly `"{{var}}"`, its native JSON type (e.g., integer, boolean) is preserved.
- Capture values from responses in `capture`:
  - Object form: `{ "from": "json", "path": "id" }`, `{ "from": "header", "name": "X-Request-Id" }`, or `{ "from": "status" }` (optional `"default"` fallback).
  - Shorthand string: `"json:data.id"`, `"header:X-Request-Id"`, or `"status"`.

## Running Tests

Run the offline `unittest` suite (uses a local `http.server` on `127.0.0.1` with no external network calls):

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```
