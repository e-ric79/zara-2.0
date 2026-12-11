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


from zara.semantic import SemanticInfo, analyze  # noqa: E402


def check(src: str):
    """Lex, parse and analyze; return (program, info, reporter)."""
    prog, r = parse(src)
    assert not r.has_errors, "syntax error in test program:\n" + r.format(src)
    info = analyze(prog, r)
    return prog, info, r


def sem_codes(src: str) -> list[str]:
    return check(src)[2].codes()


def sem_ok(src: str) -> SemanticInfo:
    prog, info, r = check(src)
    assert not r.has_errors, r.format(src)
    return info


from zara.interpreter import Interpreter  # noqa: E402
from zara.translator import translate  # noqa: E402


def to_tac(src: str):
    prog, info, r = check(src)
    assert not r.has_errors, r.format(src)
    return translate(prog, info)


def run(src: str) -> dict:
    """Compile to TAC and execute __main; returns the final global variable values."""
    return Interpreter(to_tac(src)).run_main()


def call(src: str, fn: str, *args):
    return Interpreter(to_tac(src)).call(fn, list(args))
