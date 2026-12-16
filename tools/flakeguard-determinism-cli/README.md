# FlakeGuard (`flakeguard`)

A zero-dependency, Python standard-library-only CLI that uses `ast` to scan Python test files and directories for common flakiness and determinism hazards. Designed to complement `tools/testgap-python-audit-cli`.

## Requirements

- Python 3.9+ (stdlib only, no third-party dependencies)

## Installation & Usage

Run directly as a module from the repository root:

```bash
python3 -m flakeguard tests/
```

Or install in editable mode (no external dependencies required):

```bash
pip install --no-build-isolation --no-deps -e .
flakeguard tests/
```

### CLI Options

| Option | Description |
| --- | --- |
| `paths` | One or more Python files or directories to scan (defaults to `.`). |
| `--format {text,json}` | Output format (`text` for human-readable output, `json` for machine-readable JSON). Default: `text`. |
| `--strict` | Exit with code `1` when any flakiness hazards are found, or `0` when clean. |
| `--version` | Show the `flakeguard` version and exit. |

### Exit Codes

- `0`: Scan completed cleanly (or hazards were found without `--strict`).
- `1`: Hazards were found and `--strict` was specified.
- `2`: All target paths failed to scan (e.g. missing path or syntax/read error).

### Examples

Scan a directory with text output:

```bash
python3 -m flakeguard tests/
```

Scan with JSON output and strict exit code enforcement (useful in CI):

```bash
python3 -m flakeguard --format json --strict tests/
```

## Detected Hazards

| Rule ID | Severity | Hazard | Examples |
| --- | --- | --- | --- |
| `FG001` | `error` | Blocking sleep calls | `time.sleep(0.5)`, `from time import sleep; sleep(1)` |
| `FG002` | `warning` | Unseeded `random` usage | `random.randint(1, 10)`, `random.choice(items)`, `random.Random()` |
| `FG003` | `warning` | Wall-clock `time` / `datetime` calls | `time.time()`, `time.time_ns()`, `datetime.now()`, `datetime.utcnow()`, `date.today()` |
| `FG004` | `error` | Unmocked network calls | `urllib.request.urlopen(...)`, `http.client.HTTPConnection(...)`, `socket.socket(...)` |
| `FG005` | `error` | Unmocked subprocess / shell calls | `subprocess.run(...)`, `subprocess.Popen(...)`, `os.system(...)` |

### Determinism & Mocking Awareness

- **Seeded `random`**: Calling `random.seed(42)` in the same scope (or instantiating `random.Random(42)`) marks random usage in that scope as deterministic and suppresses `FG002`. Calling `random.seed()` or `random.seed(None)` still triggers `FG002`.
- **Mocked / Patched calls**: Calls wrapped in `@unittest.mock.patch(...)`, `@mock.patch(...)`, `with patch(...):`, or pytest `monkeypatch.setattr(...)` targeting the call or module are recognized as mocked and are not flagged.

## Inline Suppression (`# flakeguard: ignore`)

Suppress all hazards on a specific line:

```python
time.sleep(0.1)  # flakeguard: ignore
```

Suppress specific rule IDs on a line:

```python
token = random.randint(1, 100)  # flakeguard: ignore[FG002]
```

## Running Tests

Run the offline unit test suite without writing bytecode:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```
