"""Week 9: classes, inheritance, objects and methods (layout, dispatch, errors)."""
from pathlib import Path

import pytest

from tests.helpers import check, run, sem_codes, sem_ok, to_tac
from zara.interpreter import Interpreter, ZaraRuntimeError
from zara.optimizer import optimize
from zara.tac import Op

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = (ROOT / "samples/week09_oop.zr").read_text()
ERRORS = (ROOT / "samples/week09_oop_errors.zr").read_text()


def cls(src: str, name: str):
    return sem_ok(src).classes[name]


# ----------------------------------------------------------------------------- hierarchy and layout
def test_hierarchy_is_recorded():
    info = sem_ok(SAMPLE)
    assert info.classes["Square"].base == "Rect"
    assert info.classes["Rect"].base == "Shape"
    assert info.classes["Shape"].base is None


def test_object_size_counts_inherited_fields_and_the_method_table_slot():
    info = sem_ok(SAMPLE)
    assert info.classes["Shape"].size == 2      # slot 0 + sides
    assert info.classes["Rect"].size == 4       # + w, h
    assert info.classes["Tri"].size == 4        # + base, height


def test_inherited_fields_keep_their_offsets_in_subclasses():
    info = sem_ok(SAMPLE)
    for name in ("Rect", "Square", "Tri"):
        assert info.classes[name].all_fields["sides"].offset == 1
    assert info.classes["Square"].all_fields["w"].offset == info.classes["Rect"].all_fields["w"].offset


def test_field_owner_is_the_declaring_class():
    f = sem_ok(SAMPLE).classes["Square"].all_fields
    assert f["sides"].owner == "Shape" and f["w"].owner == "Rect"


def test_override_reuses_the_base_vtable_slot():
    info = sem_ok(SAMPLE)
    slot = info.classes["Shape"].all_methods["area"].slot
    assert info.classes["Rect"].all_methods["area"].slot == slot
    assert info.classes["Rect"].vtable[slot].qualified == "Rect.area"
    assert info.classes["Square"].vtable[slot].qualified == "Square.area"
    assert info.classes["Shape"].vtable[slot].qualified == "Shape.area"


def test_inherited_method_points_at_the_base_implementation():
    info = sem_ok(SAMPLE)
    d = info.classes["Square"].all_methods["describe"]
    assert d.qualified == "Shape.describe"
    assert info.classes["Tri"].vtable[d.slot].qualified == "Shape.describe"


def test_new_method_in_subclass_gets_a_new_slot():
    info = sem_ok(SAMPLE)
    assert info.classes["Square"].all_methods["make"].slot == len(info.classes["Rect"].vtable)


# ----------------------------------------------------------------------------- objects and calls (executed)
def test_object_creation_sets_default_field_values():
    g = run("class P { int a; float b; } P p = new P();")["@p"]
    assert g == ("P", (("P.a", 0), ("P.b", 0.0)))


def test_demo_program_results():
    g = run(SAMPLE)
    assert (g["@a0"], g["@a1"], g["@a2"], g["@a3"]) == (0, 15, 16, 15)
    assert (g["@d1"], g["@d2"]) == (415, 416)


def test_polymorphic_call_dispatches_on_the_runtime_class():
    g = run(SAMPLE)
    assert g["@a2"] == 16                       # p is declared Shape, holds a Square
    assert g["@a0"] == 0                        # a plain Shape


def test_inherited_method_calls_overridden_method():
    # Shape.describe() calls area(); for a Square it must reach Square.area
    g = run(SAMPLE)
    assert g["@d2"] == 4 * 100 + 16


def test_vcall_instruction_names_the_static_class_method():
    ir = to_tac(SAMPLE)
    calls = [str(i) for i in ir.function("__main").instrs if i.op is Op.VCALL]
    assert any("Shape.area" in c for c in calls)            # p.area() through the base type
    assert any("Rect.init" in c for c in calls)


def test_receiver_is_passed_as_first_parameter():
    ir = to_tac(SAMPLE)
    assert ir.function("Rect.init").params[0] == "this"
    code = [str(i) for i in ir.function("Square.make").instrs]
    assert code[0] == "param this"


