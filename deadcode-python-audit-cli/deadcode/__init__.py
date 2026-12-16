"""DeadCode Python Audit CLI package."""

from deadcode.scanner import Finding, scan_paths

__all__ = ["Finding", "scan_paths", "__version__"]
__version__ = "0.1.0"
