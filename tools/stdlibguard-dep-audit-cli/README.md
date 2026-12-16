# StdlibGuard (`stdlibguard`)

A zero-dependency, Python standard-library-only CLI that uses Python's `ast` module and `sys.stdlib_module_names` to verify stdlib-only compliance and audit third-party imports against `requirements.txt` and `pyproject.toml` (PEP 621).

Designed to complement `tools/deadcode-python-audit-cli` for lightweight, offline codebase hygiene checks.

## Requirements

- Python 3.11+ (uses `sys.stdlib_module_names` and `tomllib` from the standard library)
- No third-party packages required

## Installation / Running

Run directly from the repository root without installing anything:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m stdlibguard .
```

Or install in editable/standard mode if desired:

```bash
pip install --no-deps -e .
stdlibguard .
```

## Usage & Flags

```text
usage: stdlibguard [-h] [--strict-stdlib] [--format {text,json}]
                   [--requirements REQUIREMENTS] [--pyproject PYPROJECT]
                   [--version]
                   [targets ...]
```

| Flag / Argument | Description |
| --- | --- |
| `targets` | One or more `.py` files or directories to scan (default: `.`). |
| `--strict-stdlib` | Fail (exit `1`) if any third-party imports are found, even if declared in manifests. |
| `--format text\|json` | Output format: human-readable `text` (default) or machine-readable `json`. |
| `--requirements PATH` | Explicit `requirements.txt` path (repeatable). Overrides auto-discovery. |
| `--pyproject PATH` | Explicit `pyproject.toml` path (repeatable). Overrides auto-discovery. |
| `--version` | Show CLI version and exit. |

## Exit Codes

- `0`: Compliant — no scan/manifest errors, no undeclared or unused dependencies, and (when `--strict-stdlib` is set) no third-party imports.
- `1`: Non-compliant — findings detected (undeclared dependencies, unused dependencies, strict-stdlib violations) or invalid input (missing path, syntax error, malformed manifest).

## What It Checks

1. **AST Import Classification**:
   - **Stdlib**: Top-level module is in `sys.stdlib_module_names`.
   - **Local**: Relative imports (`from . import ...`) or top-level modules/packages discovered in the scanned project root (including `src/` layout).
   - **Third-party**: Everything else.
2. **Manifest Parsing & Normalization**:
   - Parses `requirements.txt` (including comments, markers, extras, `-r` includes) and `pyproject.toml` (`[project].dependencies`).
   - Normalizes names per PEP 503 (`[-_.]+` -> `-`, case-insensitive) and maps common PyPI distribution names to import names (e.g., `Pillow` -> `PIL`, `PyYAML` -> `yaml`, `beautifulsoup4` -> `bs4`, `scikit-learn` -> `sklearn`).
3. **Audit Findings**:
   - **Third-party imports**: Flagged as violations under `--strict-stdlib`.
   - **Undeclared dependencies**: Third-party imports missing from manifests.
   - **Unused dependencies**: Declared in manifests but never imported.

## JSON Output Schema (`--format json`)

```json
{
  "schema_version": "1.0",
  "compliant": true,
  "strict_stdlib": false,
  "exit_code": 0,
  "summary": {
    "files_scanned": 5,
    "total_imports": 20,
    "stdlib_imports": 15,
    "local_imports": 5,
    "third_party_imports": 0,
    "declared_dependencies": 0,
    "undeclared_dependencies": 0,
    "unused_dependencies": 0,
    "strict_stdlib_violations": 0,
    "errors": 0
  },
  "manifest_files": ["/path/to/pyproject.toml"],
  "third_party_imports": [],
  "undeclared_dependencies": [],
  "unused_dependencies": [],
  "strict_stdlib_violations": [],
  "errors": []
}
```

## Examples

Verify a project is strictly stdlib-only:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m stdlibguard --strict-stdlib .
```

Audit imports against `requirements.txt` and emit JSON:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m stdlibguard src/ --requirements requirements.txt --format json
```

## Running Unit Tests

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```
