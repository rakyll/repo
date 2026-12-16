# PlanFurnish Clearance CLI (`planfurnish`)

A zero-dependency, stdlib Python 3 CLI complementing `floorplan-svg-area-cli` and `plancheck-spatial-linter-cli` that places and validates room-typed furniture and fixtures on 2D JSON house layouts.

## Features

- **Room-Typed Catalog Placement (`--auto-place`)**: Loads a JSON furniture catalog keyed or tagged by room type (`living`, `bedroom`, `kitchen`, `bathroom`, etc.) and places items into matching rooms while respecting walls, door swings, and walkways.
- **Clearance & Collision Validation**:
  - Wall / room-boundary collisions (`WALL_COLLISION`, `OUT_OF_BOUNDS`, `OUT_OF_ROOM`)
  - Furniture-to-furniture collisions (`FURNITURE_COLLISION`)
  - Door-swing collisions (`DOOR_SWING_COLLISION`)
  - Blocked walkways & pinched gaps (`BLOCKED_WALKWAY`) below `--min-clearance` (falling back to layout `min_walkway`)
  - Room-type mismatches (`ROOM_TYPE_MISMATCH`) when a catalog is supplied
- **Outputs**:
  - Updated 2D JSON layout (`--out-json`)
  - Clearance violation report in `text` or `json` (`--format`), exiting with code `1` on violations and `0` when clean
  - Annotated SVG (`--out-svg`) rendering rooms, openings/door swings, furniture, and violation callouts

## Usage

```bash
# Auto-place catalog furniture, validate clearances, and emit JSON + SVG
PYTHONDONTWRITEBYTECODE=1 python3 -m planfurnish examples/sample_layout.json \
  --catalog examples/sample_catalog.json \
  --auto-place \
  --out-json out_layout.json \
  --out-svg out_plan.svg

# Validate an existing layout with JSON report
PYTHONDONTWRITEBYTECODE=1 python3 -m planfurnish examples/sample_layout.json \
  --catalog examples/sample_catalog.json \
  --min-clearance 0.9 \
  --format json
```

## Running Tests

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests
```
