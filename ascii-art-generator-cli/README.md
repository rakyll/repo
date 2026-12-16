# ASCII Art Generator CLI (`ascii-art`)

A self-contained, zero-dependency Python CLI and library for:

1. **Image-to-ASCII conversion** — Pure-Python PNG and baseline JPEG (`SOF0`) decoder with configurable width, aspect-ratio correction, brightness inversion, and character ramps (`standard`, `detailed`, `simple`, `minimal`, `binary`, or custom strings).
2. **Text-to-banner rendering** — 3 built-in pure-ASCII fonts (`block`, `slant`, `mini`) supporting letters, digits, punctuation, multiline text, and configurable letter spacing.
3. **Curated 10-artwork gallery** — 10 original pure-ASCII artworks with titles, categories, and descriptions.

## Requirements

- Python 3.10+ (standard library only; no external runtime dependencies)

## Quick Start

Run directly from the repository root with `python3 -m ascii_art` (or install with `pip install --no-build-isolation -e .` to use the `ascii-art` command):

```bash
python3 -m ascii_art --help
python3 -m ascii_art --version
```

### 1. Image to ASCII (`image`)

Convert a PNG or baseline JPEG image to ASCII art:

```bash
# List built-in character ramp presets
python3 -m ascii_art image --list-ramps

# Convert a PNG image with custom width and ramp
python3 -m ascii_art image tests/fixtures/images/circle_rgba.png --width 24 --ramp standard

# Convert a baseline JPEG with inverted brightness and save to a file
python3 -m ascii_art image tests/fixtures/images/stripes_gray.jpg --width 24 --invert --output /tmp/stripes.txt
```

### 2. Text to Banner (`banner`)

Render text using one of the 3 built-in fonts (`block`, `slant`, `mini`):

```bash
# List built-in fonts
python3 -m ascii_art banner --list-fonts

# Render with the default 'block' font
python3 -m ascii_art banner "HELLO!"

# Render with 'slant' or 'mini'
python3 -m ascii_art banner "ASCII" --font slant
python3 -m ascii_art banner "2026!" --font mini --spacing 2
```

### 3. Curated Gallery (`gallery`)

Browse and display the 10 original ASCII artworks:

```bash
# List all 10 artworks with metadata
python3 -m ascii_art gallery --list

# Show a specific artwork by id or 1-based index
python3 -m ascii_art gallery --show rocket
python3 -m ascii_art gallery --show 3 --no-header

# Display all artworks in a category
python3 -m ascii_art gallery --all --category space
```

## Python API

```python
from ascii_art import ConversionOptions, image_to_ascii, render_artwork, render_banner

print(render_banner("HI!", font="mini"))
print(render_artwork("rocket"))
print(image_to_ascii("tests/fixtures/images/circle_rgba.png", ConversionOptions(width=24)))
```

## Testing

Run the full unit, CLI end-to-end, and golden-file snapshot test suite:

```bash
python3 -m unittest discover -s tests -v
```

To regenerate deterministic PNG/JPEG test fixtures:

```bash
python3 tests/fixtures/generate_fixtures.py
```

## Known Limitations

- Progressive JPEGs (`SOF2`) and interlaced PNGs are not supported by the pure-Python decoder and raise `ImageDecodeError`.
