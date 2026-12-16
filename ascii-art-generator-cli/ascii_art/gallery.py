"""Curated pack of 10 original pure-ASCII artworks with metadata."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Artwork:
    """An original ASCII artwork with metadata."""

    id: str
    title: str
    category: str
    description: str
    art: str

    @property
    def lines(self) -> tuple[str, ...]:
        return tuple(self.art.splitlines())

    @property
    def width(self) -> int:
        return max((len(line) for line in self.lines), default=0)

    @property
    def height(self) -> int:
        return len(self.lines)


ARTWORKS: tuple[Artwork, ...] = (
    Artwork(
        id="rocket",
        title="Orbital Launch",
        category="space",
        description="A sleek spacecraft lifting off on twin plumes of fire.",
        art=(
            "        /\\\n"
            "       /  \\\n"
            "      | () |\n"
            "      |    |\n"
            "     /| /\\ |\\\n"
            "    /_|____|_\\\n"
            "      / || \\\n"
            "     /  ||  \\\n"
            "    ( * ** * )\n"
            "     \\  ||  /\n"
            "      '~~~~'"
        ),
    ),
    Artwork(
        id="lighthouse",
        title="Coastal Beacon",
        category="architecture",
        description="A stone lighthouse sweeping its beam across dark waves.",
        art=(
            "         _\n"
            "        /_\\\n"
            "     ---(*)---   . . .\n"
            "        | |\n"
            "        |#|\n"
            "       /   \\\n"
            "      |  #  |\n"
            "      |     |\n"
            "     /   #   \\\n"
            "~^~^~|_______|~^~^~\n"
            "  ~^~  ~^~^~  ~^~"
        ),
    ),
    Artwork(
        id="cat",
        title="Curious Whiskers",
        category="animals",
        description="An alert house cat perched and watching the room.",
        art=(
            "   /\\_/\\\n"
            "  ( o.o )\n"
            "  => ^ <=\n"
            "  /  _  \\\n"
            " |  | |  |\n"
            " |__| |__|\n"
            "  (_) (_)"
        ),
    ),
    Artwork(
        id="mountains",
        title="Alpine Dawn",
        category="nature",
        description="Snow-capped peaks rising above a quiet pine valley.",
        art=(
            "          *\n"
            "      /\\      /\\\n"
            "     /  \\    /  \\   /\\\n"
            "    / /\\ \\  / /\\ \\ /  \\\n"
            "   / /  \\ \\/ /  \\ / /\\ \\\n"
            "  /_/____\\__/____\\_/  \\_\\\n"
            "   ^  ^   ^   ^  ^   ^"
        ),
    ),
    Artwork(
        id="coffee",
        title="Morning Brew",
        category="objects",
        description="A steaming mug of freshly poured coffee on a saucer.",
        art=(
            "     ( (\n"
            "      ) )\n"
            "   ........\n"
            "   |      |]\n"
            "   \\      /\n"
            "    `----'\n"
            "  ============"
        ),
    ),
    Artwork(
        id="owl",
        title="Night Watch",
        category="animals",
        description="A horned owl perched silently on a midnight branch.",
        art=(
            "   ,___,\n"
            "   (O,O)\n"
            "   /)  )\n"
            "  (_)_(_)\n"
            "====\"=\"===="
        ),
    ),
    Artwork(
        id="sailboat",
        title="Harbor Breeze",
        category="objects",
        description="A single-masted sailboat gliding over gentle swells.",
        art=(
            "        |\n"
            "       /|\\\n"
            "      / | \\\n"
            "     /  |  \\\n"
            "    /___|___\\\n"
            "  \\___________/\n"
            "~^~^~^~^~^~^~^~^~"
        ),
    ),
    Artwork(
        id="castle",
        title="Highland Keep",
        category="architecture",
        description="A fortified stone keep with twin battlements and gate.",
        art=(
            "  |_|_|       |_|_|\n"
            "  |   |_______|   |\n"
            "  |   |       |   |\n"
            "  | # |  ___  | # |\n"
            "  |   | | | | |   |\n"
            "__|___|_|_|_|_|___|__"
        ),
    ),
    Artwork(
        id="compass",
        title="True North",
        category="objects",
        description="A classic mariner compass rose pointing north.",
        art=(
            "       N\n"
            "       |\n"
            "    \\  |  /\n"
            "  W ---+--- E\n"
            "    /  |  \\\n"
            "       |\n"
            "       S"
        ),
    ),
    Artwork(
        id="saturn",
        title="Ringed Giant",
        category="space",
        description="A ringed planet drifting through a field of stars.",
        art=(
            "   .        *\n"
            "      .---.\n"
            "  .--/     \\--.\n"
            " (   \\     /   )\n"
            "  `--\\_____/--'\n"
            "    *       ."
        ),
    ),
)

_ARTWORK_BY_ID: dict[str, Artwork] = {art.id: art for art in ARTWORKS}


def list_artworks(category: str | None = None) -> list[Artwork]:
    """Return artworks in gallery order, optionally filtered by category."""
    if category is None:
        return list(ARTWORKS)
    target = category.strip().lower()
    return [art for art in ARTWORKS if art.category.lower() == target]


def list_categories() -> list[str]:
    """Return sorted unique artwork categories."""
    return sorted({art.category for art in ARTWORKS})


def get_artwork(identifier: str | int) -> Artwork:
    """Look up an artwork by 1-based index or string id."""
    if isinstance(identifier, int) or (isinstance(identifier, str) and identifier.isdigit()):
        idx = int(identifier)
        if 1 <= idx <= len(ARTWORKS):
            return ARTWORKS[idx - 1]
        raise KeyError(
            f"Artwork index {idx} out of range (1..{len(ARTWORKS)})."
        )

    key = str(identifier).strip().lower()
    if key in _ARTWORK_BY_ID:
        return _ARTWORK_BY_ID[key]
    available = ", ".join(art.id for art in ARTWORKS)
    raise KeyError(f"Unknown artwork '{identifier}'. Available: {available}")


def render_artwork(identifier: str | int, include_header: bool = True) -> str:
    """Render a single artwork with optional title/category header."""
    artwork = get_artwork(identifier)
    if not include_header:
        return artwork.art
    header = f"[{artwork.id}] {artwork.title} ({artwork.category}) - {artwork.description}"
    return f"{header}\n{artwork.art}"


def render_gallery(category: str | None = None, include_header: bool = True) -> str:
    """Render all artworks (or those in a category) separated by blank lines."""
    items = list_artworks(category=category)
    if not items:
        raise KeyError(f"No artworks found for category '{category}'.")
    return "\n\n".join(
        render_artwork(art.id, include_header=include_header) for art in items
    )
