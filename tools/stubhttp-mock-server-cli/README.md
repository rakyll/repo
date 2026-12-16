# stubhttp

A zero-dependency Python 3 standard-library CLI that serves declarative JSON route specifications over `127.0.0.1` for offline HTTP testing. Designed to complement `clispec-contract-test-cli`.

## Features

- **Stdlib-only**: Uses only Python 3.11+ standard library modules (`http.server`, `json`, `argparse`, `dataclasses`).
- **Declarative JSON route specs**: Define `method`, `path`, `status`, `headers`, `body`, and `delay`.
- **Localhost & ephemeral ports**: Binds to `127.0.0.1` and supports `--port 0` for OS-assigned ephemeral ports.
- **Validation mode (`--check`)**: Validate route specs without starting a server.
- **Structured output (`--format text|json`)**: Human-readable text or newline-delimited JSON for check results, listening events, and request logs.
- **Deterministic exit codes**: `0` on success / clean shutdown, `1` on validation, argument, or runtime errors.

## Usage

```bash
# Validate a route spec
python3 -m stubhttp routes.json --check

# Validate with JSON output
python3 -m stubhttp routes.json --check --format json

# Serve on default port 8080 (127.0.0.1:8080)
python3 -m stubhttp routes.json

# Serve on an ephemeral port with JSON request logs
python3 -m stubhttp routes.json --port 0 --format json
```

## CLI Flags

| Flag | Description | Default |
| --- | --- | --- |
| `spec` | Path to the declarative JSON route specification file (required) | — |
| `--check` | Validate the route spec and exit without serving | `false` |
| `--port PORT` | TCP port on `127.0.0.1` (`0` allocates an ephemeral port) | `8080` |
| `--format {text,json}` | Output format for `--check`, startup info, and request logs | `text` |

## Exit Codes

- `0`: Spec is valid (`--check`), or server shut down cleanly (`SIGINT` / `SIGTERM`).
- `1`: Invalid CLI arguments or port, unreadable/invalid JSON, route spec validation error, or bind failure.

## Route Spec Format

A route spec file is a JSON object with a `"routes"` array (or a top-level JSON array of route objects):

```json
{
  "routes": [
    {
      "method": "GET",
      "path": "/health",
      "status": 200,
      "headers": {
        "X-Service": "stubhttp"
      },
      "body": {
        "ok": true
      },
      "delay": 0.0
    },
    {
      "method": "POST",
      "path": "/items",
      "status": 201,
      "body": "created",
      "delay": 0.05
    }
  ]
}
```

### Route Fields

- `method` (required, string): HTTP method (`GET`, `POST`, `PUT`, `PATCH`, `DELETE`, `HEAD`, `OPTIONS`).
- `path` (required, string): Request path starting with `/` (no whitespace). Routes without `?` match any query string on that path; routes containing `?` match the exact path and query string.
- `status` (optional, integer): HTTP status code in `100..599`. Defaults to `200`.
- `headers` (optional, object): Map of string header names to string values.
- `body` (optional, string | object | array | number | boolean | null): Response body. Non-string JSON values are serialized with `json.dumps` and default `Content-Type: application/json; charset=utf-8` unless overridden in `headers`.
- `delay` (optional, number): Artificial response delay in seconds (`>= 0`). Defaults to `0.0`.

Unmatched paths return `404 Not Found`. Matched paths with a different HTTP method return `405 Method Not Allowed` with an `Allow` header.

## Request Log Output

- `--format text`:
  ```text
  Listening on http://127.0.0.1:54321 (2 route(s))
  [2026-12-16T07:00:00+00:00] GET /health -> 200 (0.412ms)
  ```
- `--format json`:
  ```json
  {"event": "listening", "host": "127.0.0.1", "port": 54321, "url": "http://127.0.0.1:54321", "routes": 2}
  {"event": "request", "timestamp": "2026-12-16T07:00:00+00:00", "method": "GET", "path": "/health", "status": 200, "latency_ms": 0.412}
  ```

## Running Tests

Run the offline unit test suite without writing bytecode caches:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```
