# patchsplit — PatchSplit Diff Chunker CLI

A zero-dependency, Python 3 standard-library CLI (`patchsplit`) that parses unified `.patch` and `git diff` streams, strips cache and glob-excluded paths, and splits oversized diffs into ordered, apply-safe chunk files under a configurable `--max-kb` limit (default `512` KiB).

Designed to complement `envprobe-runtime-doctor-cli-fdf45935-324` in keeping sandbox patches clean, deterministic, and within patch-size budgets.

## Features

- **Unified & Git Diff Parsing**: Handles `git diff` streams (extended headers, mode changes, renames, binary markers) as well as plain `---` / `+++` unified diffs from a file or `stdin`.
- **Cache & Glob Filtering**: Automatically strips common cache/artifact paths (`__pycache__`, `*.pyc`, `*.pyo`, `*.pyd`, `.pytest_cache`, `.mypy_cache`, `.ruff_cache`, `.coverage`, `.DS_Store`) and supports repeatable `--exclude GLOB` patterns (including `**` recursive globs). Use `--no-default-excludes` to disable built-in cache exclusions.
- **Apply-Safe Chunking**: Preserves unified diff headers and hunk boundaries (`@@ ... @@`). When a single multi-hunk file diff exceeds `--max-kb`, hunks are split across ordered chunks with duplicated file headers and adjusted `old_start` line offsets (plus `new file mode` continuation handling) so chunks apply sequentially.
- **Manifest Output**: Prints a summary manifest in `--format text` (default) or `--format json` to `stdout`.

## Usage

Run via `python3 -m patchsplit` or `./bin/patchsplit`:

```bash
# Read from stdin, write chunks under ./chunks (max 512 KiB each), output JSON manifest
git diff | PYTHONDONTWRITEBYTECODE=1 python3 -m patchsplit --out-dir ./chunks --format json

# Read from a .patch file with custom excludes and 256 KiB limit
./bin/patchsplit changes.patch --out-dir ./out --max-kb 256 --exclude "*.log" --exclude "dist/**"
```

### CLI Options

| Option | Default | Description |
| --- | --- | --- |
| `input` | `-` | Input `.patch` / diff file path, or `-` for `stdin`. |
| `--out-dir DIR` | `patchsplit-out` | Directory where ordered chunk files (`chunk-0001.patch`, ...) are written. |
| `--max-kb N` | `512` | Maximum size per chunk file in KiB (`N * 1024` bytes). |
| `--exclude GLOB` | `[]` | Glob pattern of paths to exclude (repeatable). |
| `--no-default-excludes` | `false` | Disable built-in cache/artifact exclusion globs. |
| `--prefix PREFIX` | `chunk-` | Filename prefix for generated chunk files. |
| `--format text\|json` | `text` | Manifest output format printed to `stdout`. |
| `--version` | — | Show version and exit. |

## Running Tests

Run the offline unit test suite without generating `__pycache__` bytecode:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests
```
