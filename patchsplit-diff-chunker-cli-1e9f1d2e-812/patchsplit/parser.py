"""Unified diff and git diff stream parser."""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import List, Optional, Tuple

_HUNK_HEADER_RE = re.compile(
    r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(.*)$"
)
_DIFF_GIT_RE = re.compile(r'^diff --git (?:"a/(.+?)"|a/(\S+)) (?:"b/(.+?)"|b/(\S+))\r?$')


def _strip_diff_prefix(raw_path: str, prefix: str) -> Optional[str]:
    """Normalize a diff header path by removing timestamp and a/ or b/ prefix."""
    path = raw_path.split("\t", 1)[0].strip()
    if path.startswith('"') and path.endswith('"') and len(path) >= 2:
        path = path[1:-1]
    if path == "/dev/null":
        return None
    if path.startswith(prefix):
        return path[len(prefix) :]
    return path


@dataclass
class Hunk:
    """A single unified diff hunk."""

    old_start: int
    old_count: int
    new_start: int
    new_count: int
    section_heading: str
    body_lines: List[str] = field(default_factory=list)

    @property
    def line_delta(self) -> int:
        """Net line count change introduced by this hunk."""
        return self.new_count - self.old_count

    def render(self, old_start_override: Optional[int] = None) -> str:
        """Render the hunk back to unified diff text."""
        old_s = self.old_start if old_start_override is None else old_start_override
        old_part = f"{old_s},{self.old_count}" if self.old_count != 1 else f"{old_s}"
        new_part = (
            f"{self.new_start},{self.new_count}"
            if self.new_count != 1
            else f"{self.new_start}"
        )
        header = f"@@ -{old_part} +{new_part} @@{self.section_heading}\n"
        return header + "".join(self.body_lines)


@dataclass
class FileDiff:
    """A single file's diff (header lines + 0 or more hunks)."""

    header_lines: List[str] = field(default_factory=list)
    hunks: List[Hunk] = field(default_factory=list)
    trailing_lines: List[str] = field(default_factory=list)
    old_path: Optional[str] = None
    new_path: Optional[str] = None
    is_new_file: bool = False
    is_deleted_file: bool = False
    is_binary: bool = False

    @property
    def candidate_paths(self) -> Tuple[str, ...]:
        """Return unique non-None paths associated with this file diff."""
        seen: List[str] = []
        for p in (self.new_path, self.old_path):
            if p and p not in seen:
                seen.append(p)
        return tuple(seen)

    @property
    def display_path(self) -> str:
        """Primary path for display in manifests."""
        return self.new_path or self.old_path or "<unknown>"

    def render(self) -> str:
        """Render the complete file diff."""
        parts = list(self.header_lines)
        for hunk in self.hunks:
            parts.append(hunk.render())
        parts.extend(self.trailing_lines)
        return "".join(parts)

    def render_header(self) -> str:
        """Render only the file header."""
        return "".join(self.header_lines)

    def continuation_header_lines(self) -> List[str]:
        """Return header lines suitable for continuation chunks of a split new file."""
        if not self.is_new_file or not self.new_path:
            return list(self.header_lines)

        out: List[str] = []
        for line in self.header_lines:
            if line.startswith("new file mode "):
                continue
            if line.startswith("index 0000000"):
                continue
            if line.startswith("--- /dev/null"):
                out.append(f"--- a/{self.new_path}\n")
                continue
            out.append(line)
        return out


def _parse_hunk_header(line: str) -> Optional[Hunk]:
    stripped = line.rstrip("\r\n")
    m = _HUNK_HEADER_RE.match(stripped)
    if not m:
        return None
    old_start = int(m.group(1))
    old_count = int(m.group(2)) if m.group(2) is not None else 1
    new_start = int(m.group(3))
    new_count = int(m.group(4)) if m.group(4) is not None else 1
    heading = m.group(5)
    return Hunk(
        old_start=old_start,
        old_count=old_count,
        new_start=new_start,
        new_count=new_count,
        section_heading=heading,
    )


