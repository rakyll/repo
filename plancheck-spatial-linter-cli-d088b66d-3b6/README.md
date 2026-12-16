# PlanCheck (`plancheck`)

Stdlib-only Python 3 CLI that validates 2D JSON house/floorplan layouts for spatial defects, complementing `floorplan-svg-area-cli`.

## Spatial Rules

| Rule ID | Category | Description |
| --- | --- | --- |
| `PC101` | `overlap` | Overlapping rooms (positive intersection area) |
| `PC102` | `overlap` | Overlapping furniture (positive intersection area) |
| `PC201` | `out_of_bounds` | Room extends outside floorplan `bounds` |
| `PC202` | `out_of_bounds` | Furniture extends outside floorplan `bounds` |
| `PC203` | `out_of_bounds` | Opening (door/window) extends outside floorplan `bounds` |
| `PC204` | `out_of_bounds` | Furniture extends outside its assigned `room_id` |
| `PC301` | `blocked_opening` | Furniture overlaps a door or its clearance zone |
| `PC302` | `blocked_opening` | Furniture overlaps a window or its clearance zone |
| `PC401` | `walkway_clearance` | Gap between two furniture items is `> 0` and `< min_walkway` |

## Usage

```bash
# Text output (default)
PYTHONDONTWRITEBYTECODE=1 python3 -m plancheck examples/clean_layout.json

# JSON output
PYTHONDONTWRITEBYTECODE=1 python3 -m plancheck examples/defective_layout.json --format json

# Custom minimum walkway clearance
PYTHONDONTWRITEBYTECODE=1 python3 -m plancheck examples/clean_layout.json --min-walkway 80
```

### Exit Codes

- `0`: Floorplan is clean (0 defects).
- `1`: One or more spatial defects were found.
- `2`: Invalid CLI arguments, unreadable file, or invalid JSON/schema.

## Input JSON Schema

```json
{
  "bounds": { "x": 0, "y": 0, "width": 1000, "height": 800 },
  "units": "cm",
  "min_walkway": 60,
  "rooms": [
    { "id": "living_room", "x": 0, "y": 0, "width": 600, "height": 800 }
  ],
  "furniture": [
    { "id": "sofa", "room_id": "living_room", "x": 40, "y": 100, "width": 220, "height": 90 }
  ],
  "openings": [
    { "id": "front_door", "type": "door", "x": 250, "y": 0, "width": 90, "height": 10, "swing_direction": "south", "clearance_depth": 80 }
  ]
}
```

## Running Tests

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```
