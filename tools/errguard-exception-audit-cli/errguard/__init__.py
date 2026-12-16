"""ErrGuard: stdlib AST-based Python exception-handling anti-pattern auditor."""

__version__ = "0.1.0"

from errguard.scanner import Finding, scan_file, scan_paths, scan_source

__all__ = ["Finding", "scan_file", "scan_paths", "scan_source", "__version__"]
