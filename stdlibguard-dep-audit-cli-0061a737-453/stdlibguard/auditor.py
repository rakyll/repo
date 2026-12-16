"""Dependency and stdlib-compliance auditor."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from .manifests import (
    DeclaredDependency,
    ManifestError,
    ManifestResult,
    candidate_import_names,
    normalize_package_name,
)
from .scanner import ImportRecord, ScanError, ScanResult


@dataclass(frozen=True)
class UndeclaredDependency:
    """An imported third-party module not declared in any manifest."""

    module: str
    normalized_name: str
    occurrences: list[ImportRecord]

    def to_dict(self) -> dict[str, object]:
        return {
            "module": self.module,
            "normalized_name": self.normalized_name,
            "occurrences": [
                {
                    "file": occ.file,
                    "line": occ.line,
                    "raw_module": occ.raw_module,
                }
                for occ in self.occurrences
            ],
        }


@dataclass
class AuditReport:
    """Complete audit report for stdlib compliance and dependency manifests."""

    strict_stdlib: bool
    files_scanned: list[str]
    manifest_files: list[str]
    stdlib_imports: list[ImportRecord] = field(default_factory=list)
    local_imports: list[ImportRecord] = field(default_factory=list)
    third_party_imports: list[ImportRecord] = field(default_factory=list)
    declared_dependencies: list[DeclaredDependency] = field(default_factory=list)
    undeclared_dependencies: list[UndeclaredDependency] = field(default_factory=list)
    unused_dependencies: list[DeclaredDependency] = field(default_factory=list)
    strict_stdlib_violations: list[ImportRecord] = field(default_factory=list)
    scan_errors: list[ScanError] = field(default_factory=list)
    manifest_errors: list[ManifestError] = field(default_factory=list)

    @property
    def has_errors(self) -> bool:
        return bool(self.scan_errors or self.manifest_errors)

    @property
    def compliant(self) -> bool:
        if self.has_errors:
            return False
        if self.undeclared_dependencies or self.unused_dependencies:
            return False
        if self.strict_stdlib and self.strict_stdlib_violations:
            return False
        return True

    @property
    def exit_code(self) -> int:
        return 0 if self.compliant else 1

    def to_dict(self) -> dict[str, object]:
        errors = [e.to_dict() for e in self.scan_errors] + [
            e.to_dict() for e in self.manifest_errors
        ]
        return {
            "schema_version": "1.0",
            "compliant": self.compliant,
            "strict_stdlib": self.strict_stdlib,
            "exit_code": self.exit_code,
            "summary": {
                "files_scanned": len(self.files_scanned),
                "total_imports": (
                    len(self.stdlib_imports)
                    + len(self.local_imports)
                    + len(self.third_party_imports)
                ),
                "stdlib_imports": len(self.stdlib_imports),
                "local_imports": len(self.local_imports),
                "third_party_imports": len(self.third_party_imports),
                "declared_dependencies": len(self.declared_dependencies),
                "undeclared_dependencies": len(self.undeclared_dependencies),
                "unused_dependencies": len(self.unused_dependencies),
                "strict_stdlib_violations": len(self.strict_stdlib_violations),
                "errors": len(errors),
            },
            "manifest_files": list(self.manifest_files),
            "third_party_imports": [imp.to_dict() for imp in self.third_party_imports],
            "undeclared_dependencies": [
                dep.to_dict() for dep in self.undeclared_dependencies
            ],
            "unused_dependencies": [dep.to_dict() for dep in self.unused_dependencies],
            "strict_stdlib_violations": [
                imp.to_dict() for imp in self.strict_stdlib_violations
            ],
            "errors": errors,
        }


def audit(
    scan_result: ScanResult,
    manifest_result: ManifestResult,
    strict_stdlib: bool = False,
) -> AuditReport:
    """Audit scanned imports against declared dependencies and stdlib policy."""
    stdlib_imports = [i for i in scan_result.imports if i.category == "stdlib"]
    local_imports = [i for i in scan_result.imports if i.category == "local"]
    third_party_imports = [
        i for i in scan_result.imports if i.category == "third_party"
    ]

    # Map normalized import name -> list of third-party ImportRecords
    imported_by_norm: dict[str, list[ImportRecord]] = defaultdict(list)
    for imp in third_party_imports:
        imported_by_norm[normalize_package_name(imp.module)].append(imp)

    # Track which normalized import names are covered by declared dependencies
    covered_import_names: set[str] = set()
    unused_dependencies: list[DeclaredDependency] = []

    for dep in manifest_result.dependencies:
        candidates = candidate_import_names(dep.name)
        if any(c in imported_by_norm for c in candidates):
            covered_import_names.update(candidates)
        else:
            unused_dependencies.append(dep)

    undeclared_dependencies: list[UndeclaredDependency] = []
    for norm_name in sorted(imported_by_norm):
        if norm_name not in covered_import_names:
            occs = imported_by_norm[norm_name]
            undeclared_dependencies.append(
                UndeclaredDependency(
                    module=occs[0].module,
                    normalized_name=norm_name,
                    occurrences=occs,
                )
            )

    strict_violations = list(third_party_imports) if strict_stdlib else []

    return AuditReport(
        strict_stdlib=strict_stdlib,
        files_scanned=list(scan_result.files_scanned),
        manifest_files=list(manifest_result.manifest_files),
        stdlib_imports=stdlib_imports,
        local_imports=local_imports,
        third_party_imports=third_party_imports,
        declared_dependencies=list(manifest_result.dependencies),
        undeclared_dependencies=undeclared_dependencies,
        unused_dependencies=unused_dependencies,
        strict_stdlib_violations=strict_violations,
        scan_errors=list(scan_result.errors),
        manifest_errors=list(manifest_result.errors),
    )


def format_text_report(report: AuditReport) -> str:
    """Render an AuditReport as human-readable text."""
    lines: list[str] = []
    status = "COMPLIANT" if report.compliant else "NON-COMPLIANT"
    mode = "strict-stdlib" if report.strict_stdlib else "manifest-audit"
    lines.append(f"StdlibGuard Audit ({mode}): {status}")
    lines.append(
        f"Files scanned: {len(report.files_scanned)} | "
        f"Manifests: {len(report.manifest_files)}"
    )
    lines.append(
        f"Imports: {len(report.stdlib_imports)} stdlib, "
        f"{len(report.local_imports)} local, "
        f"{len(report.third_party_imports)} third-party"
    )

    if report.scan_errors or report.manifest_errors:
        lines.append("")
        lines.append("Errors:")
        for err in report.scan_errors:
            loc = f":{err.line}" if err.line is not None else ""
            lines.append(f"  - [scan] {err.file}{loc}: {err.message}")
        for err in report.manifest_errors:
            loc = f":{err.line}" if err.line is not None else ""
            lines.append(f"  - [manifest] {err.file}{loc}: {err.message}")

    if report.strict_stdlib and report.strict_stdlib_violations:
        lines.append("")
        lines.append("Strict stdlib violations (third-party imports):")
        for imp in report.strict_stdlib_violations:
            lines.append(f"  - {imp.file}:{imp.line}: {imp.raw_module}")

    if report.undeclared_dependencies:
        lines.append("")
        lines.append("Undeclared third-party dependencies:")
        for dep in report.undeclared_dependencies:
            locs = ", ".join(f"{o.file}:{o.line}" for o in dep.occurrences)
            lines.append(f"  - {dep.module} ({locs})")

    if report.unused_dependencies:
        lines.append("")
        lines.append("Unused declared dependencies:")
        for dep in report.unused_dependencies:
            loc = f"{dep.source}:{dep.line}" if dep.line is not None else dep.source
            lines.append(f"  - {dep.name} (from {loc})")

    if report.compliant:
        lines.append("")
        lines.append("No issues found.")

    return "\n".join(lines)
