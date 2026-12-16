"""Data models and rule definitions for FlakeGuard."""

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List


@dataclass(frozen=True)
class Rule:
    """Definition of a flakiness hazard rule."""

    rule_id: str
    severity: str
    description: str


RULES: Dict[str, Rule] = {
    "FG001": Rule(
        rule_id="FG001",
        severity="error",
        description="Blocking time.sleep() call introduces timing-dependent flakiness.",
    ),
    "FG002": Rule(
        rule_id="FG002",
        severity="warning",
        description="Unseeded random usage produces non-deterministic test behavior.",
    ),
    "FG003": Rule(
        rule_id="FG003",
        severity="warning",
        description="Wall-clock time/datetime call depends on system clock.",
    ),
    "FG004": Rule(
        rule_id="FG004",
        severity="error",
        description="Unmocked network call depends on external network or DNS.",
    ),
    "FG005": Rule(
        rule_id="FG005",
        severity="error",
        description="Unmocked subprocess or shell call depends on external process state.",
    ),
}


@dataclass(frozen=True)
class Finding:
    """A single flakiness hazard detected in a Python file."""

    file: str
    line: int
    col: int
    severity: str
    rule_id: str
    message: str

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable dictionary representation."""
        return asdict(self)


@dataclass
class ScanResult:
    """Aggregated result of scanning one or more Python files."""

    files_scanned: int = 0
    findings: List[Finding] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)

    @property
    def has_hazards(self) -> bool:
        """Return True if at least one finding was reported."""
        return len(self.findings) > 0

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable dictionary representation."""
        severity_counts: Dict[str, int] = {}
        for item in self.findings:
            severity_counts[item.severity] = severity_counts.get(item.severity, 0) + 1
        return {
            "files_scanned": self.files_scanned,
            "total_findings": len(self.findings),
            "severity_counts": severity_counts,
            "findings": [item.to_dict() for item in self.findings],
            "errors": list(self.errors),
        }
