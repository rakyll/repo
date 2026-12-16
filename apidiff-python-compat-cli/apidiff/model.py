"""Data models for AST-extracted Python public APIs and diff reports."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Literal, Optional

ParamKind = Literal["positional_only", "positional_or_keyword", "var_positional", "keyword_only", "var_keyword"]
SymbolKind = Literal["function", "class", "method", "constant"]
ChangeSeverity = Literal["breaking", "non_breaking"]
SemverBump = Literal["major", "minor", "none"]


@dataclass(frozen=True)
class ParamInfo:
    """Represents a single parameter in a function or method signature."""

    name: str
    kind: ParamKind
    has_default: bool = False
    default_repr: Optional[str] = None
    annotation: Optional[str] = None


@dataclass(frozen=True)
class SignatureInfo:
    """Represents a callable's signature."""

    params: tuple[ParamInfo, ...] = ()
    is_async: bool = False
    return_annotation: Optional[str] = None


@dataclass
class SymbolInfo:
    """Represents a public symbol (function, class, method, or constant)."""

    name: str
    kind: SymbolKind
    signature: Optional[SignatureInfo] = None
    members: Dict[str, "SymbolInfo"] = field(default_factory=dict)
    value_repr: Optional[str] = None
    annotation: Optional[str] = None
    lineno: int = 0


@dataclass
class ModuleAPI:
    """Public API surface of a single Python module."""

    name: str
    symbols: Dict[str, SymbolInfo] = field(default_factory=dict)
    has_dunder_all: bool = False


@dataclass
class PackageAPI:
    """Public API surface of a Python package tree."""

    root_label: str
    modules: Dict[str, ModuleAPI] = field(default_factory=dict)


@dataclass(frozen=True)
class ApiChange:
    """Represents a single detected API change between old and new versions."""

    severity: ChangeSeverity
    change_type: str
    module: str
    symbol: str
    detail: str
    old_value: Optional[str] = None
    new_value: Optional[str] = None


@dataclass
class DiffReport:
    """Complete API diff report and semver recommendation."""

    old_label: str
    new_label: str
    changes: List[ApiChange] = field(default_factory=list)
    modules_compared: int = 0

    @property
    def breaking_changes(self) -> List[ApiChange]:
        return [c for c in self.changes if c.severity == "breaking"]

    @property
    def non_breaking_changes(self) -> List[ApiChange]:
        return [c for c in self.changes if c.severity == "non_breaking"]

    @property
    def has_breaking_changes(self) -> bool:
        return any(c.severity == "breaking" for c in self.changes)

    @property
    def semver_bump(self) -> SemverBump:
        if self.has_breaking_changes:
            return "major"
        if self.non_breaking_changes:
            return "minor"
        return "none"
