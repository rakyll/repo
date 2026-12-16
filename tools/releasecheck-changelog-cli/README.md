# releasecheck

`releasecheck` is a zero-dependency, stdlib-only Python 3 CLI (complementing `tools/docdrift-code-doc-linter-cli`) that:

1. **Validates `CHANGELOG.md`** against [Keep a Changelog](https://keepachangelog.com/) format, SemVer 2.0.0 ordering, duplicate/empty section checks, and version parity with `pyproject.toml` and git tags.
2. **Drafts release notes** (`--draft`) from git commit logs (or a commit-subject file) grouped into standard Keep a Changelog categories.

## Installation

Requires Python 3.11+ (uses only the Python standard library).

Run directly from the repository without installing:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m releasecheck --help
```

Or install in editable/standard mode:

```bash
pip install --no-build-isolation .
releasecheck --help
```

## CLI Options

| Option | Default | Description |
| --- | --- | --- |
| `--changelog PATH` | `CHANGELOG.md` | Path to the changelog file to validate. |
| `--pyproject PATH` | `pyproject.toml` | Path to `pyproject.toml` for version parity checks. |
| `--repo PATH` | `.` | Path to the git repository root. |
| `--tags TAGS` | *(none)* | Comma-separated git tags override (skips `git tag`). |
| `--no-git` | `false` | Skip git tag parity check. |
| `--format text\|json` | `text` | Output format (`text` or `json`). |
| `--strict` | `false` | Treat warnings as errors (exit `1` on any warning or error). |
| `--draft` | `false` | Draft Keep a Changelog release notes from commit logs. |
| `--since REF` | *(latest SemVer tag)* | Start git ref for `--draft`. |
| `--until REF` | `HEAD` | End git ref for `--draft`. |
| `--commits-file PATH` | *(none)* | Read commit subjects from a file instead of `git log`. |
| `--draft-version VERSION` | `pyproject.toml` version or `Unreleased` | Version heading for `--draft`. |
| `--draft-date YYYY-MM-DD` | *(today)* | Release date override for `--draft`. |
| `--version` | — | Print `releasecheck` version and exit. |

## Validation Rules

- **Keep a Changelog format**: Requires `# Changelog` heading, `## [Unreleased]` or `## [X.Y.Z] - YYYY-MM-DD` headings, valid ISO dates, and standard `###` categories (`Added`, `Changed`, `Deprecated`, `Removed`, `Fixed`, `Security`; non-standard categories emit a warning).
- **SemVer ordering**: `[Unreleased]` must precede released versions; released versions must be in strictly descending SemVer 2.0.0 order.
- **Duplicate & empty sections**: Flags duplicate version headings, duplicate `###` subsections within a release, empty `###` subsections, and empty released versions.
- **Version parity**: Verifies that the latest released version in `CHANGELOG.md` matches `[project].version` in `pyproject.toml` and the latest SemVer git tag.

## Examples

Validate `CHANGELOG.md` in text mode:

```bash
python3 -m releasecheck --changelog CHANGELOG.md --pyproject pyproject.toml
```

Validate in strict JSON mode (useful in CI):

```bash
python3 -m releasecheck --format json --strict
```

Draft release notes from git commits since the latest tag:

```bash
python3 -m releasecheck --draft --draft-version 0.2.0 --format text
```

Draft release notes from a local commit-subjects file as JSON:

```bash
python3 -m releasecheck --draft --commits-file commits.txt --draft-version 0.2.0 --format json
```

## Exit Codes

| Code | Meaning |
| --- | --- |
| `0` | Validation passed (no errors, and no warnings when `--strict` is set), or `--draft` succeeded. |
| `1` | Validation failed (errors present, or warnings present with `--strict`), missing input file, or command error. |

## Running Tests

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests
```
