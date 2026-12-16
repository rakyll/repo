"""Custom exceptions for planroute."""

from __future__ import annotations


class PlanRouteError(Exception):
    """Base exception for all planroute errors."""


class ParseError(PlanRouteError):
    """Raised when a floorplan JSON payload is malformed or invalid."""

    def __init__(self, message: str, path: str | None = None) -> None:
        self.path = path
        full = f"{path}: {message}" if path else message
        super().__init__(full)


class ValidationError(PlanRouteError):
    """Raised when floorplan geometry or configuration fails validation."""
