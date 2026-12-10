"""Shared diagnostics: source spans, error records and the error collector.

Every compiler phase reports problems in the user's program through one
ErrorReporter. Phases never print and never raise for user errors.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


@dataclass(frozen=True)
class Span:
    line: int
    col: int
    length: int = 1


class Phase(Enum):
    LEXICAL = "lexical"
    SYNTAX = "syntax"
    SEMANTIC = "semantic"


class Severity(Enum):
    ERROR = "error"
    WARNING = "warning"


@dataclass
class Diagnostic:
    phase: Phase
    code: str
    message: str
    span: Span
    severity: Severity = Severity.ERROR
    hint: str | None = None


class ErrorReporter:
    def __init__(self, filename: str = "<input>") -> None:
        self.filename = filename
        self.diagnostics: list[Diagnostic] = []

    def report(
        self,
        phase: Phase,
        code: str,
        message: str,
        span: Span,
        hint: str | None = None,
        severity: Severity = Severity.ERROR,
    ) -> None:
        # The same problem is never reported twice at the same place.
        for d in self.diagnostics:
            if d.code == code and d.span == span and d.message == message:
                return
        self.diagnostics.append(Diagnostic(phase, code, message, span, severity, hint))

    @property
    def has_errors(self) -> bool:
        return any(d.severity is Severity.ERROR for d in self.diagnostics)

    @property
    def error_count(self) -> int:
        return sum(1 for d in self.diagnostics if d.severity is Severity.ERROR)

    def codes(self) -> list[str]:
        return [d.code for d in self.diagnostics]

    def format(self, source: str = "") -> str:
        """Render diagnostics as: header, source line, caret, optional hint."""
        lines = source.splitlines()
        out: list[str] = []
        ordered = sorted(self.diagnostics, key=lambda d: (d.span.line, d.span.col))
        for d in ordered:
            where = f"{self.filename}:{d.span.line}:{d.span.col}"
            out.append(f"{d.severity.value}[{d.code}] {where}: {d.message}")
            if 1 <= d.span.line <= len(lines):
                text = lines[d.span.line - 1]
                out.append("    " + text)
                out.append("    " + " " * (d.span.col - 1) + "^" * max(1, d.span.length))
            if d.hint:
                out.append(f"    hint: {d.hint}")
        return "\n".join(out)