def parse_diff(text: str) -> List[FileDiff]:
    """Parse a unified diff or git diff stream into a list of FileDiff objects."""
    if not text:
        return []

    lines = text.splitlines(keepends=True)
    # Ensure every line ends with \n for clean chunk concatenation.
    if lines and not lines[-1].endswith(("\n", "\r")):
        lines[-1] = lines[-1] + "\n"

    files: List[FileDiff] = []
    current: Optional[FileDiff] = None
    in_hunk = False
    old_rem = 0
    new_rem = 0
    in_git_binary = False

    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]

        if in_hunk and (old_rem > 0 or new_rem > 0):
            assert current is not None and current.hunks
            hunk = current.hunks[-1]
            hunk.body_lines.append(line)
            if line.startswith("\\"):
                pass
            elif line.startswith("-"):
                old_rem -= 1
            elif line.startswith("+"):
                new_rem -= 1
            else:
                # Context line (starts with ' ' or blank line)
                old_rem -= 1
                new_rem -= 1
            if old_rem <= 0 and new_rem <= 0:
                in_hunk = False
            i += 1
            continue

        # Handle trailing "\ No newline at end of file" right after hunk counts hit 0
        if (
            current is not None
            and current.hunks
            and not in_hunk
            and line.startswith("\\")
        ):
            current.hunks[-1].body_lines.append(line)
            i += 1
            continue

        # Check for start of a new git diff section
        m_git = _DIFF_GIT_RE.match(line)
        if m_git:
            in_git_binary = False
            old_p = m_git.group(1) or m_git.group(2)
            new_p = m_git.group(3) or m_git.group(4)
            current = FileDiff(
                header_lines=[line],
                old_path=old_p,
                new_path=new_p,
            )
            files.append(current)
            i += 1
            continue

        # Check for start of a plain unified diff (--- followed by +++)
        if (
            line.startswith("--- ")
            and i + 1 < n
            and lines[i + 1].startswith("+++ ")
            and (current is None or current.hunks or current.is_binary)
        ):
            in_git_binary = False
            old_p = _strip_diff_prefix(line[4:], "a/")
            new_p = _strip_diff_prefix(lines[i + 1][4:], "b/")
            current = FileDiff(
                header_lines=[line, lines[i + 1]],
                old_path=old_p,
                new_path=new_p,
                is_new_file=(old_p is None),
                is_deleted_file=(new_p is None),
            )
            files.append(current)
            i += 2
            continue

        if current is None:
            # Ignore leading preamble/commit message lines before the first diff
            i += 1
            continue

        # Check for hunk header
        hunk = _parse_hunk_header(line)
        if hunk is not None and not in_git_binary:
            current.hunks.append(hunk)
            old_rem = hunk.old_count
            new_rem = hunk.new_count
            in_hunk = (old_rem > 0 or new_rem > 0)
            i += 1
            continue

        # Otherwise we are in file header or binary/trailing section
        if not current.hunks:
            current.header_lines.append(line)
            if line.startswith("new file mode "):
                current.is_new_file = True
            elif line.startswith("deleted file mode "):
                current.is_deleted_file = True
            elif line.startswith("rename from "):
                current.old_path = line[len("rename from ") :].strip()
            elif line.startswith("rename to "):
                current.new_path = line[len("rename to ") :].strip()
            elif line.startswith("--- "):
                p = _strip_diff_prefix(line[4:], "a/")
                current.old_path = p
                if p is None:
                    current.is_new_file = True
            elif line.startswith("+++ "):
                p = _strip_diff_prefix(line[4:], "b/")
                current.new_path = p
                if p is None:
                    current.is_deleted_file = True
            elif line.startswith("Binary files ") or line.startswith("GIT binary patch"):
                current.is_binary = True
                if line.startswith("GIT binary patch"):
                    in_git_binary = True
        else:
            current.trailing_lines.append(line)

        i += 1

    return files
