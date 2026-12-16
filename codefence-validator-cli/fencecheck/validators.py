"""Language validators for Markdown fenced code blocks."""

from __future__ import annotations

import ast
import configparser
from dataclasses import asdict, dataclass
import json
from typing import Callable

from fencecheck.parser import CodeBlock

LANG_ALIASES: dict[str, str] = {
    "python": "python",
    "py": "python",
    "json": "json",
    "ini": "ini",
    "cfg": "ini",
}


@dataclass(frozen=True)
class Diagnostic:
    """Represents a single validation error in a fenced code block."""

    file: str
    line: int
    column: int | None
    lang: str
    validator: str
    message: str

    def to_dict(self) -> dict[str, object]:
        return asdict(self)

    def format_text(self) -> str:
        loc = f"{self.file}:{self.line}"
        if self.column is not None:
            loc = f"{loc}:{self.column}"
        return f"{loc}: [{self.lang}] {self.message}"


def canonical_lang(lang: str) -> str | None:
    """Map a fence language tag to a supported canonical validator name."""
    return LANG_ALIASES.get(lang.strip().lower())


def validate_python(block: CodeBlock) -> list[Diagnostic]:
    """Validate Python code using ast.parse."""
    try:
        ast.parse(block.code, filename=block.file)
    except SyntaxError as exc:
        rel_line = exc.lineno if exc.lineno and exc.lineno > 0 else 1
        actual_line = block.content_start_line + rel_line - 1
        msg = exc.msg or "syntax error"
        return [
            Diagnostic(
                file=block.file,
                line=actual_line,
                column=exc.offset,
                lang=block.lang,
                validator="python",
                message=msg,
            )
        ]
    return []


def validate_json(block: CodeBlock) -> list[Diagnostic]:
    """Validate JSON content using json.loads."""
    try:
        json.loads(block.code)
    except json.JSONDecodeError as exc:
        rel_line = exc.lineno if exc.lineno and exc.lineno > 0 else 1
        actual_line = block.content_start_line + rel_line - 1
        return [
            Diagnostic(
                file=block.file,
                line=actual_line,
                column=exc.colno,
                lang=block.lang,
                validator="json",
                message=exc.msg,
            )
        ]
    return []


def validate_ini(block: CodeBlock) -> list[Diagnostic]:
    """Validate INI/CFG content using configparser.ConfigParser."""
    parser = configparser.ConfigParser()
    try:
        parser.read_string(block.code, source=block.file)
    except configparser.Error as exc:
        rel_line = 1
        errors_list = getattr(exc, "errors", None)
        if errors_list:
            rel_line = errors_list[0][0] or 1
        elif getattr(exc, "lineno", None):
            rel_line = int(getattr(exc, "lineno"))
        actual_line = block.content_start_line + max(rel_line, 1) - 1
        message = str(exc).splitlines()[0] if str(exc) else "invalid INI syntax"
        return [
            Diagnostic(
                file=block.file,
                line=actual_line,
                column=None,
                lang=block.lang,
                validator="ini",
                message=message,
            )
        ]
    return []


ValidatorFn = Callable[[CodeBlock], list[Diagnostic]]

VALIDATORS: dict[str, ValidatorFn] = {
    "python": validate_python,
    "json": validate_json,
    "ini": validate_ini,
}


def validate_block(block: CodeBlock) -> list[Diagnostic]:
    """Validate a CodeBlock if its language is supported."""
    canon = canonical_lang(block.lang)
    if canon is None:
        return []
    return VALIDATORS[canon](block)
