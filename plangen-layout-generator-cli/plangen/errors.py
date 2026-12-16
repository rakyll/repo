"""Custom exception types for plangen."""


class PlangenError(Exception):
    """Base exception for plangen errors."""

    exit_code: int = 1


class SpecValidationError(PlangenError):
    """Raised when the input room-program specification is invalid."""

    exit_code: int = 1


class InfeasibleLayoutError(PlangenError):
    """Raised when no valid layout can fit within the given footprint."""

    exit_code: int = 1


class StrictComplianceError(PlangenError):
    """Raised in --strict mode when the generated layout has constraint violations."""

    exit_code: int = 2
