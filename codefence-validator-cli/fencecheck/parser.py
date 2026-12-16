"""Markdown fenced code block parser with accurate line tracking."""

from __future__ import annotations

from dataclasses import dataclass
import re

_OPEN_FENCE_RE = re.compile(r"^( {0,3})(`{3,}|~{3,})(.*)$")


@dataclass(frozen=True)
class CodeBlock:
    """Represents a fenced code block extracted from a Markdown file."""

    file: str
    lang: str
    info: str
    code: str
    start_line: int
    content_start_line: int
    end_line: int


def _strip_indent(line: str, indent: int) -> str:
    """Strip up to `indent` leading spaces from a content line."""
    if indent <= 0:
        return line
    removed = 0
    while removed < indent and removed < len(line) and line[removed] == " ":
        removed += 1
    return line[removed:]


def parse_fenced_blocks(text: str, file_path: str = "<input>") -> list[CodeBlock]:
    """Extract fenced code blocks from Markdown text.

    Tracks 1-based line numbers for the opening fence (`start_line`),
    first content line (`content_start_line`), and closing fence (`end_line`).
    """
    lines = text.splitlines()
    blocks: list[CodeBlock] = []

    in_block = False
    fence_char = ""
    fence_len = 0
    fence_indent = 0
    info_str = ""
    lang = ""
    start_line = 0
    content_lines: list[str] = []

    for idx, raw_line in enumerate(lines, start=1):
        if not in_block:
            match = _OPEN_FENCE_RE.match(raw_line)
            if not match:
                continue
            indent_str, fence, rest = match.groups()
            # CommonMark: backtick info strings cannot contain backticks.
            if fence[0] == "`" and "`" in rest:
                continue

            in_block = True
            fence_char = fence[0]
            fence_len = len(fence)
            fence_indent = len(indent_str)
            info_str = rest.strip()
            lang = info_str.split()[0].lower() if info_str else ""
            start_line = idx
            content_lines = []
        else:
            # Check for closing fence: up to 3 leading spaces, same char, >= fence_len, only whitespace after.
            stripped_leading = raw_line.lstrip(" ")
            leading_spaces = len(raw_line) - len(stripped_leading)
            if leading_spaces <= 3 and stripped_leading:
                stripped_trailing = stripped_leading.rstrip(" \t")
                if (
                    len(stripped_trailing) >= fence_len
                    and set(stripped_trailing) == {fence_char}
                ):
                    blocks.append(
                        CodeBlock(
                            file=file_path,
                            lang=lang,
                            info=info_str,
                            code="\n".join(content_lines),
                            start_line=start_line,
                            content_start_line=start_line + 1,
                            end_line=idx,
                        )
                    )
                    in_block = False
                    fence_char = ""
                    fence_len = 0
                    fence_indent = 0
                    info_str = ""
                    lang = ""
                    start_line = 0
                    content_lines = []
                    continue

            content_lines.append(_strip_indent(raw_line, fence_indent))

    # Unclosed fence at EOF: CommonMark treats it as extending to EOF.
    if in_block:
        blocks.append(
            CodeBlock(
                file=file_path,
                lang=lang,
                info=info_str,
                code="\n".join(content_lines),
                start_line=start_line,
                content_start_line=start_line + 1,
                end_line=len(lines),
            )
        )

    return blocks
