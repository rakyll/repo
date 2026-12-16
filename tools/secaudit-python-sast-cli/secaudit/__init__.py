"""SecAudit: stdlib-only Python 3 AST static security analyzer."""

from secaudit.scanner import Finding, Severity, scan_file, scan_path, scan_source

__all__ = [
    "Finding",
    "Severity",
    "__version__",
    "scan_file",
    "scan_path",
    "scan_source",
]

__version__ = "0.1.0"
