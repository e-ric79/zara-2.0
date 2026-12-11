"""Week 7: three-address code for arithmetic, control structures, method calls; verified by execution."""
import pytest

from tests.helpers import call, run, to_tac
from zara.interpreter import Interpreter, ZaraRuntimeError
from zara.tac import Op


def lines(src: str, fn: str = "__main") -> list[str]:
    return [str(i) for i in to_tac(src).function(fn).instrs]


# ---- instruction formats ------------------------------------------------------------

def test_every_instruction_is_a_quadruple_with_a_type_tag():
    prog = to_tac("float f = 1.5 * 2.0; int i = 4 / 2; string s = \"a\"; int e = s == \"a\";")
    ops = [(i.op, i.ty) for i in prog.function("__main").instrs if i.op in (Op.MUL, Op.DIV, Op.EQ)]
    assert ops == [(Op.MUL, "float"), (Op.DIV, "int"), (Op.EQ, "string")]


def test_string_literals_are_distinct_operands():
    assert lines('string s = "hi";')[0] == '@s = "hi"'


def test_array_instructions():
    ls = lines("Array<int> a = new Array<int>(3); a[1] = 7; int x = a[1];")
    assert ls == ["t1 = newarr int, 3", "@a = t1", "@a[1] = 7", "t2 = @a[1]", "@x = t2", "return"]


def test_stack_instructions():
    ls = lines("Stack<int> s = new Stack<int>(); s.push(4); int t = s.pop(); int u = s.isEmpty();")
    assert ls == ["t1 = newstk int", "@s = t1", "push @s, 4", "t2 = pop @s", "@t = t2",
                  "t3 = isempty @s", "@u = t3", "return"]


def test_float_stack_widens_pushed_int():
    assert "t2 = i2f 3" in lines("Stack<float> s = new Stack<float>(); s.push(3);")


def test_object_creation_field_access_and_method_call_instructions():
    src = ("class Sq { int side; func int area() { return side * side; } } "
           "Sq s = new Sq(); s.side = 4; int a = s.area();")
    assert lines(src) == ["t1 = new Sq", "@s = t1", "@s.Sq.side = 4", "param @s", "t2 = vcall Sq.area, 1",
                          "@a = t2", "return"]
    assert lines(src, "Sq.area") == ["t1 = this.Sq.side", "t2 = this.Sq.side", "t3 = t1 * t2", "return t3"]
    assert to_tac(src).function("Sq.area").params == ["this"]


def test_method_call_passes_receiver_first_then_arguments():
    src = ("class C { int k; func int add(int n) { return k - (0 - n); } } C c = new C(); int r = c.add(5);")
    assert lines(src)[2:6] == ["param @c", "param 5", "t2 = vcall C.add, 2", "@r = t2"]


# ---- TAC verified by execution --------------------------------------------------------

def test_factorial_recursion():
    src = "func int fact(int n) { if (n > 1) return n * fact(n - 1); else return 1; }"
    assert [call(src, "fact", n) for n in (0, 1, 5, 10)] == [1, 1, 120, 3628800]


def test_gcd_with_while():
    src = ("func int gcd(int a, int b) { while (b > 0) { int t = b; b = a - (a / b) * b; a = t; } return a; }")
    assert call(src, "gcd", 48, 18) == 6 and call(src, "gcd", 17, 5) == 1


def test_fibonacci_iterative_for():
    src = ("func int fib(int n) { int a = 0; int b = 1; for (int i = n; i > 0; i = i - 1) "
           "{ int t = a + b; a = b; b = t; } return a; }")
    assert [call(src, "fib", n) for n in range(8)] == [0, 1, 1, 2, 3, 5, 8, 13]


def test_integer_division_truncates_toward_zero():
    g = run("int a = 7 / 2; int b = -7 / 2; int c = 7 / -2; int d = -7 / -2;")
    assert (g["@a"], g["@b"], g["@c"], g["@d"]) == (3, -3, -3, 3)


def test_float_arithmetic_and_widening():
    g = run("float a = 7 / 2.0; float b = 2; float c = b * 1.5; float d = 1 - 0.25;")
    assert (g["@a"], g["@b"], g["@c"], g["@d"]) == (3.5, 2.0, 3.0, 0.75)


def test_int_overflow_wraps_to_64_bits():
    g = run("int big = 9223372036854775807; int w = big + 1;")
    assert g["@w"] == -9223372036854775808


def test_comparisons_yield_one_or_zero():
    g = run('int a = 3 > 2; int b = 2 > 3; int c = 2 == 2; string s = "x"; int d = s == "y"; float f = 1.5; int e = f > 1;')
    assert (g["@a"], g["@b"], g["@c"], g["@d"], g["@e"]) == (1, 0, 1, 0, 1)


def test_array_sum_by_loop():
    src = ("Array<int> a = new Array<int>(4); int total = 0;"
           "for (int i = 3; i > -1; i = i - 1) { a[i] = i * 10; }"
           "for (int j = 0; 4 > j; j = j + 1) { total = total + a[j]; }")
    assert run(src)["@total"] == 60


def test_stack_reverse_order():
    src = ("Stack<int> s = new Stack<int>(); s.push(1); s.push(2); s.push(3);"
           "int a = s.pop(); int b = s.pop(); int c = s.pop(); int empty = s.isEmpty();")
    g = run(src)
    assert (g["@a"], g["@b"], g["@c"], g["@empty"]) == (3, 2, 1, 1)


def test_default_values_of_uninitialised_variables():
    g = run("int i; float f; string s;")
    assert (g["@i"], g["@f"], g["@s"]) == (0, 0.0, "")


def test_function_with_side_effect_on_global():
    src = "int count = 0; func void bump() { count = count + 1; } bump(); bump(); bump();"
    assert run(src)["@count"] == 3


def test_methods_and_fields_by_execution():
    src = ("class Acc { int total; func void add(int n) { total = total + n; } func int get() { return total; } } "
           "Acc a = new Acc(); a.add(4); a.add(6); int r = a.get();")
    assert run(src)["@r"] == 10


# ---- runtime faults are detected by the oracle ---------------------------------------

@pytest.mark.parametrize("src, text", [
    ("int z = 0; int a = 5 / z;", "division by zero"),
    ("Array<int> a = new Array<int>(2); a[2] = 1;", "out of range"),
    ("Array<int> a = new Array<int>(2); int x = a[0 - 1];", "out of range"),
    ("Stack<int> s = new Stack<int>(); int x = s.pop();", "empty stack"),
    ("func int f(int n) { return f(n + 1); } int x = f(0);", "too deep"),
    ("int i = 0; while (1) i = i + 1;", "step limit"),
])
def test_runtime_faults(src, text):
    with pytest.raises(ZaraRuntimeError, match=text):
        run(src)