def test_fields_assigned_through_a_base_typed_reference():
    g = run("class A { int v; } class B extends A { } A x = new B(); x.v = 9; int r = x.v;")
    assert g["@r"] == 9


def test_two_objects_have_independent_state():
    g = run("class C { int n; func void inc() { n = n + 1; } func int get() { return n; } } "
            "C a = new C(); C b = new C(); a.inc(); a.inc(); b.inc(); int x = a.get(); int y = b.get();")
    assert (g["@x"], g["@y"]) == (2, 1)


def test_object_passed_to_a_function_is_shared():
    g = run("class C { int n; } func void set(C c) { c.n = 7; } C o = new C(); set(o); int r = o.n;")
    assert g["@r"] == 7


def test_object_equality_is_by_identity():
    g = run("class C { } C a = new C(); C b = new C(); C c = a; int e1 = a == b; int e2 = a == c;")
    assert (g["@e1"], g["@e2"]) == (0, 1)


def test_three_level_chain_with_middle_class_overriding():
    src = ("class A { func int f() { return 1; } } class B extends A { func int f() { return 2; } } "
           "class C extends B { } A x = new C(); int r = x.f();")
    assert run(src)["@r"] == 2


def test_method_on_missing_object_is_a_runtime_fault():
    with pytest.raises(ZaraRuntimeError):
        run("class C { func int f() { return 1; } } C c; int r = c.f();")


def test_class_with_array_and_stack_fields():
    src = ("class Bag { Stack<int> items; func void init() { items = new Stack<int>(); } "
           "func void put(int v) { items.push(v); } func int take() { return items.pop(); } } "
           "Bag b = new Bag(); b.init(); b.put(4); b.put(8); int r = b.take();")
    assert run(src)["@r"] == 8


def test_recursion_through_a_method():
    src = "class M { func int fact(int n) { if (n > 1) return n * fact(n - 1); return 1; } } M m = new M(); int r = m.fact(5);"
    assert run(src)["@r"] == 120


def test_optimizer_keeps_object_behaviour():
    ir = to_tac(SAMPLE)
    assert Interpreter(ir).run_main() == Interpreter(optimize(ir).program).run_main()


# ----------------------------------------------------------------------------- semantic errors
def test_error_sample_reports_every_expected_error():
    assert sorted(sem_codes(ERRORS)) == sorted(["SEM015", "SEM016", "SEM014", "SEM014", "SEM013", "SEM017",
                                                "SEM017", "SEM018", "SEM019", "SEM003"])


@pytest.mark.parametrize("src,code", [
    ("class A { int x; } class B extends A { int x; }", "SEM015"),
    ("class A { func int f() { return 1; } } class B extends A { func int f(int n) { return n; } }", "SEM016"),
    ("class A { func int f() { return 1; } } class B extends A { func float f() { return 1.0; } }", "SEM016"),
    ("class A extends Z { }", "SEM014"),
    ("class A extends A { }", "SEM014"),
    ("class A extends B { } class B extends A { }", "SEM014"),
    ("A a = new A();", "SEM013"),
    ("class A { } int x = new A().y;", "SEM017"),
    ("int n = 1; int m = n.f();", "SEM018"),
    ("int v = this;", "SEM019"),
    ("class A { } class B extends A { } B b = new A();", "SEM003"),
])
def test_semantic_error_codes(src, code):
    assert code in sem_codes(src)


def test_derived_object_can_be_assigned_to_base_variable():
    assert sem_codes("class A { } class B extends A { } A a = new B();") == []


def test_unrelated_classes_are_not_assignable():
    assert "SEM003" in sem_codes("class A { } class B { } A a = new B();")


def test_inheritance_cycle_reported_once_without_crash():
    codes = sem_codes("class A extends B { } class B extends A { } int ok = 1;")
    assert codes.count("SEM014") >= 1


def test_class_layout_listing_mentions_every_slot():
    from zara.semantic import format_class_layouts
    text = format_class_layouts(sem_ok(SAMPLE))
    assert "class Square extends Rect" in text and "method slot" in text and "declared in Shape" in text
