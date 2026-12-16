"""SemVer 2.0.0 parsing, validation, and comparison utilities."""

from __future__ import annotations

import re
from dataclasses import dataclass

SEMVER_RE = re.compile(
    r"^(?P<major>0|[1-9]\d*)"
    r"\.(?P<minor>0|[1-9]\d*)"
    r"\.(?P<patch>0|[1-9]\d*)"
    r"(?:-(?P<prerelease>(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)"
    r"(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*))?"
    r"(?:\+(?P<build>[0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*))?$"
)


@dataclass(frozen=True)
class SemVer:
    """Represents a parsed Semantic Version 2.0.0."""

    major: int
    minor: int
    patch: int
    prerelease: tuple[str, ...] = ()
    build: tuple[str, ...] = ()
    raw: str = ""

    @classmethod
    def parse(cls, version_str: str) -> SemVer:
        """Parse a SemVer string (with optional leading 'v'). Raises ValueError if invalid."""
        cleaned = version_str.strip()
        if cleaned.startswith(("v", "V")):
            cleaned = cleaned[1:]
        match = SEMVER_RE.match(cleaned)
        if not match:
            raise ValueError(f"Invalid SemVer: {version_str!r}")
        pre_raw = match.group("prerelease")
        build_raw = match.group("build")
        return cls(
            major=int(match.group("major")),
            minor=int(match.group("minor")),
            patch=int(match.group("patch")),
            prerelease=tuple(pre_raw.split(".")) if pre_raw else (),
            build=tuple(build_raw.split(".")) if build_raw else (),
            raw=cleaned,
        )

    def _prerelease_key(self) -> tuple[int, tuple[tuple[int, int | str], ...]]:
        # Absence of prerelease has higher precedence than any prerelease (1 > 0).
        if not self.prerelease:
            return (1, ())
        parts: list[tuple[int, int | str]] = []
        for ident in self.prerelease:
            if ident.isdigit():
                parts.append((0, int(ident)))
            else:
                parts.append((1, ident))
        return (0, tuple(parts))

    def sort_key(self) -> tuple[int, int, int, tuple[int, tuple[tuple[int, int | str], ...]]]:
        """Return a comparable key following SemVer 2.0.0 precedence rules."""
        return (self.major, self.minor, self.patch, self._prerelease_key())

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, SemVer):
            return NotImplemented
        return self.sort_key() < other.sort_key()

    def __le__(self, other: object) -> bool:
        if not isinstance(other, SemVer):
            return NotImplemented
        return self.sort_key() <= other.sort_key()

    def __gt__(self, other: object) -> bool:
        if not isinstance(other, SemVer):
            return NotImplemented
        return self.sort_key() > other.sort_key()

    def __ge__(self, other: object) -> bool:
        if not isinstance(other, SemVer):
            return NotImplemented
        return self.sort_key() >= other.sort_key()

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, SemVer):
            return NotImplemented
        # Build metadata is ignored when determining version precedence.
        return self.sort_key() == other.sort_key()

    def __str__(self) -> str:
        base = f"{self.major}.{self.minor}.{self.patch}"
        if self.prerelease:
            base += "-" + ".".join(self.prerelease)
        if self.build:
            base += "+" + ".".join(self.build)
        return base
