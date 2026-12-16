# errguard

`errguard` is a zero-dependency, Python 3 standard-library CLI that uses `ast` to audit Python files and packages for exception-handling anti-patterns, complementing `tools/pymetrics-complexity-cli`.

## Rules

| Rule | Name | Description |
| --- | --- | --- |
| `EG001` | Bare `except:` | Detects bare `except:` blocks (`handler.type is None`), which catch `SystemExit` and `KeyboardInterrupt`. |
| `EG002` | Swallowed exception | Detects `except` blocks whose body contains only `pass` or `continue`. |
| `EG003` | Broad `except` without logging or re-raise | Detects `except Exception` or `except BaseException` blocks that neither re-raise nor log (`logging.*`, `logger.*`, `warnings.warn`, or `print`). |
| `EG004` | `raise` without `from` | Detects `raise Exc(...)` inside `except` blocks without an explicit `from` clause (bare `raise` is allowed). |

## Usage

```bash
python3 -m errguard [OPTIONS] [PATH ...]
```

Or via the console script entry point (`errguard` in `pyproject.toml`):

```bash
errguard [OPTIONS] [PATH ...]
```

### Flags

- `PATH ...`: One or more Python files or directories to scan recursively (defaults to `.`).
- `--ignore GLOB`: Glob pattern for files or directories to skip (repeatable, e.g. `--ignore "tests/*" --ignore "*_pb2.py"`).
- `--format {text,json}`: Output format (`text` by default, or `json`).
- `--version`: Print the `errguard` version and exit.

### Exit Codes

- `0`: Clean — no anti-patterns detected.
- `1`: Findings detected.
- `2`: Invalid usage or I/O / syntax error while reading target files.

## Examples

Audit a package in text mode:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m errguard my_package/
```

Audit multiple paths, ignoring tests and generated files, with JSON output:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m errguard src/ scripts/ --ignore "tests/*" --ignore "*_pb2.py" --format json
```

## Running Tests

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```
