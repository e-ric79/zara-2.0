"""Week 3: recursive descent parser, valid and invalid programs."""
import pytest

from tests.helpers import parse, parse_ok, syntax_codes
from zara.ast_nodes import (
    AssignExpr, BinaryExpr, Block, CallExpr, ClassDecl, DoWhileStmt, ExprStmt, ForStmt, FunctionDecl,
    Identifier, IfStmt, IndexExpr, Literal, NewArrayExpr, NewObjectExpr, NewStackExpr, ReturnStmt,
    UnaryExpr, VarDecl, WhileStmt, dump_ast,
)


def expr_of(src: str):
    prog = parse_ok(src + ";")
    stmt = prog.items[0]
    assert isinstance(stmt, ExprStmt)
    return stmt.expr


# ---- valid programs ---------------------------------------------------------

def test_empty_program():
    assert parse_ok("").items == []


def test_declarations_of_all_types():
    prog = parse_ok("int a; float b = 1.5; string s = \"x\"; Array<int> v = new Array<int>(3); "
                    "Stack<float> k = new Stack<float>();")
    kinds = [str(d.type_ref) for d in prog.items]
    assert kinds == ["int", "float", "string", "Array<int>", "Stack<float>"]
    assert isinstance(prog.items[3].init, NewArrayExpr) and isinstance(prog.items[4].init, NewStackExpr)


def test_precedence_multiplication_binds_tighter_than_subtraction():
    e = expr_of("1 - 2 * 3")
    assert isinstance(e, BinaryExpr) and e.op == "-"
    assert isinstance(e.right, BinaryExpr) and e.right.op == "*"


def test_subtraction_is_left_associative():
    e = expr_of("10 - 4 - 3")
    assert isinstance(e.left, BinaryExpr) and e.left.op == "-" and isinstance(e.right, Literal)


def test_plus_has_same_level_as_minus():
    e = expr_of("1 + 2 - 3")
    assert e.op == "-" and e.left.op == "+"


def test_comparison_precedence():
    e = expr_of("a - 1 > b * 2 == c")
    assert e.op == "==" and e.left.op == ">"


def test_assignment_is_right_associative_expression():
    e = expr_of("a = b = 3")
    assert isinstance(e, AssignExpr) and isinstance(e.value, AssignExpr)


def test_unary_minus_and_parentheses():
    e = expr_of("-(1 - 2) * 3")
    assert e.op == "*" and isinstance(e.left, UnaryExpr)


def test_postfix_chain():
    e = expr_of("a.b[1].c(2, 3)")
    assert isinstance(e, CallExpr) and len(e.args) == 2


def test_if_else_and_dangling_else_binds_nearest():
    prog = parse_ok("if (a) if (b) x = 1; else x = 2;")
    outer = prog.items[0]
    assert isinstance(outer, IfStmt) and outer.els is None
    assert isinstance(outer.then, IfStmt) and outer.then.els is not None


def test_while_do_while_for():
    prog = parse_ok("while (a > 0) a = a - 1; do { a = a - 1; } while (a > 0); "
                    "for (int i = 0; i > 5; i = i - 1) a = i;")
    assert [type(s) for s in prog.items] == [WhileStmt, DoWhileStmt, ForStmt]


def test_for_with_empty_parts():
    f = parse_ok("for (;;) x = 1;").items[0]
    assert isinstance(f, ForStmt) and f.init is None and f.cond is None and f.update is None


def test_for_with_expression_initializer():
    f = parse_ok("for (i = 0; i > 1; i = i - 1) x = 1;").items[0]
    assert isinstance(f.init, AssignExpr)


def test_function_and_return():
    fn = parse_ok("func int add(int a, int b) { return a * b; }").items[0]
    assert isinstance(fn, FunctionDecl) and [p.name for p in fn.params] == ["a", "b"]
    assert isinstance(fn.body.stmts[0], ReturnStmt)


def test_void_function_with_no_params():
    fn = parse_ok("func void ping() { return; }").items[0]
    assert fn.ret_type.name == "void" and fn.params == []


