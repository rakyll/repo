"""Markdown parser for extracting code fences, CLI flags, and inline symbol references."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_FENCE_OPEN_RE = re.compile(r"^\s*(`{3,}|~{3,})\s*([A-Za-z0-9_+-]*)(?:\s.*)?$")
_INLINE_CODE_RE = re.compile(r"(?<!\\)`([^`\n]+)`")
_FLAG_RE = re.compile(r"(?<![A-Za-z0-9_-])(--[A-Za-z][A-Za-z0-9_-]*)")


@dataclass
class CodeFence:
    """A fenced code block in a Markdown document."""

    language: str
    content: str
    start_line: int  # 1-based line of opening fence
    content_start_line: int  # 1-based line of first code line


@dataclass
class LineOccurrence:
    """A token (flag or inline code) found on a specific 1-based line."""

    value: str
    line: int


@dataclass
class ParsedMarkdown:
    """Structured elements extracted from a Markdown file."""

    fences: list[CodeFence] = field(default_factory=list)
    flags: list[LineOccurrence] = field(default_factory=list)
    inline_codes: list[LineOccurrence] = field(default_factory=list)


_CLI_FENCE_LANGS = frozenset({"", "bash", "sh", "shell", "zsh", "console", "cli", "text"})


def parse_markdown(text: str) -> ParsedMarkdown:
    """Parse *text* into code fences, documented CLI flags, and inline code spans."""
    result = ParsedMarkdown()
    lines = text.splitlines()

    in_fence = False
    fence_char = ""
    fence_len = 0
    fence_lang = ""
    fence_start_line = 0
    fence_lines: list[str] = []

    for idx, line in enumerate(lines, start=1):
        if not in_fence:
            m = _FENCE_OPEN_RE.match(line)
            if m:
                in_fence = True
                fence_marker = m.group(1)
                fence_char = fence_marker[0]
                fence_len = len(fence_marker)
                fence_lang = m.group(2).lower()
                fence_start_line = idx
                fence_lines = []
                continue

            # Prose / inline line
            for inline_m in _INLINE_CODE_RE.finditer(line):
                span = inline_m.group(1).strip()
                if span:
                    result.inline_codes.append(LineOccurrence(value=span, line=idx))

            for flag_m in _FLAG_RE.finditer(line):
                result.flags.append(LineOccurrence(value=flag_m.group(1), line=idx))
        else:
            stripped = line.strip()
            if (
                len(stripped) >= fence_len
                and set(stripped) == {fence_char}
            ):
                content = "\n".join(fence_lines)
                result.fences.append(
                    CodeFence(
                        language=fence_lang,
                        content=content,
                        start_line=fence_start_line,
                        content_start_line=fence_start_line + 1,
                    )
                )
                if fence_lang in _CLI_FENCE_LANGS:
                    for offset, fline in enumerate(fence_lines):
                        for flag_m in _FLAG_RE.finditer(fline):
                            result.flags.append(
                                LineOccurrence(
                                    value=flag_m.group(1),
                                    line=fence_start_line + 1 + offset,
                                )
                            )
                in_fence = False
                fence_lines = []
            else:
                fence_lines.append(line)

    # Handle unclosed fence at EOF gracefully
    if in_fence:
        content = "\n".join(fence_lines)
        result.fences.append(
            CodeFence(
                language=fence_lang,
                content=content,
                start_line=fence_start_line,
                content_start_line=fence_start_line + 1,
            )
        )
        if fence_lang in _CLI_FENCE_LANGS:
            for offset, fline in enumerate(fence_lines):
                for flag_m in _FLAG_RE.finditer(fline):
                    result.flags.append(
                        LineOccurrence(
                            value=flag_m.group(1),
                            line=fence_start_line + 1 + offset,
                        )
                    )

    return result
