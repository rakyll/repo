# clispec

A zero-dependency, Python 3 standard-library CLI for running declarative JSON black-box contract tests against CLI tools.

## Features

- **Isolated temp workspaces**: Every test case executes in a fresh temporary directory (with optional seeded files) that is automatically cleaned up after execution.
- **Full process control**: Configure command, arguments, stdin, environment variables (with optional `inherit_env: false`), and per-case timeouts.
- **Rich assertions**:
  - `exit_code`: exact integer exit code check.
  - `stdout` / `stderr`: exact `equals`, `contains`, `not_contains`, `regex`, `not_regex` (string or list of strings), plus parsed `json` assertions (`equals`, `subset`, `fields`, `exists`, `not_exists`).
- **Deterministic reporting & exit codes**:
  - `--format text` (default) or `--format json`
  - Exit `0`: all test cases passed
  - Exit `1`: one or more test cases failed
  - Exit `2`: CLI usage error, missing/invalid suite file, or invalid suite schema

## Usage

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD" python3 -m clispec path/to/suite.json
```

Options:

- `--format {text,json}`: Output report format (default: `text`).
- `--filter SUBSTRING`: Run only cases whose `name` contains `SUBSTRING`.
- `--timeout SECONDS`: Default per-case timeout in seconds (overrides built-in `10.0`s default).
- `--fail-fast`: Stop executing remaining cases after the first failure.
- `--version`: Print version and exit.

## Suite JSON Schema

```json
{
  "name": "example-suite",
  "command": ["python3", "-m", "mycli"],
  "timeout": 5.0,
  "env": {
    "LC_ALL": "C"
  },
  "cases": [
    {
      "name": "prints-json-summary",
      "args": ["--format", "json", "input.txt"],
      "stdin": "hello\n",
      "env": {
        "MY_FLAG": "1"
      },
      "inherit_env": true,
      "files": {
        "input.txt": "sample content\n"
      },
      "timeout": 2.0,
      "expect": {
        "exit_code": 0,
        "stdout": {
          "json": {
            "subset": {
              "status": "ok"
            },
            "fields": {
              "count": 1
            },
            "exists": ["status"],
            "not_exists": ["error"]
          }
        },
        "stderr": {
          "equals": ""
        }
      }
    }
  ]
}
```

### Assertion Reference

- `expect.exit_code`: integer.
- `expect.stdout` / `expect.stderr`: either a string (shorthand for exact `equals`) or an object with any combination of:
  - `equals`: exact string match
  - `contains` / `not_contains`: string or list of strings
  - `regex` / `not_regex`: regex pattern string or list of patterns (`re.search`)
  - `json`: object with any combination of:
    - `equals`: exact parsed JSON equality
    - `subset`: recursive object/array subset match
    - `fields`: object mapping dot-separated paths (e.g. `"summary.passed"` or `"cases.0.name"`) to expected JSON values
    - `exists` / `not_exists`: list of dot-separated paths

## Running Tests

Run unit tests and the self-hosted contract test suite:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```

Run the self-hosted contract suite directly with `clispec`:

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD" python3 -m clispec tests/self_contract_suite.json --format json
```
