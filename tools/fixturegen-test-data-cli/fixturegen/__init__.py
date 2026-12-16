"""FixtureGen: deterministic test fixture generator from JSON Schema (Draft 2020-12)."""

from .formatters import format_fixtures
from .generator import SchemaError, generate_fixtures, generate_value

__all__ = [
    "__version__",
    "SchemaError",
    "format_fixtures",
    "generate_fixtures",
    "generate_value",
]

__version__ = "0.1.0"
