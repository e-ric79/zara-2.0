"""Small helpers shared by the test modules."""
from zara.ast_nodes import Program
from zara.diagnostics import ErrorReporter
from zara.lexer import tokenize
from zara.parser_rd import parse_rd


def parse(src: str) -> tuple[Program, ErrorReporter]:
    r = ErrorReporter()
    prog = parse_rd(tokenize(src, r), r)
    return prog, r


def parse_ok(src: str) -> Program:
    prog, r = parse(src)
    assert not r.has_errors, r.format(src)
    return prog


def syntax_codes(src: str) -> list[str]:
    return parse(src)[1].codes()
