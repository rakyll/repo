# fencecheck

`fencecheck` is a zero-dependency, Python standard-library CLI that validates fenced code blocks in Markdown files and reports accurate `file:line` diagnostics. It complements `docdrift` (`docdrift-code-doc-linter-cli-7c7d9b07-f67`) by checking that embedded code examples are syntactically valid.

## Supported Languages

| Fence Tags | Validator |
| --- | --- |
| `python`, `py` | `ast.parse` |
| `json` | `json.loads` |
| `ini`, `cfg` | `configparser.ConfigParser` |

Unsupported or untagged code blocks are skipped cleanly.

## Usage

Run directly as a module (without writing `.pyc` bytecode):

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -B -m fencecheck [OPTIONS] [PATHS...]
```

If `PATHS` is omitted, `fencecheck` scans the current directory (`.`) recursively for `.md` and `.markdown` files.

### Flags

- `--lang LANG` — Filter validation to specific language(s) (`python`, `py`, `json`, `ini`, `cfg`). Repeatable or comma-separated (e.g., `--lang python,json` or `--lang python --lang json`).
- `--ignore GLOB` — Glob pattern for files or paths to ignore. Repeatable (e.g., `--ignore "drafts/*" --ignore "*.draft.md"`).
- `--format {text,json}` — Output format (`text` by default, or `json` for machine-readable output).
- `--version` — Print the `fencecheck` version and exit.

### Exit Codes

- `0`: All checked code blocks are valid and no file/path errors occurred.
- `1`: One or more validation diagnostics or file/path errors were found.

## Examples

Validate all Markdown files in `docs/`:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -B -m fencecheck docs/
```

Validate only Python and JSON blocks, ignoring draft files, with JSON output:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -B -m fencecheck README.md docs/ --lang python,json --ignore "**/drafts/*" --format json
```

Example valid fenced blocks:

```python
def greet(name: str) -> str:
    return f"Hello, {name}!"
```

```json
{
  "tool": "fencecheck",
  "stdlib_only": true
}
```

```ini
[fencecheck]
format = text
```

Example diagnostic output (`--format text`):

```text
docs/guide.md:14:9: [python] invalid syntax
Checked 1 file(s), 2 block(s), 1 diagnostic(s), 0 error(s).
```

## Running Tests

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests
```
