# MutatePy (`mutatepy`)

A zero-dependency Python 3 standard-library CLI for AST-based mutation testing against `unittest` suites, complementing `testgap-python-audit-cli-01b8596a-ceb`.

MutatePy parses target Python source files using `ast`, generates single-point mutants across four operator categories, and runs your `unittest` suite against each mutant in an isolated temporary copy of your project—never modifying your original source files.

## Features

- **Pure Python 3 stdlib**: No external packages required.
- **Isolated execution**: Copies the project into a temporary directory (`tempfile.TemporaryDirectory`) with `PYTHONDONTWRITEBYTECODE=1` and cleans up automatically.
- **Four AST mutation categories**:
  - `comparison`: `==` ↔ `!=`, `<` ↔ `>=`, `<=` ↔ `>`, `is` ↔ `is not`, `in` ↔ `not in`
  - `arithmetic`: `+` ↔ `-`, `*` ↔ `/`, `//` ↔ `/`, `%` ↔ `*`, `**` ↔ `*`, unary `+` ↔ `-`, and augmented assignments (`+=` ↔ `-=`, etc.)
  - `boolean`: `and` ↔ `or`, `True` ↔ `False`, `not x` → `x`
  - `return-None`: `return <expr>` → `return None`
- **Status classification**: Classifies every mutant as `killed`, `survived`, or `timeout`.
- **Reporting & CI gating**: Outputs `text` or `json` reports and enforces `--min-score` thresholds via exit codes.

## Usage

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m mutatepy [TARGET] [OPTIONS]
```

### Examples

Run mutation testing on `src/` using `tests/` with default settings:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m mutatepy src --tests tests
```

Emit JSON and fail if mutation score is below 80%:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m mutatepy src --tests tests --format json --min-score 80
```

Restrict to specific mutation categories and a 2-second per-mutant timeout:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m mutatepy my_module.py --tests tests --operators comparison,boolean --timeout 2.0
```

## CLI Flags

| Flag | Default | Description |
| --- | --- | --- |
| `target` | `.` | Target Python file or directory to mutate. |
| `-r, --root` | auto | Project root directory copied into the isolated temp workspace. |
| `-s, --tests` | `tests` (or `.`) | `unittest` directory or test file path. |
| `-p, --pattern` | `test*.py` | Filename pattern for `unittest discover`. |
| `--exclude` | `[]` | Repeatable glob pattern(s) to exclude from mutation. |
| `-o, --operators` | all | Comma-separated categories: `comparison`, `arithmetic`, `boolean`, `return-None`. |
| `--timeout` | `5.0` | Per-mutant `unittest` timeout in seconds. |
| `-f, --format` | `text` | Output format: `text` or `json`. |
| `--min-score` | none | Minimum mutation score percentage (`0`–`100`). |
| `--skip-baseline` | `false` | Skip the initial baseline `unittest` check before mutating. |

## Exit Codes

- `0`: Baseline passed and `--min-score` (if specified) was met.
- `1`: Mutation score is below `--min-score`, or the baseline `unittest` suite failed.
- `2`: Invalid CLI arguments or missing target/tests path.

## Running MutatePy's Own Tests

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests
```
