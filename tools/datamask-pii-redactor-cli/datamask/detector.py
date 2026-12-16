"""Regex-based PII detection for email, phone, and IPv4 addresses."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, List, Optional, Sequence, Tuple

PII_TYPES: Tuple[str, ...] = ("email", "phone", "ipv4")

_EMAIL_RE = re.compile(
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
)

_IPV4_RE = re.compile(
    r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}"
    r"(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)(?![\d.])"
)

_PHONE_RE = re.compile(
    r"(?<!\w)(?:"
    r"(?:\+\d{1,3}[\s.-]?)?(?:\(\d{2,4}\)[\s.-]?|\d{3}[\s.-])\d{3}[\s.-]\d{4}"
    r"|"
    r"\+\d{1,3}(?:[\s.-]\d{2,4}){2,4}"
    r")(?!\w)"
)

_PATTERNS = {
    "email": _EMAIL_RE,
    "ipv4": _IPV4_RE,
    "phone": _PHONE_RE,
}


@dataclass(frozen=True)
class PIIMatch:
    """Represents a single regex PII match inside a string."""

    pii_type: str
    start: int
    end: int
    value: str


def normalize_pii_type(name: str) -> str:
    """Normalize PII type aliases (e.g., 'ip' -> 'ipv4')."""
    lowered = name.strip().lower()
    if lowered in ("ip", "ipv4", "ip_address"):
        return "ipv4"
    if lowered in ("email", "e-mail", "mail"):
        return "email"
    if lowered in ("phone", "tel", "telephone", "phone_number"):
        return "phone"
    raise ValueError(f"Unknown PII type: {name!r}. Expected one of: {', '.join(PII_TYPES)}")


def detect_pii(
    text: str,
    enabled_types: Optional[Iterable[str]] = None,
) -> List[PIIMatch]:
    """Detect non-overlapping PII matches in ``text`` ordered by position.

    Priority on overlaps: email > ipv4 > phone, then earlier start, then longer match.
    """
    if not text:
        return []

    if enabled_types is None:
        active: Sequence[str] = ("email", "ipv4", "phone")
    else:
        normalized = [normalize_pii_type(t) for t in enabled_types]
        # Preserve priority order: email, ipv4, phone
        active = [t for t in ("email", "ipv4", "phone") if t in normalized]

    candidates: List[Tuple[int, int, int, str, str]] = []
    priority_map = {"email": 0, "ipv4": 1, "phone": 2}

    for pii_type in active:
        pattern = _PATTERNS[pii_type]
        for match in pattern.finditer(text):
            candidates.append(
                (
                    match.start(),
                    priority_map[pii_type],
                    -(match.end() - match.start()),
                    pii_type,
                    match.group(0),
                )
            )

    # Sort by start offset, then priority, then longest match
    candidates.sort(key=lambda item: (item[0], item[1], item[2]))

    results: List[PIIMatch] = []
    last_end = -1
    for start, _prio, neg_len, pii_type, value in candidates:
        end = start - neg_len
        if start < last_end:
            continue
        results.append(PIIMatch(pii_type=pii_type, start=start, end=end, value=value))
        last_end = end

    return results
