"""Lexical analysis (Week 2): a scanner driven by regular expressions.

One master regex is built from named alternatives. Python's `re` tries the
alternatives in order at each position, so the order below encodes the
longest-match rules (FLOAT before INT, `==` before `=`, and so on).
"""
from __future__ import annotations

import re

from zara.diagnostics import ErrorReporter, Phase, Span
from zara.tokens import ESCAPES, KEYWORDS, TYPE_NAMES, Token, TokenType

_TOKEN_SPEC = [
    ("WS", r"[ \t\r\n]+"),
    ("LINE_COMMENT", r"//[^\n]*"),
    ("BLOCK_COMMENT", r"/\*.*?\*/"),
    ("BLOCK_OPEN", r"/\*.*"),  # no closing */ : LEX004
    ("FLOAT", r"\d+\.\d+"),
    ("BAD_NUMBER", r"\d+\."),  # digit, dot, no digit : LEX003
    ("INT", r"\d+"),
    ("STRING", r'"(?:[^"\\\n]|\\.)*"'),
    ("STRING_OPEN", r'"(?:[^"\\\n]|\\.)*'),  # no closing quote : LEX002
    ("ID", r"[A-Za-z_][A-Za-z0-9_]*"),
    ("OP", r"==|[=*/\-+>]"),
    ("DELIM", r"[(){}\[\];,.<]"),
    ("ILLEGAL", r"."),
]
_MASTER = re.compile("|".join(f"(?P<{n}>{p})" for n, p in _TOKEN_SPEC), re.DOTALL)


def tokenize(source: str, reporter: ErrorReporter) -> list[Token]:
    tokens: list[Token] = []
    line, col = 1, 1

    def advance(text: str) -> None:
        nonlocal line, col
        nl = text.count("\n")
        if nl:
            line += nl
            col = len(text) - text.rfind("\n")
        else:
            col += len(text)

    for m in _MASTER.finditer(source):
        kind, text = m.lastgroup or "ILLEGAL", m.group()
        span = Span(line, col, len(text) if "\n" not in text else 1)

        if kind in ("WS", "LINE_COMMENT", "BLOCK_COMMENT"):
            pass
        elif kind == "BLOCK_OPEN":
            reporter.report(Phase.LEXICAL, "LEX004", "unterminated block comment", Span(line, col, 2),
                            hint="add a closing */")
        elif kind == "BAD_NUMBER":
            reporter.report(Phase.LEXICAL, "LEX003", f"malformed number {text!r}", span,
                            hint="a decimal point must be followed by digits, e.g. 3.0")
        elif kind == "STRING_OPEN":
            reporter.report(Phase.LEXICAL, "LEX002", "unterminated string literal", span,
                            hint="add a closing double quote on the same line")
            # recovery: treat the literal as closed at the end of the line so the parser sees a value
            tokens.append(Token(TokenType.STRING, text + '"', span))
        elif kind == "ILLEGAL":
            reporter.report(Phase.LEXICAL, "LEX001", f"illegal character {text!r}", span)
        elif kind == "STRING":
            for esc in re.finditer(r"\\(.)", text[1:-1]):
                if esc.group(1) not in ESCAPES:
                    reporter.report(Phase.LEXICAL, "LEX005", f"invalid escape sequence \\{esc.group(1)}",
                                    Span(line, col + 1 + esc.start(), 2),
                                    hint=r"valid escapes are \n \t \" \\")
            tokens.append(Token(TokenType.STRING, text, span))
        elif kind == "ID":
            if text in TYPE_NAMES:
                tokens.append(Token(TokenType.TYPE, text, span))
            elif text in KEYWORDS:
                tokens.append(Token(TokenType.KEYWORD, text, span))
            else:
                tokens.append(Token(TokenType.ID, text, span))
        elif kind == "INT":
            tokens.append(Token(TokenType.INT, text, span))
        elif kind == "FLOAT":
            tokens.append(Token(TokenType.FLOAT, text, span))
        elif kind == "OP":
            tokens.append(Token(TokenType.OPERATOR, text, span))
        elif kind == "DELIM":
            tokens.append(Token(TokenType.DELIMITER, text, span))
        advance(text)

    tokens.append(Token(TokenType.EOF, "", Span(line, col, 0)))
    return tokens


def dump_tokens(tokens: list[Token]) -> str:
    return "\n".join(str(t) for t in tokens)
