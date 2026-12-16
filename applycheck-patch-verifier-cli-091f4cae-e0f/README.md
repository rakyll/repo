# applycheck

Stdlib-only Python 3 CLI that dry-runs unified `.patch` / `git diff` files against a target repository tree to flag new-file/index collisions, missing target files, and hunk context/line mismatches before running `git apply`.

Complementing `envprobe-runtime-doctor-cli-fdf45935-324`, `applycheck` requires no third-party dependencies and runs offline on Python 3.11+.

## Usage

```bash
python3 applycheck.py [--repo PATH] [--format text|json] <patch>
```

Use `-` as `<patch>` to read a patch from `stdin`:

```bash
git diff | python3 applycheck.py --repo /path/to/repo --format json -
```

## Options

| Option | Default | Description |
| --- | --- | --- |
| `patch` | *(required)* | Path to unified `.patch` / `git diff` file, or `-` for `stdin`. |
| `--repo PATH` | `.` | Target repository root directory to dry-run against. |
| `--format {text,json}` | `text` | Output format (`text` for human-readable report, `json` for structured output). |

## Checks Performed

- **New-file / index collisions**: Detects when a patch creates (`new file mode` / `--- /dev/null`) or renames (`rename to`) a file at a path that already exists in `--repo` (or is created twice in the same patch).
- **Missing target files**: Detects when a patch modifies, deletes, or renames from a file that does not exist in `--repo`.
- **Hunk context / line mismatches**: Verifies each `@@ -old_start,old_count +new_start,new_count @@` hunk against the target file's lines and reports failing hunk line numbers.
- **Path safety**: Rejects absolute paths or `..` path traversal escaping `--repo`.

## Output Formats

### Text (`--format text`)

```text
applycheck: repo=/path/to/repo patch=changes.patch
result: FAILED (1/3 files applicable)
collision_paths: exists.txt
  [OK] modify: ok.txt
  [COLLISION] add: exists.txt
    - New-file/index collision: exists.txt already exists
  [HUNK_MISMATCH] modify: bad_hunk.txt (failing hunk lines: 1)
    - Hunk at line 1 context/line mismatch (first mismatch at line 1)
```

### JSON (`--format json`)

Emits a JSON object containing:
- `repo`, `patch`, `applicable` (boolean)
- `summary` (`total_files`, `applicable_files`, `failing_files`, `collisions`, `missing_targets`, `hunk_mismatches`)
- `collision_paths` (list of colliding target paths)
- `files` (per-file `path`, `old_path`, `new_path`, `operation`, `applicable`, `status`, `collision_paths`, `failing_hunk_lines`, `issues`)

## Exit Codes

- `0`: All file diffs in the patch are applicable to `--repo`.
- `1`: One or more collisions, missing targets, hunk mismatches, invalid paths, or CLI/parse errors occurred.

## Running Tests

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```
