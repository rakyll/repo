"""datadiff: Stdlib-only CLI for diffing CSV and JSONL datasets by key column(s)."""

from datadiff.diff import DiffResult, SchemaDrift, RowChange, diff_datasets
from datadiff.parser import Dataset, DataFormatError, load_dataset

__all__ = [
    "Dataset",
    "DataFormatError",
    "DiffResult",
    "RowChange",
    "SchemaDrift",
    "diff_datasets",
    "load_dataset",
]
__version__ = "0.1.0"