def test_class_with_inheritance():
    prog = parse_ok("class A { int x; func int get() { return x; } } class B extends A { }")
    a, b = prog.items
    assert isinstance(a, ClassDecl) and a.base is None and len(a.fields) == 1 and len(a.methods) == 1
    assert b.base == "A"


def test_class_typed_declaration_and_object_creation():
    prog = parse_ok("Square s = new Square(); s.side = 4;")
    assert isinstance(prog.items[0], VarDecl) and isinstance(prog.items[0].init, NewObjectExpr)


def test_array_indexing_assignment():
    e = expr_of("a[i] = a[i - 1]")
    assert isinstance(e.target, IndexExpr)


def test_nested_blocks():
    prog = parse_ok("{ int x; { int y; } }")
    assert isinstance(prog.items[0], Block)


def test_ast_dump_is_stable_text():
    assert dump_ast(parse_ok("int x = 1;")).splitlines()[0] == "Program"


# ---- invalid programs (each reports the expected code) ----------------------

@pytest.mark.parametrize("src, code", [
    ("int x = ;", "SYN001"),                       # missing expression
    ("int x = 1", "SYN002"),                       # missing semicolon
    ("if (a { x = 1; }", "SYN003"),                # missing )
    ("{ int x = 1;", "SYN003"),                    # missing }
    ("int = 3;", "SYN001"),                        # missing variable name
    ("class { }", "SYN001"),                       # missing class name
    ("class A { 5; }", "SYN004"),                  # junk in class body
    ("do { x = 1; } x = 2;", "SYN005"),            # do without while
    ("1 + 2 = 3;", "SYN006"),                      # bad assignment target
    ("else x = 1;", "SYN001"),                     # stray else
    ("func f() { }", "SYN001"),                    # missing return type (f read as a type, then no name)
    ("Array<Array<int>> a;", "SYN004"),            # nested collections
    ("x = new 5;", "SYN004"),                      # bad new
    ("while a > 0) x = 1;", "SYN002"),             # missing (
    ("{ func g() { } }", "SYN001"),                # nested function
])
def test_invalid_programs_report_code(src, code):
    codes = syntax_codes(src)
    assert code in codes, codes


def test_error_position_is_reported():
    _, r = parse("int x = 1\nint y = 2;")
    d = r.diagnostics[0]
    assert d.code == "SYN002" and (d.span.line, d.span.col) == (1, 10)  # just after the '1' 


def test_recovery_reports_several_errors():
    src = "int a = ;\nint b = 2;\nint c = ;\nint d = 4"
    codes = syntax_codes(src)
    assert codes == ["SYN001", "SYN001", "SYN002"]


def test_recovery_keeps_valid_statements():
    prog, r = parse("int a = ;\nint b = 2;")
    assert r.has_errors
    assert any(isinstance(i, VarDecl) and i.name == "b" for i in prog.items)


def test_recovery_inside_block_continues_after_bad_statement():
    prog, r = parse("func void f() { x = ; y = 1; }")
    assert r.codes() == ["SYN001"]
    fn = prog.items[0]
    assert len(fn.body.stmts) == 1


@pytest.mark.parametrize("src", ["}", "{", ")", "((((", "class", "func", "for(", "if", "int", "a.", "new",
                                 "}}}} int x;", "@@@", "int x = 1 + ;;; y"])
def test_garbage_never_hangs_or_crashes(src):
    parse(src)  # must terminate without an exception


def test_missing_closing_paren_is_one_error_not_a_cascade():
    assert syntax_codes("if (a > 0 { a = 1; }") == ["SYN003"]


def test_missing_semicolon_is_one_error_and_next_statement_survives():
    prog, r = parse("int a = 1\nint b = 2;")
    assert r.codes() == ["SYN002"]
    assert [i.name for i in prog.items] == ["a", "b"]


def test_bad_assignment_target_still_reported_after_earlier_errors():
    codes = syntax_codes("int a = ;\n1 + 2 = 3;\n")
    assert codes == ["SYN001", "SYN006"]
