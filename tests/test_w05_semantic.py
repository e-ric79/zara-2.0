"""Week 5: type checking, scopes, function and method validation, array and stack consistency."""
import pytest

from tests.helpers import check, sem_codes, sem_ok
from zara.types import FLOAT, INT, ArrayType, StackType


# ---- correct programs --------------------------------------------------------

def test_valid_program_all_five_types():
    sem_ok("int i = 1; float f = 2.5; string s = \"x\"; Array<int> a = new Array<int>(3); "
           "Stack<float> k = new Stack<float>();")


def test_int_widens_to_float_in_initializer_assignment_argument_and_return():
    sem_ok("float f = 3; f = 4; func float half(float x) { return x / 2; } float g = half(7); "
           "func float one() { return 1; }")


def test_mixed_arithmetic_result_type_is_float():
    prog, _, _ = check("float r = 2 * 1.5;")
    assert prog.items[0].init.type == FLOAT


def test_int_arithmetic_result_is_int_and_comparison_is_int():
    prog, _, _ = check("int a = 7 / 2; int b = a > 1; int c = a == 3;")
    assert [d.init.type for d in prog.items] == [INT, INT, INT]


def test_string_equality_allowed():
    sem_ok('string a = "x"; int same = a == "x";')


def test_collections_have_element_types():
    prog, _, _ = check("Array<float> a = new Array<float>(2); Stack<int> s = new Stack<int>();")
    assert prog.items[0].init.type == ArrayType(FLOAT) and prog.items[1].init.type == StackType(INT)


def test_array_indexing_and_element_assignment():
    sem_ok("Array<int> a = new Array<int>(3); a[0] = 5; int x = a[1] - 1; Array<float> f = new Array<float>(2); f[0] = 1;")


def test_stack_operations_typed_by_element():
    prog, _, _ = check("Stack<int> s = new Stack<int>(); s.push(3); int t = s.pop(); int u = s.peek(); int e = s.isEmpty();")
    assert prog.items[2].init.type == INT


def test_function_call_forward_reference_and_recursion():
    sem_ok("int a = f(3); func int f(int n) { if (n > 1) return n * f(n - 1); else return 1; }")


def test_void_function_called_as_statement():
    sem_ok("func void ping() { return; } ping();")


def test_scope_shadowing_is_legal():
    sem_ok("int x = 1; func int f() { int x = 2; { int x = 3; return x; } }")


def test_for_variable_scoped_to_loop():
    assert sem_codes("for (int i = 3; i > 0; i = i - 1) { } int j = i;") == ["SEM001"]


def test_symbol_table_log_records_scopes():
    info = sem_ok("int g = 1; func int f(int a) { int b = a; return b; }")
    seen = [(e.scope, e.symbol.name) for e in info.symtab.log]
    assert ("global", "g") in seen and ("f", "a") in seen and ("f", "b") in seen


def test_unique_names_for_shadowed_locals():
    prog, _, _ = check("func int f() { int x = 1; { int x = 2; } return x; }")
    body = prog.items[0].body.stmts
    assert body[0].info.name == "x" and body[1].stmts[0].info.name == "x.1"


def test_globals_recorded_with_at_prefix():
    info = sem_ok("int g = 1; float h = 2.0;")
    assert info.globals == [("@g", INT), ("@h", FLOAT)]


# ---- semantic errors: one program per code --------------------------------------

