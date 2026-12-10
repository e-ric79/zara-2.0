"""Token definitions for Zara (Week 2 contract)."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from zara.diagnostics import Span


class TokenType(Enum):
    KEYWORD = "KEYWORD"
    TYPE = "TYPE"  # int float string Array Stack
    ID = "ID"
    INT = "INT"
    FLOAT = "FLOAT"
    STRING = "STRING"
    OPERATOR = "OPERATOR"
    DELIMITER = "DELIMITER"
    EOF = "EOF"


KEYWORDS = frozenset(
    {"class", "extends", "func", "void", "return", "if", "else", "while", "do", "for", "new", "this"}
)
TYPE_NAMES = frozenset({"int", "float", "string", "Array", "Stack"})
OPERATORS = ("==", "=", "*", "/", "-", "+", ">")
DELIMITERS = "(){}[];,.<"

ESCAPES = {"n": "\n", "t": "\t", '"': '"', "\\": "\\"}


@dataclass(frozen=True)
class Token:
    type: TokenType
    lexeme: str
    span: Span

    @property
    def value(self) -> int | float | str | None:
        """The literal's value for INT, FLOAT and STRING tokens."""
        if self.type is TokenType.INT:
            return int(self.lexeme)
        if self.type is TokenType.FLOAT:
            return float(self.lexeme)
        if self.type is TokenType.STRING:
            body = self.lexeme[1:-1]
            out, i = [], 0
            while i < len(body):
                if body[i] == "\\" and i + 1 < len(body):
                    out.append(ESCAPES.get(body[i + 1], body[i + 1]))
                    i += 2
                else:
                    out.append(body[i])
                    i += 1
            return "".join(out)
        return None

    def __str__(self) -> str:
        return f"{self.span.line}:{self.span.col} {self.type.value} {self.lexeme!r}"
