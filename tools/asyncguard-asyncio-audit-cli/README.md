# AsyncGuard

`asyncguard` is a zero-dependency, Python 3 standard-library CLI tool that uses Python's `ast` module to statically scan Python files and packages for common `asyncio` bugs.

## Installation

Install in editable mode or run directly as a module with Python 3.9+:

```bash
pip install -e .
```

Or run without installing:

```bash
python3 -m asyncguard path/to/package
```

## Usage

```text
usage: asyncguard [-h] [--format {text,json}] [--strict] [paths ...]

Static AST-based asyncio bug auditor for Python packages.

positional arguments:
  paths                 Python files or directories to scan (default: current directory).

options:
  -h, --help            show this help message and exit
  --format {text,json}  Output format (default: text).
  --strict              Exit with code 1 if any asyncio issues are found.
```

### Exit Codes

- `0`: Scan completed with no findings (or findings present without `--strict`).
- `1`: Findings were detected and `--strict` was specified.
- `2`: Invalid CLI usage or a target path does not exist.

## Rules

| Rule | Description |
| --- | --- |
| `blocking-call` | Flags blocking calls inside `async def`: `time.sleep()`, `subprocess.run()` / `call()` / `check_call()` / `check_output()` / `Popen()`, `requests.*()`, `urllib.request.urlopen()`, and `open()`. Sync helpers and callbacks passed to `asyncio.to_thread()` are not flagged. |
| `unawaited-coroutine` | Flags calls to `async def` functions/methods and standard `asyncio` coroutines (`asyncio.sleep`, `asyncio.gather`, `asyncio.wait_for`, etc.) whose coroutine object is neither awaited, returned, yielded, nor passed to another call (e.g., `asyncio.create_task()`). |
| `bare-create-task` | Flags standalone `create_task()` / `asyncio.create_task()` / `loop.create_task()` statements whose `Task` reference is discarded (which risks premature garbage collection in Python 3.11+). `TaskGroup.create_task()` is exempted. |

## Examples

Scan a package with text output:

```bash
python3 -m asyncguard src/
```

Example text output:

```text
src/worker.py:12:5: [blocking-call] Blocking call 'time.sleep()' inside async def; use 'await asyncio.sleep()' instead.
src/worker.py:15:5: [bare-create-task] Bare 'asyncio.create_task()' call discards the Task reference; assign it to a variable or track it in a set to prevent premature GC.
Found 2 issue(s) in 1 file(s).
```

Scan in CI with JSON output and strict exit code:

```bash
python3 -m asyncguard --format json --strict src/
```

## Running Tests

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```
