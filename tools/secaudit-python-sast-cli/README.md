# SecAudit (`secaudit`)

A stdlib-only Python 3 AST static security analyzer (SAST) CLI for scanning Python files and packages for unsafe sinks. Complements `tools/errguard-exception-audit-cli`.

## Features

- **Zero third-party dependencies**: built entirely on the Python standard library (`ast`, `tokenize`, `argparse`, `json`).
- **AST-based sink detection** (including import aliases):
  - `SEC001` (`high`): `eval()` / `exec()` calls
  - `SEC002` (`high`): `pickle` / `marshal` `.load()` / `.loads()` deserialization
  - `SEC003` (`high`): `subprocess` calls (`run`, `Popen`, `call`, `check_call`, `check_output`) with `shell=True`
  - `SEC004` (`medium`): weak hash algorithms (`hashlib.md5`, `hashlib.sha1`, `hashlib.new("md5"|"sha1")`)
  - `SEC005` (`medium`): insecure temporary file creation (`tempfile.mktemp`)
  - `SEC006` (`high`): dynamic SQL string construction (f-strings, `.format()`, `%`, `+` concatenation) in `.execute()` / `.executemany()`
- **Reports**: `--format text` (default) and `--format json` with rule IDs, severity, file paths, and line numbers.
- **CI gate**: `--fail-on <none|low|medium|high|critical>` threshold exit code (`1` when matched, `0` otherwise, `2` on invalid path).
- **Inline suppression**: `# secaudit: ignore` or rule-specific `# secaudit: ignore[SEC001, SEC004]`.

## Usage

```bash
# Scan a package or file with text output
python3 -m secaudit path/to/package

# Emit JSON report and fail on medium or higher findings
python3 -m secaudit --format json --fail-on medium path/to/package

# Exclude additional directories
python3 -m secaudit --exclude vendor --exclude migrations src/
```

### Inline Suppression

```python
result = eval(trusted_expr)  # secaudit: ignore
digest = hashlib.md5(data).hexdigest()  # secaudit: ignore[SEC004]
```

## Running Tests

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```
