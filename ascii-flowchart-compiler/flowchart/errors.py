"""Custom exceptions for the ASCII Flowchart Compiler."""


class FlowchartError(Exception):
    """Base exception for flowchart compilation errors."""


class ParseError(FlowchartError):
    """Raised when input JSON or text specification cannot be parsed."""


class ValidationError(FlowchartError):
    """Raised when a parsed graph specification fails semantic validation."""
