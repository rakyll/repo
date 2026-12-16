#!/usr/bin/env python3
"""applycheck: Stdlib-only CLI to dry-run unified .patch / git diff files.

Checks a target repository tree for new-file/index collisions, missing target
files, and hunk context/line mismatches before running `git apply`.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import json
from pathlib import Path
import re
import sys
from typing import Iterable, TextIO

HUNK_HEADER_RE = re.compile(
    r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(?: (.*))?$"
)
DIFF_GIT_RE = re.compile(r'^diff --git (?:"([^"]+)"|(\S+)) (?:"([^"]+)"|(\S+))$')


@dataclass
class Hunk:
    old_start: int
    old_count: int
    new_start: int
    new_count: int
    header_context: str = ""
    old_lines: list[str] = field(default_factory=list)
    new_lines: list[str] = field(default_factory=list)


@dataclass
class FilePatch:
    old_path: str | None = None
    new_path: str | None = None
    is_new_file: bool = False
    is_deleted_file: bool = False
    is_rename: bool = False
    rename_from: str | None = None
    rename_to: str | None = None
    hunks: list[Hunk] = field(default_factory=list)

    @property
    def operation(self) -> str:
        if self.is_rename:
            return "rename"
        if self.is_new_file or self.old_path is None:
            return "add"
        if self.is_deleted_file or self.new_path is None:
            return "delete"
        return "modify"

    @property
    def display_path(self) -> str:
        if self.is_rename:
            return self.rename_to or self.new_path or self.rename_from or ""
        return self.new_path or self.old_path or ""


@dataclass
class Issue:
    type: str  # collision | missing_target | hunk_mismatch | invalid_path
    message: str
    path: str | None = None
    hunk_line: int | None = None


@dataclass
class FileResult:
    path: str
    old_path: str | None
    new_path: str | None
    operation: str
    applicable: bool
    status: str  # applicable | collision | missing_target | hunk_mismatch | invalid_path
    collision_paths: list[str] = field(default_factory=list)
    failing_hunk_lines: list[int] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)


class PatchParseError(ValueError):
    """Raised when a patch file cannot be parsed."""


def _unquote_git_path(raw: str) -> str:
    raw = raw.strip()
    if raw.startswith('"') and raw.endswith('"') and len(raw) >= 2:
        inner = raw[1:-1]
        return bytes(inner, "utf-8").decode("unicode_escape")
    return raw


def _strip_diff_prefix(raw: str) -> str | None:
    raw = _unquote_git_path(raw)
    if raw == "/dev/null":
        return None
    if raw.startswith("a/") or raw.startswith("b/"):
        return raw[2:]
    return raw


def _parse_header_path(line: str, prefix: str) -> str | None:
    rest = line[len(prefix) :].rstrip("\r\n")
    # Unified diffs may include a timestamp after a tab character.
    if "\t" in rest:
        rest = rest.split("\t", 1)[0]
    return _strip_diff_prefix(rest)


def parse_patch(text: str) -> list[FilePatch]:
    """Parse unified diff / git diff text into a list of FilePatch objects."""
    lines = text.splitlines()
    patches: list[FilePatch] = []
    current: FilePatch | None = None
    current_hunk: Hunk | None = None
    old_remaining = 0
    new_remaining = 0

    def finish_hunk() -> None:
        nonlocal current_hunk, old_remaining, new_remaining
        if current_hunk is not None and current is not None:
            current.hunks.append(current_hunk)
        current_hunk = None
        old_remaining = 0
        new_remaining = 0

    def finish_file() -> None:
        nonlocal current
        finish_hunk()
        if current is not None:
            patches.append(current)
            current = None

    i = 0
    while i < len(lines):
        line = lines[i]

        # If currently inside a hunk and expecting more hunk lines:
        if current_hunk is not None and (old_remaining > 0 or new_remaining > 0):
            if line == r"\ No newline at end of file":
                i += 1
                continue
            if line.startswith(" "):
                content = line[1:]
                current_hunk.old_lines.append(content)
                current_hunk.new_lines.append(content)
                old_remaining -= 1
                new_remaining -= 1
                i += 1
                continue
            if line == "":
                # Some editors strip trailing space on empty context lines.
                current_hunk.old_lines.append("")
                current_hunk.new_lines.append("")
                old_remaining -= 1
                new_remaining -= 1
                i += 1
                continue
            if line.startswith("-"):
                current_hunk.old_lines.append(line[1:])
                old_remaining -= 1
                i += 1
                continue
            if line.startswith("+"):
                current_hunk.new_lines.append(line[1:])
                new_remaining -= 1
                i += 1
                continue
            raise PatchParseError(
                f"Malformed hunk at line {i + 1}: unexpected line {line!r}"
            )

        if line == r"\ No newline at end of file":
            i += 1
            continue

        git_match = DIFF_GIT_RE.match(line)
        if git_match:
            finish_file()
            old_raw = git_match.group(1) or git_match.group(2)
            new_raw = git_match.group(3) or git_match.group(4)
            current = FilePatch(
                old_path=_strip_diff_prefix(old_raw),
                new_path=_strip_diff_prefix(new_raw),
            )
            i += 1
            continue

        if line.startswith("--- "):
            if current is None or (
                current.hunks
                or current.is_new_file
                or current.is_deleted_file
                or current.is_rename
            ):
                # Start a new FilePatch for plain unified diffs without `diff --git`.
                if current is None:
                    current = FilePatch()
                elif current.hunks:
                    finish_file()
                    current = FilePatch()
            finish_hunk()
            parsed_old = _parse_header_path(line, "--- ")
            current.old_path = parsed_old
            if parsed_old is None:
                current.is_new_file = True
            i += 1
            continue

        if line.startswith("+++ "):
            if current is None:
                current = FilePatch()
            finish_hunk()
            parsed_new = _parse_header_path(line, "+++ ")
            current.new_path = parsed_new
            if parsed_new is None:
                current.is_deleted_file = True
            i += 1
            continue

        if line.startswith("new file mode "):
            if current is None:
                current = FilePatch()
            current.is_new_file = True
            current.old_path = None
            i += 1
            continue

        if line.startswith("deleted file mode "):
            if current is None:
                current = FilePatch()
            current.is_deleted_file = True
            current.new_path = None
            i += 1
            continue

        if line.startswith("rename from "):
            if current is None:
                current = FilePatch()
            current.is_rename = True
            current.rename_from = _unquote_git_path(line[len("rename from ") :])
            current.old_path = current.rename_from
            i += 1
            continue

        if line.startswith("rename to "):
            if current is None:
                current = FilePatch()
            current.is_rename = True
            current.rename_to = _unquote_git_path(line[len("rename to ") :])
            current.new_path = current.rename_to
            i += 1
            continue

        hunk_match = HUNK_HEADER_RE.match(line)
        if hunk_match:
            if current is None:
                raise PatchParseError(
                    f"Hunk header at line {i + 1} without file header"
                )
            finish_hunk()
            old_start = int(hunk_match.group(1))
            old_count = int(hunk_match.group(2) or "1")
            new_start = int(hunk_match.group(3))
            new_count = int(hunk_match.group(4) or "1")
            header_context = hunk_match.group(5) or ""
            current_hunk = Hunk(
                old_start=old_start,
                old_count=old_count,
                new_start=new_start,
                new_count=new_count,
                header_context=header_context,
            )
            old_remaining = old_count
            new_remaining = new_count
            i += 1
            continue

        i += 1

    finish_file()
    if not patches:
        raise PatchParseError("No valid file diffs found in patch.")
    return patches


def _resolve_repo_path(repo_root: Path, rel_path: str) -> Path | None:
    if not rel_path:
        return None
    p = Path(rel_path)
    if p.is_absolute():
        return None
    resolved_root = repo_root.resolve()
    candidate = (resolved_root / p).resolve()
    try:
        candidate.relative_to(resolved_root)
    except ValueError:
        return None
    return candidate


def _check_hunks(target_file: Path, hunks: list[Hunk]) -> list[Issue]:
    issues: list[Issue] = []
    try:
        content = target_file.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return [
            Issue(
                type="missing_target",
                path=str(target_file),
                message=f"Unable to read target file: {exc}",
            )
        ]

    file_lines = content.splitlines()
    for hunk in hunks:
        if hunk.old_count == 0 and not hunk.old_lines:
            continue
        start_idx = max(hunk.old_start - 1, 0)
        end_idx = start_idx + len(hunk.old_lines)
        if end_idx > len(file_lines):
            issues.append(
                Issue(
                    type="hunk_mismatch",
                    hunk_line=hunk.old_start,
                    message=(
                        f"Hunk at line {hunk.old_start} exceeds file length "
                        f"({len(file_lines)} lines)"
                    ),
                )
            )
            continue

        actual_slice = file_lines[start_idx:end_idx]
        if actual_slice != hunk.old_lines:
            mismatch_offset = 0
            for idx, (expected, actual) in enumerate(
                zip(hunk.old_lines, actual_slice)
            ):
                if expected != actual:
                    mismatch_offset = idx
                    break
            issues.append(
                Issue(
                    type="hunk_mismatch",
                    hunk_line=hunk.old_start,
                    message=(
                        f"Hunk at line {hunk.old_start} context/line mismatch "
                        f"(first mismatch at line {hunk.old_start + mismatch_offset})"
                    ),
                )
            )
    return issues


def check_patch_against_repo(
    patches: list[FilePatch], repo_root: Path
) -> list[FileResult]:
    """Dry-run parsed FilePatch entries against repo_root."""
    results: list[FileResult] = []
    created_paths: set[str] = set()
    deleted_paths: set[str] = set()

    for fp in patches:
        op = fp.operation
        display = fp.display_path
        issues: list[Issue] = []
        collision_paths: list[str] = []
        failing_hunk_lines: list[int] = []

        if op == "add":
            rel = fp.new_path or ""
            resolved = _resolve_repo_path(repo_root, rel)
            if resolved is None:
                issues.append(
                    Issue(
                        type="invalid_path",
                        path=rel,
                        message=f"Invalid or unsafe target path: {rel!r}",
                    )
                )
            elif (resolved.exists() or resolved.is_symlink()) and rel not in deleted_paths:
                collision_paths.append(rel)
                issues.append(
                    Issue(
                        type="collision",
                        path=rel,
                        message=f"New-file/index collision: {rel} already exists",
                    )
                )
            elif rel in created_paths:
                collision_paths.append(rel)
                issues.append(
                    Issue(
                        type="collision",
                        path=rel,
                        message=f"New-file/index collision: {rel} created multiple times in patch",
                    )
                )
            else:
                created_paths.add(rel)

        elif op == "delete":
            rel = fp.old_path or ""
            resolved = _resolve_repo_path(repo_root, rel)
            if resolved is None:
                issues.append(
                    Issue(
                        type="invalid_path",
                        path=rel,
                        message=f"Invalid or unsafe target path: {rel!r}",
                    )
                )
            elif not resolved.is_file() or rel in deleted_paths:
                issues.append(
                    Issue(
                        type="missing_target",
                        path=rel,
                        message=f"Missing target file for deletion: {rel}",
                    )
                )
            else:
                hunk_issues = _check_hunks(resolved, fp.hunks)
                for hi in hunk_issues:
                    hi.path = rel
                    if hi.hunk_line is not None:
                        failing_hunk_lines.append(hi.hunk_line)
                issues.extend(hunk_issues)
                if not issues:
                    deleted_paths.add(rel)

        elif op == "rename":
            src_rel = fp.rename_from or fp.old_path or ""
            dst_rel = fp.rename_to or fp.new_path or ""
            src_resolved = _resolve_repo_path(repo_root, src_rel)
            dst_resolved = _resolve_repo_path(repo_root, dst_rel)

            if src_resolved is None:
                issues.append(
                    Issue(
                        type="invalid_path",
                        path=src_rel,
                        message=f"Invalid or unsafe source path: {src_rel!r}",
                    )
                )
            elif not src_resolved.is_file() or src_rel in deleted_paths:
                issues.append(
                    Issue(
                        type="missing_target",
                        path=src_rel,
                        message=f"Missing rename source file: {src_rel}",
                    )
                )

            if dst_resolved is None:
                issues.append(
                    Issue(
                        type="invalid_path",
                        path=dst_rel,
                        message=f"Invalid or unsafe destination path: {dst_rel!r}",
                    )
                )
            elif (
                dst_rel != src_rel
                and (dst_resolved.exists() or dst_resolved.is_symlink() or dst_rel in created_paths)
                and dst_rel not in deleted_paths
            ):
                collision_paths.append(dst_rel)
                issues.append(
                    Issue(
                        type="collision",
                        path=dst_rel,
                        message=f"Rename destination collision: {dst_rel} already exists",
                    )
                )

            if src_resolved is not None and src_resolved.is_file() and fp.hunks:
                hunk_issues = _check_hunks(src_resolved, fp.hunks)
                for hi in hunk_issues:
                    hi.path = src_rel
                    if hi.hunk_line is not None:
                        failing_hunk_lines.append(hi.hunk_line)
                issues.extend(hunk_issues)

            if not issues:
                deleted_paths.add(src_rel)
                created_paths.add(dst_rel)

        else:  # modify
            rel = fp.new_path or fp.old_path or ""
            resolved = _resolve_repo_path(repo_root, rel)
            if resolved is None:
                issues.append(
                    Issue(
                        type="invalid_path",
                        path=rel,
                        message=f"Invalid or unsafe target path: {rel!r}",
                    )
                )
            elif not resolved.is_file() or rel in deleted_paths:
                issues.append(
                    Issue(
                        type="missing_target",
                        path=rel,
                        message=f"Missing target file for modification: {rel}",
                    )
                )
            else:
                hunk_issues = _check_hunks(resolved, fp.hunks)
                for hi in hunk_issues:
                    hi.path = rel
                    if hi.hunk_line is not None:
                        failing_hunk_lines.append(hi.hunk_line)
                issues.extend(hunk_issues)

        if not issues:
            status = "applicable"
        elif any(i.type == "collision" for i in issues):
            status = "collision"
        elif any(i.type == "missing_target" for i in issues):
            status = "missing_target"
        elif any(i.type == "hunk_mismatch" for i in issues):
            status = "hunk_mismatch"
        else:
            status = issues[0].type

        results.append(
            FileResult(
                path=display,
                old_path=fp.old_path,
                new_path=fp.new_path,
                operation=op,
                applicable=not issues,
                status=status,
                collision_paths=collision_paths,
                failing_hunk_lines=failing_hunk_lines,
                issues=issues,
            )
        )

    return results


def build_report(
    repo_root: Path, patch_label: str, results: list[FileResult]
) -> dict:
    all_collisions: list[str] = []
    for r in results:
        for cp in r.collision_paths:
            if cp not in all_collisions:
                all_collisions.append(cp)

    applicable = all(r.applicable for r in results)
    return {
        "repo": str(repo_root),
        "patch": patch_label,
        "applicable": applicable,
        "summary": {
            "total_files": len(results),
            "applicable_files": sum(1 for r in results if r.applicable),
            "failing_files": sum(1 for r in results if not r.applicable),
            "collisions": sum(
                1 for r in results for i in r.issues if i.type == "collision"
            ),
            "missing_targets": sum(
                1 for r in results for i in r.issues if i.type == "missing_target"
            ),
            "hunk_mismatches": sum(
                1 for r in results for i in r.issues if i.type == "hunk_mismatch"
            ),
        },
        "collision_paths": all_collisions,
        "files": [
            {
                "path": r.path,
                "old_path": r.old_path,
                "new_path": r.new_path,
                "operation": r.operation,
                "applicable": r.applicable,
                "status": r.status,
                "collision_paths": r.collision_paths,
                "failing_hunk_lines": r.failing_hunk_lines,
                "issues": [
                    {
                        "type": i.type,
                        "path": i.path,
                        "hunk_line": i.hunk_line,
                        "message": i.message,
                    }
                    for i in r.issues
                ],
            }
            for r in results
        ],
    }


def format_text_report(report: dict) -> str:
    lines = [
        f"applycheck: repo={report['repo']} patch={report['patch']}",
        f"result: {'APPLICABLE' if report['applicable'] else 'FAILED'} "
        f"({report['summary']['applicable_files']}/{report['summary']['total_files']} files applicable)",
    ]
    if report["collision_paths"]:
        lines.append(
            f"collision_paths: {', '.join(report['collision_paths'])}"
        )
    for f in report["files"]:
        tag = "OK" if f["applicable"] else f["status"].upper()
        detail = f"[{tag}] {f['operation']}: {f['path']}"
        if f["failing_hunk_lines"]:
            hunk_str = ", ".join(str(n) for n in f["failing_hunk_lines"])
            detail += f" (failing hunk lines: {hunk_str})"
        lines.append(f"  {detail}")
        for issue in f["issues"]:
            lines.append(f"    - {issue['message']}")
    return "\n".join(lines)


def _emit_error(
    message: str,
    fmt: str,
    repo: str,
    patch_label: str,
    out: TextIO,
    err: TextIO,
) -> int:
    if fmt == "json":
        payload = {
            "repo": repo,
            "patch": patch_label,
            "applicable": False,
            "error": message,
            "collision_paths": [],
            "files": [],
        }
        out.write(json.dumps(payload, indent=2) + "\n")
    else:
        err.write(f"applycheck error: {message}\n")
    return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="applycheck",
        description=(
            "Dry-run unified .patch / git diff files against a repository tree "
            "to detect new-file collisions, missing targets, and hunk mismatches."
        ),
    )
    parser.add_argument(
        "patch",
        help="Path to unified .patch / git diff file, or '-' to read from stdin.",
    )
    parser.add_argument(
        "--repo",
        default=".",
        help="Target repository root directory (default: '.').",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format: 'text' or 'json' (default: 'text').",
    )
    return parser


def main(
    argv: Iterable[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
    stdin: TextIO | None = None,
) -> int:
    out = stdout if stdout is not None else sys.stdout
    err = stderr if stderr is not None else sys.stderr
    in_stream = stdin if stdin is not None else sys.stdin

    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    repo_root = Path(args.repo)
    if not repo_root.is_dir():
        return _emit_error(
            f"Repository path does not exist or is not a directory: {args.repo}",
            args.format,
            str(repo_root),
            args.patch,
            out,
            err,
        )

    if args.patch == "-":
        patch_text = in_stream.read()
        patch_label = "<stdin>"
    else:
        patch_path = Path(args.patch)
        if not patch_path.is_file():
            return _emit_error(
                f"Patch file not found: {args.patch}",
                args.format,
                str(repo_root),
                args.patch,
                out,
                err,
            )
        try:
            patch_text = patch_path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            return _emit_error(
                f"Failed to read patch file {args.patch}: {exc}",
                args.format,
                str(repo_root),
                args.patch,
                out,
                err,
            )
        patch_label = str(patch_path)

    try:
        patches = parse_patch(patch_text)
    except PatchParseError as exc:
        return _emit_error(
            str(exc),
            args.format,
            str(repo_root),
            patch_label,
            out,
            err,
        )

    results = check_patch_against_repo(patches, repo_root)
    report = build_report(repo_root, patch_label, results)

    if args.format == "json":
        out.write(json.dumps(report, indent=2) + "\n")
    else:
        out.write(format_text_report(report) + "\n")

    return 0 if report["applicable"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
