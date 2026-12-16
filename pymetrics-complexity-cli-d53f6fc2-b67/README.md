# pymetrics

A zero-dependency, standard-library Python CLI that uses `ast` to audit Python functions and methods for:

- **Cyclomatic complexity** (`--max-cc`, default: `10`)
- **Maximum nesting depth** (`--max-depth`, default: `4`)
- **Parameter count** (`--max-params`, default: `5`)
- **Function lines of code (LOC)** (`--max-loc`, default: `50`)

## Installation

Requires Python 3.10+. No third-party runtime dependencies.

```bash
pip install -e .
```

Or run directly with Python:

```bash
python3 -B -m pymetrics --help
```

## Usage

```bash
# Audit current directory with default thresholds
python3 -B -m pymetrics .

# Audit specific paths with custom thresholds and JSON output
python3 -B -m pymetrics src/ --max-cc 8 --max-depth 3 --max-params 4 --max-loc 40 --format json

# Ignore specific glob patterns (repeatable)
python3 -B -m pymetrics . --ignore "tests/*" --ignore "*_generated.py"

# Include all analyzed functions in text output
python3 -B -m pymetrics pymetrics/ --verbose
```

## Exit Codes

- `0`: All analyzed functions are within the configured thresholds.
- `1`: One or more functions exceed at least one threshold.
- `2`: Invalid CLI arguments or a target path does not exist.

## Metric Definitions

- **Cyclomatic Complexity (`cc`)**: Starts at `1` per function and increments for `if`, `elif`, `for`, `async for`, `while`, `except`, ternary `if/else`, `match/case` clauses, comprehension `if` filters, and boolean operator branches (`and`/`or`). Nested functions and classes are audited independently.
- **Max Nesting Depth (`max_depth`)**: Maximum depth of nested control-flow blocks (`if`, `for`, `async for`, `while`, `with`, `async with`, `try`, `match`) within a function body. `elif` chains remain at the same depth as their parent `if`.
- **Parameter Count (`params`)**: Total declared parameters in the function signature (positional-only, regular, `*args`, keyword-only, and `**kwargs`).
- **Function LOC (`loc`)**: Line span of the function definition (`end_lineno - lineno + 1`).

## Running Tests

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests -v
```
