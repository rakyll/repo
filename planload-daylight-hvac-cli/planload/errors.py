"""Custom exceptions for the planload CLI package."""


class PlanLoadError(Exception):
    """Base exception for planload errors."""

    def __init__(self, message: str, exit_code: int = 1) -> None:
        super().__init__(message)
        self.exit_code = exit_code


class ParseError(PlanLoadError):
    """Raised when input JSON cannot be read or decoded."""


class ValidationError(PlanLoadError):
    """Raised when the floorplan specification fails schema or value validation."""
