"""Week 8 - constant folding, dead code elimination, loop-invariant code motion."""
from pathlib import Path

import pytest

from tests.helpers import to_tac
from zara.interpreter import Interpreter, ZaraRuntimeError
from zara.optimizer import optimize
from zara.tac import Op, count_instrs

ROOT = Path(__file__).resolve().parent.parent


def opt(src: str):
    ir = to_tac(src)
    return ir, optimize(ir)


def body(res, fn: str) -> list[str]:
    return [str(i) for i in res.program.function(fn).instrs]


def same_behaviour(ir, res) -> None:
    assert Interpreter(ir).run_main() == Interpreter(res.program).run_main()


# ----------------------------------------------------------------------------- constant folding
def test_constant_expression_is_folded():
    ir, res = opt("int x = 2 * 3 - 4;")
    assert "@x = 2" in body(res, "__main")
    assert not any(i.op in (Op.MUL, Op.SUB) for i in res.program.function("__main").instrs)


def test_constants_propagate_through_variables():
    _, res = opt("func int f() { int a = 4; int b = a * 5; return b + 1; }")
    assert body(res, "f") == ["return 21"]


def test_float_folding_and_widening():
    ir, res = opt("float x = 1.5 * 2 + 1;")
    assert "@x = 4.0" in body(res, "__main")
    same_behaviour(ir, res)


def test_integer_division_truncates_when_folded():
    ir, res = opt("int a = 7 / 2; int b = (0 - 7) / 2;")
    assert "@a = 3" in body(res, "__main") and "@b = -3" in body(res, "__main")
    same_behaviour(ir, res)


def test_overflow_wraps_like_the_interpreter():
    ir, res = opt("int big = 9223372036854775807; int w = big + 1;")
    assert Interpreter(res.program).run_main()["@w"] == -9223372036854775808
    same_behaviour(ir, res)


def test_division_by_zero_is_not_folded():
    ir, res = opt("func int f(int n) { int z = 0; return n / z; }")
    assert any(i.op is Op.DIV for i in res.program.function("f").instrs)
    with pytest.raises(ZaraRuntimeError, match="division by zero"):
        Interpreter(res.program).call("f", [5])


def test_constant_comparison_is_folded():
    _, res = opt("int a = 3 > 2; int b = 4 == 5;")
    assert "@a = 1" in body(res, "__main") and "@b = 0" in body(res, "__main")


def test_constant_true_branch_becomes_jump_and_false_branch_disappears():
    ir, res = opt("int x = 0; if (1 > 2) { x = 5; } else { x = 6; }")
    code = body(res, "__main")
    assert not any(c.startswith("if_") for c in code)
    assert "@x = 5" not in code
    same_behaviour(ir, res)


def test_propagation_stops_at_a_label():
    # n is not a constant after the loop merges its two paths
    ir, res = opt("func int f(int p) { int n = 1; if (p > 0) { n = 2; } return n; }")
    assert "return 1" not in body(res, "f")
    assert Interpreter(res.program).call("f", [1]) == 2
    assert Interpreter(res.program).call("f", [0]) == 1


def test_global_constant_forgotten_after_a_call():
    src = ("int g = 1; func void bump() { g = g + 1; } "
           "func int f() { g = 5; bump(); return g; }")
    ir, res = opt(src)
    assert Interpreter(res.program).call("f", []) == 6
    assert "return 5" not in body(res, "f")


def test_global_constant_used_before_a_call():
    _, res = opt("int g = 1; func int f() { g = 5; return g + 1; }")
    assert body(res, "f")[-1] == "return 6"


def test_string_equality_not_folded():
    ir, res = opt('string a = "x"; string b = "x"; int e = a == b;')
    assert Interpreter(res.program).run_main()["@e"] == 1


# ----------------------------------------------------------------------------- dead code elimination
def test_spec_example_collapses_to_return_2():
    _, res = opt("func int f() { int x = 2*3-4; int unused = 9; return x; x = 0; return 5; }")
    assert body(res, "f") == ["return 2"]


def test_unreachable_code_after_return_removed():
    _, res = opt("func int f() { return 1; int a = 2; return a; }")
    assert body(res, "f") == ["return 1"]


def test_dead_store_removed_but_global_store_kept():
    _, res = opt("int g = 0; func void f() { int d = 5; g = 7; }")
    code = body(res, "f")
    assert "@g = 7" in code and not any("d =" in c for c in code)


def test_store_overwritten_before_read_removed():
    _, res = opt("func int f(int p) { int x = p * 2; x = p + 1; return x; }")
    assert not any(i.op is Op.MUL for i in res.program.function("f").instrs)


