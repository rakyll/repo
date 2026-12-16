"""Apply-safe diff chunking under a byte/KiB budget."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List

from patchsplit.parser import FileDiff


@dataclass
class DiffChunk:
    """An ordered, apply-safe chunk of unified diff content."""

    index: int
    content: str
    size_bytes: int
    files: List[str]
    hunk_count: int
    oversized: bool = False


def chunk_diffs(diffs: List[FileDiff], max_kb: float = 512.0) -> List[DiffChunk]:
    """Split and pack FileDiffs into ordered chunks under `max_kb` KiB."""
    if max_kb <= 0:
        raise ValueError("max_kb must be greater than 0")

    max_bytes = int(max_kb * 1024)
    if max_bytes <= 0:
        raise ValueError("max_kb * 1024 must be at least 1 byte")

    chunks: List[DiffChunk] = []
    current_parts: List[str] = []
    current_bytes = 0
    current_files: List[str] = []
    current_hunks = 0
    current_oversized = False

    def add_file_name(name: str) -> None:
        if name not in current_files:
            current_files.append(name)

    def flush() -> None:
        nonlocal current_parts, current_bytes, current_files, current_hunks, current_oversized
        if not current_parts:
            return
        content = "".join(current_parts)
        chunks.append(
            DiffChunk(
                index=len(chunks) + 1,
                content=content,
                size_bytes=len(content.encode("utf-8")),
                files=list(current_files),
                hunk_count=current_hunks,
                oversized=current_oversized,
            )
        )
        current_parts = []
        current_bytes = 0
        current_files = []
        current_hunks = 0
        current_oversized = False

    for fd in diffs:
        rendered_full = fd.render()
        full_bytes = len(rendered_full.encode("utf-8"))

        if full_bytes <= max_bytes:
            if current_parts and current_bytes + full_bytes > max_bytes:
                flush()
            current_parts.append(rendered_full)
            current_bytes += full_bytes
            add_file_name(fd.display_path)
            current_hunks += len(fd.hunks)
            continue

        # Indivisible diff (binary, mode-only, or single huge hunk)
        if len(fd.hunks) <= 1:
            if current_parts:
                flush()
            current_parts.append(rendered_full)
            current_bytes += full_bytes
            add_file_name(fd.display_path)
            current_hunks += len(fd.hunks)
            current_oversized = True
            flush()
            continue

        # Split multi-hunk file diff along hunk boundaries
        is_first_for_file = True
        cumulative_delta = 0
        pending_parts: List[str] = []
        pending_bytes = 0
        pending_hunks = 0

        for idx, hunk in enumerate(fd.hunks):
            is_last_hunk = idx == len(fd.hunks) - 1
            extra_trailing = "".join(fd.trailing_lines) if is_last_hunk else ""
            old_start_adj = hunk.old_start + cumulative_delta
            hunk_text = hunk.render(old_start_override=old_start_adj) + extra_trailing
            hunk_bytes = len(hunk_text.encode("utf-8"))

            if not pending_parts:
                hdr_lines = (
                    fd.header_lines
                    if is_first_for_file
                    else fd.continuation_header_lines()
                )
                hdr_text = "".join(hdr_lines)
                hdr_bytes = len(hdr_text.encode("utf-8"))

                if current_parts and current_bytes + hdr_bytes + hunk_bytes > max_bytes:
                    flush()

                if current_bytes + hdr_bytes + hunk_bytes <= max_bytes:
                    pending_parts = [hdr_text, hunk_text]
                    pending_bytes = hdr_bytes + hunk_bytes
                    pending_hunks = 1
                else:
                    if current_parts:
                        flush()
                    current_parts.append(hdr_text + hunk_text)
                    current_bytes += hdr_bytes + hunk_bytes
                    add_file_name(fd.display_path)
                    current_hunks += 1
                    current_oversized = True
                    flush()
                    is_first_for_file = False
            else:
                if current_bytes + pending_bytes + hunk_bytes <= max_bytes:
                    pending_parts.append(hunk_text)
                    pending_bytes += hunk_bytes
                    pending_hunks += 1
                else:
                    current_parts.append("".join(pending_parts))
                    current_bytes += pending_bytes
                    add_file_name(fd.display_path)
                    current_hunks += pending_hunks
                    flush()
                    is_first_for_file = False
                    pending_parts = []
                    pending_bytes = 0
                    pending_hunks = 0

                    hdr_text = "".join(fd.continuation_header_lines())
                    hdr_bytes = len(hdr_text.encode("utf-8"))
                    if hdr_bytes + hunk_bytes <= max_bytes:
                        pending_parts = [hdr_text, hunk_text]
                        pending_bytes = hdr_bytes + hunk_bytes
                        pending_hunks = 1
                    else:
                        current_parts.append(hdr_text + hunk_text)
                        current_bytes += hdr_bytes + hunk_bytes
                        add_file_name(fd.display_path)
                        current_hunks += 1
                        current_oversized = True
                        flush()

            cumulative_delta += hunk.line_delta

        if pending_parts:
            current_parts.append("".join(pending_parts))
            current_bytes += pending_bytes
            add_file_name(fd.display_path)
            current_hunks += pending_hunks

    flush()
    return chunks
