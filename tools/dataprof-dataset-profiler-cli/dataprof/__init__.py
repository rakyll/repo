"""DataProf: stdlib-only dataset profiler for CSV, JSON, and JSONL files."""

from dataprof.profiler import profile_dataset
from dataprof.loader import load_dataset
from dataprof.formatter import format_report

__all__ = ["profile_dataset", "load_dataset", "format_report"]
__version__ = "0.1.0"
