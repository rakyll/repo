"""apidiff: Stdlib-only Python public API compatibility checker."""

__version__ = "0.1.0"

from apidiff.diff import compare_packages
from apidiff.extractor import extract_package_from_dir, extract_module_from_source
from apidiff.model import ApiChange, DiffReport, ModuleAPI, PackageAPI, ParamInfo, SignatureInfo, SymbolInfo

__all__ = [
    "__version__",
    "ApiChange",
    "DiffReport",
    "ModuleAPI",
    "PackageAPI",
    "ParamInfo",
    "SignatureInfo",
    "SymbolInfo",
    "compare_packages",
    "extract_module_from_source",
    "extract_package_from_dir",
]
