# WasmBox Container CLI (`wasmbox`)

A stdlib-only Python 3 CLI for packaging, inspecting, and running WASI `.wasm` modules via JSON manifests.

## Features

- **Zero external dependencies**: Built strictly with the Python 3.11+ standard library.
- **Bundle lifecycle**: `build`, `inspect`, `ps`, `rm`, and `run`.
- **Strict JSON manifest validation**: Validates `name`, `version`, `module`, `args`, `env`, `mounts`, `limits`, and `runtime`, plus `.wasm` `\x00asm` magic-header verification.
- **WASI runtime probing & adapters**: Probes `wasmtime` and `wasmer` on `PATH` (reusing the stdlib probing pattern from `tools/envprobe-runtime-doctor-cli`), supports `--dry-run` inspection, and returns clear errors and deterministic `0`/`1` exit codes.

## Usage

Run directly via `python3 -m wasmbox` or install in editable mode (`pip install --no-build-isolation -e .`).

### State Directory

Bundles are stored under `~/.wasmbox` by default, or `$WASMBOX_HOME`, or `--state-dir <path>`.

### Commands

```bash
# Package a .wasm module and manifest
python3 -m wasmbox build --manifest manifest.json [--wasm app.wasm] [--force] [--json]

# Inspect a stored bundle
python3 -m wasmbox inspect my-app [--json]

# List stored bundles
python3 -m wasmbox ps [--json]

# Remove stored bundle(s)
python3 -m wasmbox rm my-app

# Preview execution command (--dry-run) or run with wasmtime/wasmer
python3 -m wasmbox run my-app --dry-run [--runtime wasmtime|wasmer] [--json]
python3 -m wasmbox run my-app -- --extra-arg
```

## Manifest JSON Schema

```json
{
  "name": "hello-wasi",
  "version": "1.0.0",
  "module": "hello.wasm",
  "args": ["--greet", "world"],
  "env": {
    "LOG_LEVEL": "info"
  },
  "mounts": [
    {
      "source": "./data",
      "target": "/data",
      "readonly": true
    }
  ],
  "limits": {
    "memory_mb": 64,
    "timeout_sec": 10,
    "fuel": 1000000
  },
  "runtime": "auto"
}
```

### Field Reference

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `name` | `string` | Yes | Bundle identifier (`[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}`). |
| `version` | `string` | No | Semantic or arbitrary version string (default `"0.1.0"`). |
| `module` | `string` | No | Path to `.wasm` file (relative to manifest or absolute; can be overridden by `--wasm`). |
| `args` | `string[]` | No | Default arguments passed to the WASI module. |
| `env` | `object` | No | Map of valid env var names (`[A-Za-z_][A-Za-z0-9_]*`) to string values. |
| `mounts` | `object[]` | No | List of `{ "source": string, "target": "/abs/path", "readonly": bool }`. |
| `limits` | `object` | No | Optional `memory_mb` (int > 0), `timeout_sec` (number > 0), `fuel` (int > 0). |
| `runtime` | `string` | No | `"auto"` (default), `"wasmtime"`, or `"wasmer"`. |

## Exit Codes

- `0`: Command succeeded (including `--dry-run` and underlying WASI module exit `0`).
- `1`: Validation error, missing bundle, missing WASI runtime, or non-zero module exit.

## Testing

Run the offline unit test suite without writing `.pyc` bytecode:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```
