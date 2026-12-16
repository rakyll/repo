"""DataMask PII Redactor CLI package."""

__version__ = "0.1.0"

from .detector import PII_TYPES, detect_pii
from .masker import Masker, Rule, parse_rule

__all__ = [
    "PII_TYPES",
    "Masker",
    "Rule",
    "__version__",
    "detect_pii",
    "parse_rule",
]
