# DeadCode Python Audit CLI (`deadcode`)

A zero-dependency, stdlib-only Python CLI powered by `ast` that scans Python packages for:

- **Unused imports** (`import ...`, `from ... import ...`, respecting `from __future__ import ...` and `__all__`)
- **Unreferenced functions and classes** (top-level `def`, `async def`, and `class`, respecting local/cross-module references and `__all__`)
- **Orphaned modules** (modules never imported by another module, respecting `__init__.py`, `__main__.py`, `if __name__ == "__main__":` entrypoints, and parent `__all__`)

## Usage

Run directly with Python:

```bash
python3 -m deadcode [PATHS...] [OPTIONS]
```

Or install in editable mode and invoke `deadcode`:

```bash
deadcode [PATHS...] [OPTIONS]
```

### Options

- `paths`: One or more files or directories to scan (default: `.`).
- `--format {text,json}`: Output format (`text` by default).
- `--strict`: Exit with code `1` when findings exist, `0` when clean.
- `--ignore GLOB`: Glob pattern to exclude files or directories (repeatable).
- `--version`: Print CLI version and exit.

### Examples

```bash
# Scan current directory in text format
python3 -m deadcode

# Scan src/ in JSON format, ignoring tests, failing CI on findings
python3 -m deadcode src --format json --ignore "tests/*" --strict
```

## Running Tests

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```
