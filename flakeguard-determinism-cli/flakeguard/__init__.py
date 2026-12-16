"""FlakeGuard: stdlib-only AST scanner for Python test flakiness hazards."""

from flakeguard.models import Finding, ScanResult
from flakeguard.scanner import scan_file, scan_paths, scan_source

__version__ = "0.1.0"

__all__ = [
    "Finding",
    "ScanResult",
    "__version__",
    "scan_file",
    "scan_paths",
    "scan_source",
]
