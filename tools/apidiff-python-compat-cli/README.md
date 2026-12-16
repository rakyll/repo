# apidiff

`apidiff` is a zero-dependency, Python 3 standard-library CLI tool that uses Python's `ast` module (and `subprocess` for git refs) to compare two Python package trees or git refs for breaking public API changes and recommend semantic version (semver) bumps.

It complements `tools/testgap-python-audit-cli` by focusing on public API compatibility across releases.

## Features

- **AST-based public API extraction** (no code execution or importing of target packages):
  - Respects `__all__` when defined as a static list/tuple/set of strings; otherwise treats non-`_`-prefixed symbols and dunder methods (`__init__`, `__call__`, etc.) as public.
  - Extracts modules, classes, methods, functions, and module/class constants.
  - Captures full callable signatures: positional-only (`/`), positional-or-keyword, `*args`, keyword-only (`*`), `**kwargs`, default values, and `async def` vs `def`.
- **Breaking vs. Non-breaking classification**:
  - **Breaking (`major`):** removed public modules/symbols/methods, removed parameters, newly required parameters, lost defaults, changed default values, incompatible parameter kind changes, reordered positional parameters, `def` <-> `async def` changes, or symbol kind changes.
  - **Non-breaking (`minor`):** added public modules/symbols/methods, added optional parameters with defaults, added `*args`/`**kwargs`, parameter gained a default, parameter kind relaxation (e.g., positional-only -> positional-or-keyword), or constant value updates.
- **Directory & Git ref comparison:** compare two directories, `.py` files, or git refs (`ref1 ref2`, `ref1:subpath ref2:subpath`, or `--path <subpath>`).
- **Multiple output formats:** `text`, `json`, and `markdown`.
- **CI-ready `--strict` mode:** returns exit code `1` when breaking changes are detected.

## Usage

Run directly as a module:

```bash
python3 -m apidiff path/to/old_pkg path/to/new_pkg
```

Or via the `apidiff` console script (after `pip install -e .` or `pip install .`):

```bash
apidiff v1.0.0 v1.1.0 --path src/mypkg --format markdown --strict
```

Compare specific subpaths in git refs:

```bash
apidiff HEAD~1:src/mypkg HEAD:src/mypkg --format json
```

## CLI Options

| Option | Description |
| --- | --- |
| `old` | Old package directory, `.py` file, or git ref (`ref` or `ref:subpath`). |
| `new` | New package directory, `.py` file, or git ref (`ref` or `ref:subpath`). |
| `--format {text,json,markdown}` | Output format (default: `text`). |
| `--strict` | Exit with code `1` if breaking changes are detected, `0` otherwise. |
| `--git` | Force interpreting `old` and `new` as git refs. |
| `--repo PATH` | Git repository root for git ref comparisons (default: `.`). |
| `--path SUBPATH` | Package subdirectory within git refs. |
| `--include-private` | Include `_`-prefixed private symbols and modules. |
| `--version` | Show CLI version and exit. |

## Semver Recommendation Rules

- `major`: One or more **breaking** public API changes detected.
- `minor`: Zero breaking changes, and one or more **non-breaking** additions/changes detected.
- `none`: No public API changes detected.

## Exit Codes

- `0`: Success (and no breaking changes when `--strict` is enabled).
- `1`: Breaking public API changes detected while `--strict` is enabled.
- `2`: Invalid CLI arguments, missing path, syntax error, or git error.

## Running Tests

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```
