"""Masking, hashing, redaction, and rule matching logic."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from .detector import PII_TYPES, detect_pii, normalize_pii_type

MODES: Tuple[str, ...] = ("mask", "hash", "redact")
REDACT_TOKEN = "[REDACTED]"


def validate_mode(mode: str) -> str:
    """Validate and normalize a masking mode."""
    lowered = mode.strip().lower()
    if lowered not in MODES:
        raise ValueError(f"Unknown mode: {mode!r}. Expected one of: {', '.join(MODES)}")
    return lowered


@dataclass(frozen=True)
class Rule:
    """Represents a column, key/path, or PII-type masking rule."""

    kind: str  # "column", "key", "field", or "pii"
    target: str
    mode: str

    def matches_column(self, column_name: str) -> bool:
        if self.kind not in ("column", "field"):
            return False
        return self.target == column_name

    def matches_key_path(self, key: str, path: str) -> bool:
        if self.kind not in ("key", "field"):
            return False
        if "." not in self.target and "*" not in self.target:
            return self.target == key or self.target == path
        return _match_dot_path(self.target, path)


def _match_dot_path(pattern: str, path: str) -> bool:
    """Match a dot-separated path against a pattern supporting '*' wildcards."""
    pat_parts = pattern.split(".")
    path_parts = path.split(".")
    if len(pat_parts) != len(path_parts):
        return False
    return all(p == "*" or p == v for p, v in zip(pat_parts, path_parts))


def parse_rule(spec: str, default_mode: str = "mask") -> Rule:
    """Parse a rule specification string into a Rule.

    Supported formats:
      - ``col:<name>:<mode>`` or ``column:<name>:<mode>``
      - ``key:<path>:<mode>`` or ``path:<path>:<mode>``
      - ``pii:<type>:<mode>``
      - ``<pii_type>:<mode>`` (for email, phone, ipv4, ip)
      - ``<field_or_path>:<mode>``
      - Any of the above without ``:<mode>`` uses ``default_mode``.
    """
    raw = spec.strip()
    if not raw:
        raise ValueError("Rule specification cannot be empty.")

    parts = raw.split(":")
    prefix = parts[0].strip().lower()

    if prefix in ("col", "column", "key", "path", "pii"):
        if len(parts) < 2 or not parts[1].strip():
            raise ValueError(f"Invalid rule {spec!r}: missing target after {prefix!r}.")
        target = parts[1].strip()
        mode = validate_mode(parts[2]) if len(parts) >= 3 else validate_mode(default_mode)
        if len(parts) > 3:
            raise ValueError(f"Invalid rule {spec!r}: too many ':' separators.")
        kind_map = {
            "col": "column",
            "column": "column",
            "key": "key",
            "path": "key",
            "pii": "pii",
        }
        kind = kind_map[prefix]
        if kind == "pii":
            target = normalize_pii_type(target)
        return Rule(kind=kind, target=target, mode=mode)

    if len(parts) == 1:
        target = parts[0].strip()
        mode = validate_mode(default_mode)
    elif len(parts) == 2:
        target = parts[0].strip()
        mode = validate_mode(parts[1])
    else:
        raise ValueError(f"Invalid rule {spec!r}: too many ':' separators.")

    if not target:
        raise ValueError(f"Invalid rule {spec!r}: empty target.")

    if target.lower() in ("email", "e-mail", "mail", "phone", "tel", "telephone", "phone_number", "ipv4", "ip", "ip_address"):
        return Rule(kind="pii", target=normalize_pii_type(target), mode=mode)

    return Rule(kind="field", target=target, mode=mode)


@dataclass
class MaskStats:
    """Tracks redaction counts during processing."""

    records_processed: int = 0
    total_redactions: int = 0
    redactions_by_type: Dict[str, int] = field(default_factory=dict)
    redactions_by_rule: Dict[str, int] = field(default_factory=dict)

    def record_type(self, pii_type: str, count: int = 1) -> None:
        self.total_redactions += count
        self.redactions_by_type[pii_type] = self.redactions_by_type.get(pii_type, 0) + count

    def record_rule(self, rule_target: str, count: int = 1) -> None:
        self.total_redactions += count
        self.redactions_by_rule[rule_target] = self.redactions_by_rule.get(rule_target, 0) + count

    def merge(self, other: "MaskStats") -> None:
        self.records_processed += other.records_processed
        self.total_redactions += other.total_redactions
        for k, v in other.redactions_by_type.items():
            self.redactions_by_type[k] = self.redactions_by_type.get(k, 0) + v
        for k, v in other.redactions_by_rule.items():
            self.redactions_by_rule[k] = self.redactions_by_rule.get(k, 0) + v


class Masker:
    """Applies deterministic PII masking, hashing, and redaction."""

    def __init__(
        self,
        mode: str = "mask",
        seed: str = "datamask-default-seed",
        rules: Sequence[Rule] = (),
        detect_types: Optional[Sequence[str]] = PII_TYPES,
    ) -> None:
        self.mode = validate_mode(mode)
        self.seed = str(seed)
        self.rules = list(rules)
        if detect_types is None:
            self.detect_types: Tuple[str, ...] = ()
        else:
            self.detect_types = tuple(normalize_pii_type(t) for t in detect_types)

        self._pii_mode_overrides: Dict[str, str] = {
            r.target: r.mode for r in self.rules if r.kind == "pii"
        }

    def transform_value(self, value: str, mode: Optional[str] = None, pii_type: Optional[str] = None) -> str:
        """Transform a single string value according to the given mode and PII type."""
        active_mode = validate_mode(mode or self.mode)
        if active_mode == "redact":
            return REDACT_TOKEN
        if active_mode == "hash":
            digest = hashlib.sha256(f"{self.seed}:{value}".encode("utf-8")).hexdigest()[:16]
            return f"sha256:{digest}"
        return self._mask_format_preserving(value, pii_type=pii_type)

    def _mask_format_preserving(self, value: str, pii_type: Optional[str] = None) -> str:
        if pii_type == "email" and "@" in value:
            local, domain = value.split("@", 1)
            prefix = local[0] if len(local) > 1 else "*"
            return f"{prefix}***@{domain}"

        if pii_type == "ipv4":
            parts = value.split(".")
            if len(parts) == 4:
                return f"{parts[0]}.{parts[1]}.*.*"

        if pii_type == "phone":
            digits = re.sub(r"\D", "", value)
            if len(digits) >= 4:
                return f"***-***-{digits[-4:]}"
            return "***"

        # Generic field masking
        if len(value) <= 2:
            return "*" * len(value)
        if len(value) <= 4:
            return value[0] + ("*" * (len(value) - 1))
        return f"{value[0]}***{value[-1]}"

    def mask_text(self, text: str, stats: Optional[MaskStats] = None) -> str:
        """Detect and transform regex PII occurrences within a free-form string."""
        if not text or not self.detect_types:
            return text

        matches = detect_pii(text, enabled_types=self.detect_types)
        if not matches:
            return text

        chunks: List[str] = []
        cursor = 0
        for match in matches:
            chunks.append(text[cursor:match.start])
            mode = self._pii_mode_overrides.get(match.pii_type, self.mode)
            chunks.append(self.transform_value(match.value, mode=mode, pii_type=match.pii_type))
            if stats is not None:
                stats.record_type(match.pii_type, 1)
            cursor = match.end
        chunks.append(text[cursor:])
        return "".join(chunks)

    def mask_column_cell(self, column_name: str, value: str, stats: Optional[MaskStats] = None) -> str:
        """Mask a CSV cell, checking column rules first and falling back to regex detection."""
        for rule in self.rules:
            if rule.matches_column(column_name):
                if value == "":
                    return value
                if stats is not None:
                    stats.record_rule(rule.target, 1)
                return self.transform_value(value, mode=rule.mode)
        return self.mask_text(value, stats=stats)

    def mask_json_value(
        self,
        obj: Any,
        stats: Optional[MaskStats] = None,
        path: str = "",
        key: str = "",
    ) -> Any:
        """Recursively mask a parsed JSON/JSONL value."""
        if isinstance(obj, dict):
            result: Dict[str, Any] = {}
            for k, v in obj.items():
                child_path = f"{path}.{k}" if path else str(k)
                result[k] = self.mask_json_value(v, stats=stats, path=child_path, key=str(k))
            return result

        if isinstance(obj, list):
            child_path = f"{path}.*" if path else "*"
            return [
                self.mask_json_value(item, stats=stats, path=child_path, key=key)
                for item in obj
            ]

        if key:
            for rule in self.rules:
                if rule.matches_key_path(key=key, path=path):
                    if obj is None or obj == "":
                        return obj
                    if stats is not None:
                        stats.record_rule(rule.target, 1)
                    return self.transform_value(str(obj), mode=rule.mode)

        if isinstance(obj, str):
            return self.mask_text(obj, stats=stats)

        return obj
