"""Text and JSON formatters for testgap audit reports."""

from __future__ import annotations

import json
from typing import Any

from testgap.scanner import AuditReport


def build_json_payload(
    report: AuditReport, min_coverage: float | None = None
) -> dict[str, Any]:
    """Convert an AuditReport into a JSON-serializable dictionary."""
    cov = report.coverage_percent
    passed = True if min_coverage is None else cov >= min_coverage

    return {
        "summary": {
            "total_modules": report.total_modules,
            "tested_modules": report.tested_modules_count,
            "zero_test_modules_count": len(report.zero_test_modules),
            "test_files_scanned": report.test_files_scanned,
            "total_symbols": report.total_symbols,
            "tested_symbols": report.tested_symbols_count,
            "untested_symbols": report.untested_symbols_count,
            "coverage_percent": cov,
            "min_coverage": min_coverage,
            "passed": passed,
        },
        "zero_test_modules": [
            {"module": m.module, "path": m.path, "total_symbols": m.total_symbols}
            for m in report.zero_test_modules
        ],
        "modules": [
            {
                "module": m.module,
                "path": m.path,
                "zero_tests": m.zero_tests,
                "test_files": m.test_files,
                "total_symbols": m.total_symbols,
                "tested_symbols_count": len(m.tested_symbols),
                "untested_symbols_count": len(m.untested_symbols),
                "coverage_percent": m.coverage_percent,
                "tested_symbols": [
                    {"name": s.name, "kind": s.kind, "lineno": s.lineno}
                    for s in m.tested_symbols
                ],
                "untested_symbols": [
                    {"name": s.name, "kind": s.kind, "lineno": s.lineno}
                    for s in m.untested_symbols
                ],
            }
            for m in report.modules
        ],
        "warnings": report.warnings,
    }


def format_json(report: AuditReport, min_coverage: float | None = None) -> str:
    """Format an AuditReport as pretty-printed JSON."""
    payload = build_json_payload(report, min_coverage=min_coverage)
    return json.dumps(payload, indent=2)


def format_text(
    report: AuditReport,
    min_coverage: float | None = None,
    verbose: bool = False,
) -> str:
    """Format an AuditReport as a human-readable text report."""
    lines: list[str] = []
    cov = report.coverage_percent

    lines.append("TestGap Audit Report")
    lines.append("====================")
    lines.append(
        f"Modules: {report.total_modules} total, "
        f"{report.tested_modules_count} tested, "
        f"{len(report.zero_test_modules)} with 0 tests "
        f"(test files scanned: {report.test_files_scanned})"
    )
    lines.append(
        f"Public symbols: {report.tested_symbols_count}/{report.total_symbols} "
        f"covered ({cov:.2f}%), {report.untested_symbols_count} untested"
    )

    if min_coverage is not None:
        status = "PASS" if cov >= min_coverage else "FAIL"
        lines.append(
            f"Coverage threshold: {status} ({cov:.2f}% vs min {min_coverage:.2f}%)"
        )

    zero_mods = report.zero_test_modules
    if zero_mods:
        lines.append("")
        lines.append("0-Test Modules:")
        for m in zero_mods:
            lines.append(
                f"  - {m.module} ({m.path}) [{m.total_symbols} public symbols]"
            )

    modules_with_gaps = [m for m in report.modules if m.untested_symbols]
    if modules_with_gaps:
        lines.append("")
        lines.append("Untested Public Symbols:")
        for m in modules_with_gaps:
            lines.append(
                f"  {m.module} ({m.path}) "
                f"[{len(m.tested_symbols)}/{m.total_symbols} covered]:"
            )
            for sym in m.untested_symbols:
                lines.append(f"    - {sym.kind} {sym.name} (line {sym.lineno})")
    elif report.total_modules > 0:
        lines.append("")
        lines.append("All discovered public symbols are covered by tests.")

    if verbose and report.modules:
        lines.append("")
        lines.append("Module Breakdown:")
        for m in report.modules:
            tests_str = ", ".join(m.test_files) if m.test_files else "NONE"
            lines.append(
                f"  - {m.module}: {len(m.tested_symbols)}/{m.total_symbols} "
                f"({m.coverage_percent:.2f}%) | tests: {tests_str}"
            )

    if report.warnings:
        lines.append("")
        lines.append("Warnings:")
        for w in report.warnings:
            lines.append(f"  ! {w}")

    return "\n".join(lines)
