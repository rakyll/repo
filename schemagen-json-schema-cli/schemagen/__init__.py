"""schemagen: Infer JSON Schema (Draft 2020-12) from JSON, JSONL, and CSV samples."""

from schemagen.infer import (
    DRAFT_2020_12,
    InferenceOptions,
    InferenceResult,
    infer_schema,
    load_samples,
)

__all__ = [
    "DRAFT_2020_12",
    "InferenceOptions",
    "InferenceResult",
    "infer_schema",
    "load_samples",
]

__version__ = "0.1.0"