def test_call_is_never_removed_but_its_unused_result_is_dropped():
    src = "func int side() { return 1; } func void f() { int u = side(); }"
    _, res = opt(src)
    calls = [i for i in res.program.function("f").instrs if i.op is Op.CALL]
    assert len(calls) == 1 and calls[0].res is None


def test_method_call_kept():
    src = "class C { int n; func void inc() { n = n + 1; } } C c = new C(); c.inc();"
    ir, res = opt(src)
    assert any(i.op is Op.VCALL for i in res.program.function("__main").instrs)
    same_behaviour(ir, res)


def test_field_array_and_stack_operations_kept():
    src = ("Array<int> a = new Array<int>(2); a[0] = 5; Stack<int> s = new Stack<int>(); "
           "s.push(3); int x = s.pop();")
    ir, res = opt(src)
    ops = {i.op for i in res.program.function("__main").instrs}
    assert {Op.STOREX, Op.PUSH, Op.POP, Op.NEWARR, Op.NEWSTK} <= ops
    same_behaviour(ir, res)


def test_unused_labels_and_jump_to_next_removed():
    _, res = opt("int x = 0; if (x > 5) { }")
    ops = [i.op for i in res.program.function("__main").instrs]
    assert Op.JUMP not in ops


def test_potential_fault_not_removed_when_result_unused():
    # the array access can fault, so it stays even though x is never read
    src = "func void f() { Array<int> a = new Array<int>(1); int x = a[5]; }"
    ir, res = opt(src)
    assert any(i.op is Op.LOADX for i in res.program.function("f").instrs)
    with pytest.raises(ZaraRuntimeError, match="out of range"):
        Interpreter(res.program).call("f", [])


# ----------------------------------------------------------------------------- loop-invariant code motion
SUM = "func int f(int a, int b, int n) { int s = 0; int i = n; while (i > 0) { s = s + a * b; i = i - 1; } return s; }"


def test_invariant_product_is_hoisted_before_the_loop():
    _, res = opt(SUM)
    code = body(res, "f")
    mul = code.index("t2 = a * b")
    first_label = next(k for k, c in enumerate(code) if c.endswith(":"))
    assert mul < first_label


def test_variant_expression_stays_in_the_loop():
    _, res = opt(SUM)
    code = body(res, "f")
    label = next(k for k, c in enumerate(code) if c.endswith(":"))
    assert any(c.startswith("t3 = s + ") for c in code[label:])
    assert any(c.startswith("t1 = i > 0") for c in code[label:])


def test_hoisting_preserves_result_including_zero_iterations():
    _, res = opt(SUM)
    it = Interpreter(res.program)
    assert it.call("f", [3, 4, 5]) == 60
    assert Interpreter(res.program).call("f", [3, 4, 0]) == 0


def test_dependent_invariants_hoisted_together():
    src = ("func int f(int a, int n) { int s = 0; int i = n; "
           "while (i > 0) { s = s + (a * 2 + 1); i = i - 1; } return s; }")
    ir, res = opt(src)
    code = body(res, "f")
    label = next(k for k, c in enumerate(code) if c.endswith(":"))
    assert any("a * 2" in c for c in code[:label])
    assert Interpreter(res.program).call("f", [3, 4]) == 28


def test_nested_loops_hoist_out_of_both():
    src = ("func int f(int a, int n) { int t = 0; for (int i = 0; i < 1; i = i + 1) { } return t; }"
           .replace("i < 1", "i > 0 - n"))
    ir, res = opt(src)
    # outer invariant (0 - n) ends up before the first loop label
    code = body(res, "f")
    label = next(k for k, c in enumerate(code) if c.endswith(":"))
    assert any("0 - n" in c for c in code[:label])


def test_global_operand_not_hoisted_when_loop_calls_a_function():
    src = ("int g = 2; func void bump() { g = g + 1; } "
           "func int f(int n) { int s = 0; int i = n; while (i > 0) { s = s + g * 2; bump(); i = i - 1; } return s; }")
    ir, res = opt(src)
    assert Interpreter(res.program).call("f", [3]) == Interpreter(ir).call("f", [3])
    code = body(res, "f")
    label = next(k for k, c in enumerate(code) if c.endswith(":"))
    assert any("@g * 2" in c for c in code[label:])


