# TypeCov

A zero-dependency, Python 3 standard-library CLI (`typecov`) that audits Python files and packages using `ast` and `tokenize` for:

- Missing parameter type annotations (with standard `self`/`cls` method handling)
- Missing return type annotations
- `Any` and `typing.Any` / `typing_extensions.Any` usage
- `# type: ignore` comments (ignoring false positives inside string literals)

`typecov` complements `tools/pymetrics-complexity-cli` by providing lightweight, offline type-hint coverage reporting and CI threshold enforcement.

## Requirements

- Python 3.10+ (standard library only; no third-party dependencies)

## Usage

Run directly as a module from the repository root:

```bash
python3 -m typecov [PATHS...] [--format {text,json}] [--min-coverage FLOAT]
```

### Examples

Audit a package directory with human-readable text output:

```bash
python3 -m typecov my_package/
```

Audit multiple files or directories with JSON output:

```bash
python3 -m typecov my_package/ scripts/helper.py --format json
```

Enforce a minimum package type-annotation coverage threshold (exits `0` if met, `1` if below):

```bash
python3 -m typecov my_package/ --min-coverage 85.0
```

## Coverage Calculation

- Each audited function/method parameter (positional-only, positional/keyword, keyword-only, `*args`, `**kwargs`) counts as one annotation slot.
  - The first `self` or `cls` parameter of non-`@staticmethod` class methods is excluded per PEP 484 conventions.
- Each function/method return value counts as one annotation slot.
- File coverage is `(typed_slots / total_slots) * 100` (or `100.0%` if a file has no functions).
- Package coverage is computed from the aggregate `typed_slots / total_slots` across all analyzed files.

## Exit Codes

- `0`: Audit completed and package coverage meets or exceeds `--min-coverage` (or `--min-coverage` was not specified).
- `1`: Package coverage is strictly below `--min-coverage`.
- `2`: Invalid path or Python `SyntaxError` in an audited file.

## Running Tests

Run the offline `unittest` suite without generating `__pycache__` bytecode:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```

You can also self-audit `typecov` itself:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m typecov typecov/ --min-coverage 95
```
