# DocDrift

A zero-dependency, stdlib-only Python CLI (`docdrift`) that parses Python AST/`argparse` definitions and Markdown documentation to detect documentation drift.

## Features

- **CLI Flag Verification**: Compares documented CLI flags (in prose, inline code, and shell/CLI code fences) against `argparse` option definitions in the repository.
- **Python Symbol Validation**: Checks inline Python symbol references (such as `lint_repository()` or `docdrift.cli.main`) and fenced `python`/`py` imports against the repository AST.
- **Code Fence Syntax Checking**: Validates syntax of `python`/`py` code fences with `ast.parse` and `json` code fences with `json.loads`.
- **Configurable Scanning**: Supports `--root`, repeatable `--ignore` globs, `--format text|json`, and `0`/`1` exit codes.

## Usage

Run directly as a Python module (no third-party packages required):

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m docdrift --root . --format text
```

### Options

- `--root` — Repository root directory to scan (default: `.`)
- `--format` — Output format: `text` or `json` (default: `text`)
- `--ignore` — Glob pattern of paths to ignore (repeatable, e.g. `--ignore "tests/*"`)
- `--version` — Show the `docdrift` version and exit
- `--help` — Show help message and exit

### Exit Codes

- `0` — No documentation drift or syntax errors found.
- `1` — One or more drift/syntax issues found, or invalid `--root` path.

### Example JSON Output

```json
{
  "root": "/path/to/repo",
  "python_files_scanned": 5,
  "markdown_files_scanned": 1,
  "findings": [],
  "summary": {
    "total": 0,
    "by_kind": {}
  }
}
```

## Running Tests

Run the offline unit test suite with `PYTHONDONTWRITEBYTECODE=1`:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```
