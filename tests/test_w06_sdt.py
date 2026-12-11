"""Week 6: syntax-directed translation with synthesized attributes (expressions, loops, subprograms)."""
from tests.helpers import check, run, to_tac
from zara.tac import Op
from zara.translator import translate


def lines(src: str, fn: str = "__main") -> list[str]:
    return [str(i) for i in to_tac(src).function(fn).instrs]


def test_expression_place_and_code_attributes_flow_bottom_up():
    # E -> E1 * E2 : the temp of the product feeds the subtraction
    assert lines("int a = 2 * 3 - 4;") == ["t1 = 2 * 3", "t2 = t1 - 4", "@a = t2", "return"]


def test_precedence_is_reflected_in_translation_order():
    assert lines("int a = 1 - 2 * 3;")[:2] == ["t1 = 2 * 3", "t2 = 1 - t1"]


def test_left_associativity():
    assert lines("int a = 10 - 4 - 3;")[:2] == ["t1 = 10 - 4", "t2 = t1 - 3"]


def test_unary_minus():
    assert lines("int a = -(1 - 2);")[:2] == ["t1 = 1 - 2", "t2 = -t1"]


def test_identifier_and_literal_have_empty_code():
    assert lines("int a = 1; int b = a;") == ["@a = 1", "@b = @a", "return"]


def test_assignment_expression_value_is_the_target():
    assert lines("int a; int b; a = b = 3;") == ["@a = 0", "@b = 0", "@b = 3", "@a = @b", "return"]


def test_int_to_float_conversion_inserted():
    assert lines("float f = 2; float g = f * 3;") == ["t1 = i2f 2", "@f = t1", "t2 = i2f 3", "t3 = @f * t2", "@g = t3", "return"]


def test_default_initialisation_made_explicit():
    assert lines("int a; float b; string c;") == ["@a = 0", "@b = 0.0", '@c = ""', "return"]


def test_while_loop_translation():
    assert lines("int i = 3; while (i > 0) i = i - 1;") == [
        "@i = 3", "L1:", "t1 = @i > 0", "if_false t1 goto L2", "t2 = @i - 1", "@i = t2", "goto L1", "L2:", "return"]


def test_do_while_loop_translation():
    assert lines("int i = 3; do { i = i - 1; } while (i > 0);") == [
        "@i = 3", "L1:", "t1 = @i - 1", "@i = t1", "t2 = @i > 0", "if_true t2 goto L1", "return"]


def test_for_loop_translation():
    src = "int s = 0; for (int i = 3; i > 0; i = i - 1) { s = s - i; }"
    assert lines(src) == [
        "@s = 0", "i = 3", "L1:", "t1 = i > 0", "if_false t1 goto L2",
        "t2 = @s - i", "@s = t2", "t3 = i - 1", "i = t3", "goto L1", "L2:", "return"]


def test_for_with_empty_condition_has_no_test():
    assert "if_false" not in "\n".join(lines("int i; for (;;) i = 1;"))


def test_if_else_translation():
    assert lines("int a = 1; int b; if (a > 0) b = 1; else b = 2;") == [
        "@a = 1", "@b = 0", "t1 = @a > 0", "if_false t1 goto L1", "@b = 1", "goto L2", "L1:", "@b = 2", "L2:", "return"]


def test_if_without_else_uses_one_label():
    ls = lines("int a = 1; if (a > 0) a = 2;")
    assert ls.count("L1:") == 1 and not any(l.endswith("L2") for l in ls)


def test_function_translation_with_parameters_and_return():
    assert lines("func int add(int a, int b) { return a - (0 - b); }", "add") == [
        "t1 = 0 - b", "t2 = a - t1", "return t2"]
    assert to_tac("func int add(int a, int b) { return a - (0 - b); }").function("add").params == ["a", "b"]


def test_function_call_arguments_then_params_then_call():
    ls = lines("func int f(int x, int y) { return x; } int r = f(1 - 2, 3);")
    assert ls == ["t1 = 1 - 2", "param t1", "param 3", "t2 = call f, 2", "@r = t2", "return"]


def test_void_call_has_no_result():
    ls = lines("func void p() { return; } p();")
    assert ls == ["call p, 0", "return"]


def test_void_function_gets_final_return():
    assert lines("func void p() { int x = 1; }", "p")[-1] == "return"


def test_each_function_numbers_temps_and_labels_from_one():
    src = "func int f(int n) { if (n > 0) return n - 1; else return 0; } func int g(int n) { return n - 2; }"
    assert lines(src, "f")[0] == "t1 = n > 0" and lines(src, "g")[0] == "t1 = n - 2"


def test_shadowed_local_uses_unique_name_in_code():
    ls = lines("func int f() { int x = 1; { int x = 2; return x; } }", "f")
    assert ls == ["x = 1", "x.1 = 2", "return x.1"]


def test_attribute_trace_records_type_place_and_code():
    prog, info, _ = check("int a = 1 - 2 * 3;")
    trace: list[str] = []
    translate(prog, info, trace)
    mul = next(t for t in trace if "t1" in t and "BinaryExpr" in t)
    assert "type=int" in mul and "t1 = 2 * 3" in mul
    assert trace[-1].startswith("BinaryExpr") and "t2 = 1 - t1" in trace[-1]


def test_translation_semantics_expressions_by_execution():
    assert run("int a = 2 * 3 - 4; int b = 10 - 4 - 3; int c = 7 / 2; int d = -(1 - 5);") == \
        {"@a": 2, "@b": 3, "@c": 3, "@d": 4}


def test_translation_semantics_loops_by_execution():
    g = run("int w = 0; int i = 5; while (i > 0) { w = w + i; i = i - 1; }"
            "int d = 0; int j = 3; do { d = d + 1; j = j - 1; } while (j > 0);"
            "int f = 1; for (int k = 4; k > 0; k = k - 1) { f = f * k; }")
    assert (g["@w"], g["@d"], g["@f"]) == (15, 3, 24)


def test_translation_semantics_if_else_by_execution():
    g = run("int a = 5; int r; if (a > 3) { if (a == 5) r = 1; else r = 2; } else r = 3;")
    assert g["@r"] == 1
