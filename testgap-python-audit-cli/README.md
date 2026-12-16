# testgap

A zero-dependency Python standard library CLI that uses `ast` to map Python source modules and public functions/classes against `test_*.py` files, flagging 0-test modules and untested public symbols.

## Usage

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m testgap --src . --tests tests
```

### Options

- `--src PATH`: Source directory or file to scan (repeatable; defaults to `.`).
- `--tests PATH`: Test directory or file to scan for `test_*.py` (defaults to `--src`).
- `--ignore GLOB`: Glob pattern to ignore (repeatable).
- `--no-default-ignores`: Disable built-in ignore patterns (`.git`, `__pycache__`, `.venv`, etc.).
- `--format {text,json}`: Output format (`text` or `json`, default `text`).
- `--min-coverage PCT`: Minimum required public symbol coverage percentage (`0`–`100`). Exits with code `1` if below threshold.
- `-v, --verbose`: Include per-module breakdown in text output.
- `--version`: Show version and exit.

## Running Tests

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```
