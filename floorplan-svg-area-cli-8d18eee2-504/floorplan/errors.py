"""Exceptions for the floorplan compiler."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Issue:
    """A single structured validation or parsing issue."""

    code: str
    message: str
    path: str = ""

    def to_dict(self) -> dict[str, str]:
        data = {"code": self.code, "message": self.message}
        if self.path:
            data["path"] = self.path
        return data

    def __str__(self) -> str:
        if self.path:
            return f"[{self.code}] {self.path}: {self.message}"
        return f"[{self.code}] {self.message}"


class FloorPlanError(Exception):
    """Base exception for all floorplan errors."""

    exit_code: int = 1


class ParseError(FloorPlanError):
    """Raised when input JSON or spec structure is invalid."""

    exit_code: int = 2

    def __init__(self, message: str, path: str = "") -> None:
        self.path = path
        full = f"{path}: {message}" if path else message
        super().__init__(full)


class ValidationError(FloorPlanError):
    """Raised when floorplan geometry or semantics fail validation."""

    exit_code: int = 3

    def __init__(self, issues: list[Issue] | str) -> None:
        if isinstance(issues, str):
            self.issues: list[Issue] = [Issue(code="validation_error", message=issues)]
        else:
            self.issues = list(issues)
        summary = "; ".join(str(i) for i in self.issues)
        super().__init__(summary)