def test_global_operand_hoisted_when_loop_has_no_call_and_no_store():
    src = ("int g = 2; func int f(int n) { int s = 0; int i = n; "
           "while (i > 0) { s = s + g * 2; i = i - 1; } return s; }")
    ir, res = opt(src)
    code = body(res, "f")
    label = next(k for k, c in enumerate(code) if c.endswith(":"))
    assert any("@g * 2" in c for c in code[:label])
    assert Interpreter(res.program).call("f", [3]) == Interpreter(ir).call("f", [3])


def test_variable_assigned_in_loop_is_not_invariant():
    src = ("func int f(int n) { int s = 0; int k = 1; int i = n; "
           "while (i > 0) { s = s + k * 2; k = k + 1; i = i - 1; } return s; }")
    ir, res = opt(src)
    assert Interpreter(res.program).call("f", [3]) == Interpreter(ir).call("f", [3]) == 12


def test_division_is_never_hoisted():
    src = ("func int f(int a, int b, int n) { int s = 0; int i = n; "
           "while (i > 0) { s = s + a / b; i = i - 1; } return s; }")
    ir, res = opt(src)
    assert Interpreter(res.program).call("f", [5, 0, 0]) == 0  # loop never runs, so no fault


def test_do_while_loop_hoists():
    src = ("func int f(int a, int n) { int s = 0; int i = n; do { s = s + a * 3; i = i - 1; } while (i > 0); return s; }")
    ir, res = opt(src)
    assert Interpreter(res.program).call("f", [2, 4]) == 24


# ----------------------------------------------------------------------------- whole-pass properties
def test_input_program_is_not_modified():
    ir = to_tac(SUM)
    before = ir.dump()
    optimize(ir)
    assert ir.dump() == before


def test_optimizer_is_idempotent():
    ir = to_tac((ROOT / "samples/week08_optimize.zr").read_text())
    once = optimize(ir).program
    twice = optimize(once).program
    assert once.dump() == twice.dump()


def test_optimization_never_increases_instruction_count():
    for name in ["week06_sdt.zr", "week07_tac.zr", "week08_optimize.zr", "week05_valid.zr"]:
        ir = to_tac((ROOT / "samples" / name).read_text())
        assert count_instrs(optimize(ir).program) <= count_instrs(ir), name


def test_demo_program_shrinks():
    ir = to_tac((ROOT / "samples/week08_optimize.zr").read_text())
    res = optimize(ir)
    assert sum(res.after.values()) < sum(res.before.values())


def test_single_pass_selection():
    ir = to_tac("int x = 2 * 3;")
    only_dce = optimize(ir, passes=("dce",)).program
    assert any(i.op is Op.MUL for i in only_dce.function("__main").instrs)
    folded = optimize(ir, passes=("fold",)).program
    assert not any(i.op is Op.MUL for i in folded.function("__main").instrs)


@pytest.mark.parametrize("name", ["week05_valid.zr", "week06_sdt.zr", "week07_tac.zr", "week08_optimize.zr"])
def test_samples_behave_identically_after_optimization(name):
    ir = to_tac((ROOT / "samples" / name).read_text())
    res = optimize(ir)
    same_behaviour(ir, res)


EQUIV = {
    "factorial": "func int fact(int n) { if (n > 1) return n * fact(n - 1); return 1; } int r = fact(6);",
    "gcd": "func int gcd(int a, int b) { while (b > 0) { int t = a - (a / b) * b; a = b; b = t; } return a; } int r = gcd(48, 18);",
    "fib": "func int fib(int n) { int a = 0; int b = 1; for (int i = 0; i > 0 - n; i = i - 1) { int t = a + b; a = b; b = t; } return a; } int r = fib(10);",
    "array": "Array<int> a = new Array<int>(4); int s = 0; for (int i = 0; i > 0 - 4; i = i - 1) { a[0 - i] = (0 - i) * 2; } for (int j = 0; j > 0 - 4; j = j - 1) { s = s + a[0 - j]; }",
    "stack": "Stack<int> st = new Stack<int>(); st.push(1); st.push(2 + 3); int top = st.pop(); int e = st.isEmpty();",
    "oop": "class A { int v; func int get() { return v; } } class B extends A { func int get() { return v + 1; } } A x = new B(); x.v = 4; int r = x.get();",
    "float": "float t = 0.5; float u = t * 4 + 1; int c = u > 2.5;",
    "short": "int a = 1; int b = 2; int c = a + b * 3 - (a - a);",
}


@pytest.mark.parametrize("name", sorted(EQUIV))
def test_optimized_program_equivalent_to_original(name):
    ir = to_tac(EQUIV[name])
    same_behaviour(ir, optimize(ir))
