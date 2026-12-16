# EnvProbe Runtime Doctor CLI

`envprobe` is a zero-dependency, Python standard-library CLI that probes local dev/CI runtimes (`python3`, `node`, `npm`, `git`, browsers), checks disk free space and cache bloat, verifies writable paths, and outputs compact readiness reports.

## Usage

Run directly as a Python module (no external dependencies required):

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m envprobe --profile default --format text
```

### CLI Options

- `--profile {default,ci,web}`: Built-in probe profile (default: `default`).
- `--spec <path>`: Path to a declarative JSON spec file (overrides `--profile`).
- `--format {text,json}`: Output format (default: `text`).
- `--strict`: Treat warnings (missing optional runtimes or cache bloat) as failures (`exit 1`).
- `--base-dir <path>`: Base directory for relative writable and cache paths (default: `.`).
- `--timeout <seconds>`: Timeout per runtime version check (default: `5.0`).
- `--version`: Print the `envprobe` version and exit.

### Exit Codes

- `0`: All required checks passed (and no warnings when `--strict` is set).
- `1`: One or more checks failed (or warnings occurred under `--strict`), or invalid CLI/spec input.

## Built-in Profiles

- `default`: Requires `python3` (>= 3.9.0) and `git` (>= 2.20.0); optionally probes `node`, `npm`, and browsers (`google-chrome`, `chromium`, `chromium-browser`, `firefox`, `microsoft-edge`); checks writable `.` and `/tmp`, disk free space (>= 256 MiB), and `__pycache__`, `node_modules`, `.pytest_cache` bloat.
- `ci`: Requires `python3` (>= 3.10.0), `git` (>= 2.25.0), `node` (>= 18.0.0), and `npm` (>= 9.0.0); optionally probes browsers; checks disk free space (>= 512 MiB).
- `web`: Requires `node`, `npm`, `git`, and a browser; optionally probes `python3`.

## Declarative JSON Spec

```json
{
  "name": "project-ci",
  "runtimes": [
    {"name": "python3", "commands": ["python3"], "min_version": "3.10.0", "required": true},
    {"name": "browser", "commands": ["google-chrome", "chromium", "firefox"], "required": false}
  ],
  "writable_paths": [".", "/tmp"],
  "cache_targets": [
    {"name": "pycache", "path": "__pycache__", "warn_mb": 32.0},
    {"name": "node_modules", "path": "node_modules", "warn_mb": 512.0}
  ],
  "min_free_disk_mb": 512.0,
  "disk_path": "."
}
```

## Running Tests

Run the offline unit test suite with bytecode generation disabled:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```
