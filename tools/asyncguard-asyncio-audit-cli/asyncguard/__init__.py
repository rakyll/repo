"""AsyncGuard: Static AST-based asyncio bug auditor for Python packages."""

from asyncguard.cli import main
from asyncguard.reporter import format_report
from asyncguard.scanner import Finding, ScanResult, scan_path, scan_paths, scan_source

__all__ = [
    "Finding",
    "ScanResult",
    "format_report",
    "main",
    "scan_path",
    "scan_paths",
    "scan_source",
]

__version__ = "0.1.0"
