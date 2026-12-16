# PlanDiff FloorPlan Diff CLI

Stdlib-only Python 3 CLI (`plandiff`) complementing `floorplan-svg-area-cli` that diffs two 2D house layout JSON revisions.

## Features

- **Strict Schema Validation**: Validates top-level fields (`title`, `units` in `[m, cm, mm, ft, in]`, `scale`, optional `width`/`height`) and entity collections (`rooms`, `walls`, `doors`, `windows`, `furniture`) with unique `id`s.
- **Unit-Aware Entity Matching & Deltas**: Normalizes coordinates and dimensions to meters (`m`) so revisions in different units (e.g., `m` vs `cm` or `ft`) compare accurately, detecting `added`, `removed`, `moved`, `resized`, `moved_and_resized`, `modified`, and `unchanged` entities with position, dimension, length, and area deltas.
- **Deterministic Outputs**:
  - JSON (`--format json` / `--json-out`)
  - Markdown summary (`--format markdown` / `--md-out`)
  - Color-coded SVG diff overlay (`--format svg` / `--svg-out`) with legend (`green`=added, `red`=removed, `amber`=moved, `blue`=resized, `muted`=unchanged)
- **Regression Checks**: Optional `--min-total-area`, `--max-total-area`, `--max-area-loss`, `--min-room-area`, and `--min-clearance` flags that exit non-zero (`1`) on regression or `2` on invalid schema/inputs.

## Usage

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m plandiff rev1.json rev2.json --format markdown
PYTHONDONTWRITEBYTECODE=1 python3 -m plandiff rev1.json rev2.json --json-out diff.json --md-out diff.md --svg-out diff.svg
PYTHONDONTWRITEBYTECODE=1 python3 -m plandiff rev1.json rev2.json --max-area-loss 2.0 --min-clearance 0.8
```

## Running Tests

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```