@pytest.mark.parametrize("src, code", [
    ("int x = y;", "SEM001"),                                              # undeclared
    ("int x = 1; int x = 2;", "SEM002"),                                   # redeclared
    ("func int f() { return 1; } func int f() { return 2; }", "SEM002"),   # duplicate function
    ("func int f(int a, int a) { return a; }", "SEM002"),                  # duplicate parameter
    ('int x = "text";', "SEM003"),                                         # string into int
    ("int x = 1.5;", "SEM003"),                                            # float into int (no narrowing)
    ("float f = 1; int i = f;", "SEM003"),                                 # same, via variable
    ('string s = 1;', "SEM003"),
    ('int x = 1 - "a";', "SEM004"),                                        # bad operand
    ('string s = "a"; int x = s > 1;', "SEM004"),
    ("Array<int> a = new Array<int>(2); int x = a == a;", "SEM004"),       # arrays not comparable
    ('int x = -"a";', "SEM004"),
    ("float f = 1.0; if (f) { }", "SEM005"),                               # condition not int
    ('while ("s") { }', "SEM005"),
    ("int x = nope(1);", "SEM006"),                                        # unknown function
    ("func int f(int a) { return a; } int x = f();", "SEM007"),            # too few args
    ("func int f(int a) { return a; } int x = f(1, 2);", "SEM007"),        # too many args
    ('func int f(int a) { return a; } int x = f("s");', "SEM008"),         # wrong arg type
    ("func int f() { return; }", "SEM009"),                                # missing value
    ("func void f() { return 1; }", "SEM009"),                             # value from void
    ('func int f() { return "s"; }', "SEM009"),                            # wrong return type
    ("return 1;", "SEM009"),                                               # return outside function
    ("func int f(int a) { if (a > 0) return 1; }", "SEM010"),              # may not return
    ("func int f() { }", "SEM010"),
    ("int a = 1; int x = a[0];", "SEM011"),                                # index a non-array
    ('Array<int> a = new Array<int>(2); int x = a["i"];', "SEM011"),       # non-int index
    ("int a = 1; a.push(2);", "SEM011"),                                   # stack method on non-stack
    ("Array<int> a = new Array<int>(1.5);", "SEM011"),                     # non-int size
    ("Stack<int> s = new Stack<int>(); s.push(1.5);", "SEM012"),           # element type mismatch
    ('Array<int> a = new Array<int>(2); a[0] = "x";', "SEM003"),           # element assignment mismatch
    ("Array<int> a = new Array<float>(2);", "SEM003"),                     # collections are invariant
    ("int x = 4 / 0;", "SEM020"),                                          # division by constant zero
    ("func void f() { } int x = f();", "SEM021"),                          # void value used
])
def test_semantic_error_codes(src, code):
    assert code in sem_codes(src), sem_codes(src)


def test_error_position_points_at_the_offending_expression():
    _, _, r = check('int a = 1;\nint b = "x";')
    d = r.diagnostics[0]
    assert (d.code, d.span.line, d.span.col) == ("SEM003", 2, 9)


def test_valid_neighbours_of_error_cases_pass():
    # each failing program above has a legal twin; check a few of them stay clean
    sem_ok("func int f(int a) { if (a > 0) return 1; else return 2; }")
    sem_ok("Stack<float> s = new Stack<float>(); s.push(1);")  # int widens to the element type
    sem_ok("int x = 4 / 2;")


def test_one_mistake_yields_one_message_no_cascade():
    # y is undeclared; the later uses of 'z' must not add more errors
    codes = sem_codes("int z = y * 2; int w = z - 1; float q = w / 2;")
    assert codes == ["SEM001"]


def test_several_independent_errors_all_reported():
    codes = sem_codes('int a = "s"; int b = c; float f = 1.0; if (f) { }')
    assert codes == ["SEM003", "SEM001", "SEM005"]


def test_function_name_is_not_a_variable():
    assert "SEM001" in sem_codes("func int f() { return 1; } int x = f;")


def test_use_before_declaration_in_top_level_statements():
    assert sem_codes("int a = b; int b = 1;") == ["SEM001"]


def test_function_bodies_see_all_globals_regardless_of_order():
    sem_ok("func int get() { return g; } int g = 5;")


def test_calling_method_on_stack_validates_name():
    assert "SEM017" in sem_codes("Stack<int> s = new Stack<int>(); s.shove(1);")


def test_pop_with_argument_is_wrong_arity():
    assert "SEM007" in sem_codes("Stack<int> s = new Stack<int>(); int x = s.pop(1);")
