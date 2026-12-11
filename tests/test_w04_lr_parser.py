"""Week 4: bottom-up SLR(1) parser, parsing operations, conflicts, AST parity with Week 3."""
from pathlib import Path

import pytest

from zara.ast_nodes import AssignExpr, BinaryExpr, ExprStmt, IfStmt, dump_ast
from zara.diagnostics import ErrorReporter
from zara.lexer import tokenize
from zara.parser_lr import conflict_report, format_trace, get_tables, parse_lr
from zara.parser_rd import parse_rd

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def lr(src):
    r = ErrorReporter()
    prog = parse_lr(tokenize(src, r), r)
    return prog, r


def rd(src):
    r = ErrorReporter()
    return parse_rd(tokenize(src, r), r)


PROGRAMS = [
    "int x = 1;",
    "float f = 1.5 * 2 - 3 / 4;",
    "int x = 1 - 2 - 3;",
    "int x = 1 - 2 * 3 + 4;",
    "bool_free = a > b == c;",
    "a = b = c = 3;",
    "x = -(1 - 2) * -3;",
    "if (a > 0) x = 1;",
    "if (a > 0) x = 1; else x = 2;",
    "if (a) if (b) x = 1; else x = 2;",
    "if (a) { if (b) x = 1; } else x = 2;",
    "while (a > 0) a = a - 1;",
    "do { a = a - 1; } while (a > 0);",
    "for (int i = 3; i > 0; i = i - 1) { s = s - i; }",
    "for (;;) x = 1;",
    "for (i = 0; i > 1; ) x = 1;",
    "func int add(int a, int b) { return a - (0 - b); }",
    "func void ping() { return; }",
    "func float g(Array<int> a, Stack<float> s, Shape p) { return 1.0; }",
    "class A { int x; func int get() { return x; } }",
    "class B extends A { float y; }",
    "Square s = new Square(); s.side = 4; int a = s.area();",
    "Array<int> v = new Array<int>(10); v[0] = v[1] - 1;",
    "Stack<string> k = new Stack<string>(); k.push(\"a\"); string t = k.pop();",
    "a.b.c(1, 2)[3].d = f(g(1), 2);",
    "{ int x; { int y = 2; } }",
    'string s = "hi\\n";',
    "x = this.y;",
    "",
]


@pytest.mark.parametrize("src", PROGRAMS)
def test_lr_ast_equals_recursive_descent_ast(src):
    lr_prog, r = lr(src)
    assert not r.has_errors, r.format(src)
    assert lr_prog == rd(src), f"\nLR:\n{dump_ast(lr_prog)}\nRD:\n{dump_ast(rd(src))}"


@pytest.mark.parametrize("name", ["week01_symbol_table.zr", "week02_tokens.zr", "week03_valid.zr"])
def test_lr_ast_equals_recursive_descent_ast_on_sample_files(name):
    src = (SAMPLES / name).read_text()
    r1, r2 = ErrorReporter(), ErrorReporter()
    a = parse_lr(tokenize(src, r1), r1)
    b = parse_rd(tokenize(src, r2), r2)
    if name == "week02_tokens.zr":  # that sample uses undeclared names but is syntactically valid
        pass
    assert not r1.has_errors and not r2.has_errors
    assert a == b


def test_dangling_else_binds_to_nearest_if():
    prog, _ = lr("if (a) if (b) x = 1; else x = 2;")
    outer = prog.items[0]
    assert isinstance(outer, IfStmt) and outer.els is None
    assert isinstance(outer.then, IfStmt) and outer.then.els is not None


def test_precedence_and_associativity_come_from_the_grammar():
    prog, _ = lr("x = 1 - 2 * 3 - 4;")
    value = prog.items[0].expr.value
    assert isinstance(value, BinaryExpr) and value.op == "-"
    assert value.left.op == "-" and value.left.right.op == "*"


def test_assignment_is_right_associative():
    prog, _ = lr("a = b = 3;")
    e = prog.items[0].expr
    assert isinstance(e, AssignExpr) and isinstance(e.value, AssignExpr)


# ---- parsing operations and conflicts -------------------------------------------

def test_exactly_one_conflict_and_it_is_the_dangling_else():
    conflicts = get_tables().conflicts
    assert len(conflicts) == 1
    c = conflicts[0]
    assert c.terminal == "else" and c.kind == "shift/reduce" and "shift" in c.resolution


def test_conflict_report_explains_the_resolution():
    text = conflict_report()
    assert "conflicts found: 1" in text and "dangling else" in text


def test_tables_have_expected_shape():
    t = get_tables()
    assert len(t.productions) > 50 and len(t.states) > 100
    assert len(t.action) == len(t.states)


def test_trace_shows_shift_and_reduce_steps():
    from zara.parser_lr import TraceRow
    rows: list[TraceRow] = []
    r = ErrorReporter()
    parse_lr(tokenize("x = 2 * 3 - 4;", r), r, trace=rows)
    actions = [row.action for row in rows]
    assert any(a.startswith("shift") for a in actions)
    assert actions[-1] == "accept"
    assert any("reduce by term -> term * unary" == a.replace("reduce by ", "reduce by ") or
               a == "reduce by term -> term * unary" for a in actions)
    assert any(a == "reduce by additive -> additive - term" for a in actions)
    # '*' is reduced before '-' : multiplication binds tighter
    first_mul = next(i for i, a in enumerate(actions) if a == "reduce by term -> term * unary")
    first_sub = next(i for i, a in enumerate(actions) if a == "reduce by additive -> additive - term")
    assert first_mul < first_sub
    assert "shift to state" in format_trace(rows)


def test_trace_of_dangling_else_shows_the_shift_decision():
    rows = []
    r = ErrorReporter()
    parse_lr(tokenize("if (a) if (b) x = 1; else x = 2;", r), r, trace=rows)
    # at the conflict point the stack ends in a complete inner if-statement and the lookahead is 'else'
    at_conflict = [row for row in rows if row.lookahead == "else" and row.stack.endswith("if ( expr ) statement")]
    assert at_conflict and at_conflict[0].action.startswith("shift")


# ---- invalid programs ------------------------------------------------------------

@pytest.mark.parametrize("src, code", [
    ("int x = ;", "SYN001"),
    ("int x = 1", "SYN002"),
    ("if (a { x = 1; }", "SYN003"),
    ("{ int x = 1;", "SYN003"),
    ("class { }", "SYN001"),
    ("do { x = 1; } x = 2;", "SYN001"),
    ("else x = 1;", "SYN001"),
])
def test_invalid_programs_rejected_with_a_syntax_code(src, code):
    prog, r = lr(src)
    assert prog is None and r.codes() == [code], r.codes()


def test_invalid_assignment_target_reported_like_the_recursive_descent_parser():
    prog, r = lr("1 + 2 = 3;")
    assert r.codes() == ["SYN006"]


def test_error_message_lists_expected_tokens():
    _, r = lr("int x = ;")
    assert "expected one of" in r.diagnostics[0].message


def test_both_parsers_accept_and_reject_the_same_programs():
    for src in PROGRAMS + ["int x = ;", "if (a { }", "class { }", "do x = 1;"]:
        _, r1 = lr(src)
        r2 = ErrorReporter()
        parse_rd(tokenize(src, r2), r2)
        assert r1.has_errors == r2.has_errors, src
