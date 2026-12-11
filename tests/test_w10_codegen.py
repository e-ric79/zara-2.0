"""Week 10: ZIS target code generation. Listings are compared with expected text and statically validated;
they are never executed."""
from pathlib import Path

import pytest

from tests.helpers import to_tac
from zara.codegen_zis import CodegenError, frame_for, generate, validate_listing
from zara.optimizer import optimize

ROOT = Path(__file__).resolve().parent.parent


def asm(src: str, **kw) -> str:
    return generate(to_tac(src), **kw)


def fn_lines(text: str, name: str) -> list[str]:
    lines = text.splitlines()
    start = lines.index(f"{name}:")
    out = []
    for ln in lines[start + 1:]:
        if ln and not ln.startswith(" ") and ln.endswith(":") and ".L" not in ln:
            break
        out.append(ln.strip())
    return [x for x in out if x]


# ----------------------------------------------------------------------------- golden listings
def test_golden_function_with_arithmetic():
    text = asm("func int f(int a, int b) { return a * b + 1; }")
    assert fn_lines(text, "f") == [
        "ENTER 2",
        "LD R0, [FP+2]", "LD R1, [FP+3]", "MUL R2, R0, R1", "ST [FP+4], R2",
        "LD R0, [FP+4]", "LDI R1, 1", "ADD R2, R0, R1", "ST [FP+5], R2",
        "LD R0, [FP+5]", "RET",
    ]


def test_golden_global_assignment_and_constant():
    text = asm("int x = 7;")
    assert fn_lines(text, "__main") == ["ENTER 0", "LDI R0, 7", "STG x, R0", "RET"]
    assert ".global x" in text and text.startswith(".entry __main")


def test_golden_if_else_with_labels_prefixed_by_function_name():
    text = asm("func int f(int n) { if (n > 0) return 1; else return 2; }")
    body = fn_lines(text, "f")
    assert "JZ R0, f.L1" in body and "JMP f.L2" in body
    assert "f.L1:" in text and "f.L2:" in text


def test_golden_call_pushes_arguments_then_calls():
    text = asm("func int g(int a, int b) { return a - b; } int r = g(5, 3);")
    assert fn_lines(text, "__main") == [
        "ENTER 1", "LDI R0, 5", "PUSH R0", "LDI R0, 3", "PUSH R0", "CALL g, 2",
        "ST [FP+2], R0", "LD R0, [FP+2]", "STG r, R0", "RET",
    ]


def test_every_function_ends_with_ret():
    text = asm("func void f() { int a = 1; } int x = 1;")
    for name in ("f", "__main"):
        assert fn_lines(text, name)[-1] == "RET"


# ----------------------------------------------------------------------------- frame layout
def test_frame_layout_params_first_then_locals_in_order_of_appearance():
    fn = to_tac("func int f(int a, int b) { int c = a + b; return c; }").function("f")
    fr = frame_for(fn)
    assert fr.slots["a"] == 2 and fr.slots["b"] == 3
    assert list(fr.slots)[:2] == ["a", "b"] and fr.n_params == 2
    assert fr.slots["t1"] == 4 and fr.slots["c"] == 5
    assert fr.n_locals == len(fr.slots) - 2


def test_enter_reserves_exactly_the_locals_and_temporaries():
    text = asm("func int f(int a) { int c = a + 1; return c; }")
    assert fn_lines(text, "f")[0] == "ENTER 2"


def test_no_instruction_touches_the_saved_fp_or_return_address():
    text = asm((ROOT / "samples/week10_codegen.zr").read_text())
    assert "[FP+0]" not in text and "[FP+1]" not in text


def test_method_receiver_is_first_parameter_slot():
    text = asm("class C { int n; func int get() { return n; } }")
    assert fn_lines(text, "C.get")[1:3] == ["LD R0, [FP+2]", "LDF R1, R0, 1"]


# ----------------------------------------------------------------------------- instruction selection
def test_float_operations_use_float_instructions():
    text = asm("float a = 1.5; float b = a * 2 + 0.5; int c = b > a;")
    for mn in ("FMUL", "FADD", "FGT", "ITOF"):
        assert mn in text
    assert "\n    MUL " not in text


def test_float_negate_and_int_negate():
    text = asm("float f = 1.5; float g = -f; int i = 3; int j = -i;")
    assert "FNEG" in text and "    NEG " in text


def test_string_equality_uses_seq_and_string_table():
    text = asm('string s = "hi"; int e = s == "hi";')
    assert "SEQ" in text and '.string str0 "hi"' in text and "LDS R0, str0" in text


def test_identical_string_literals_share_one_table_entry():
    text = asm('string a = "x"; string b = "x"; string c = "y";')
    assert text.count(".string") == 2


def test_string_with_escapes_in_table():
    text = asm('string s = "a\\nb";')
    assert '.string str0 "a\\nb"' in text


def test_reference_equality_uses_eq():
    text = asm("class C { } C a = new C(); C b = a; int e = a == b;")
    assert "    EQ R2" in text and "FEQ" not in text and "SEQ" not in text


def test_object_creation_field_access_and_store():
    text = asm("class P { int a; int b; } P p = new P(); p.b = 4; int x = p.b;")
    assert "NEWOBJ R0, P" in text and "STF R0, 2, R1" in text and "LDF R1, R0, 2" in text


def test_inherited_field_uses_base_class_offset():
    text = asm("class A { int x; } class B extends A { int y; } B b = new B(); b.x = 1; b.y = 2;")
    assert "STF R0, 1, R1" in text and "STF R0, 2, R1" in text


def test_virtual_call_uses_vtable_slot_of_the_static_class():
    text = asm("class A { func int f() { return 1; } func int g() { return 2; } } "
               "class B extends A { func int g() { return 3; } } A a = new B(); int r = a.g();")
    assert "VCALL 1, 1    ; A.g" in text
    assert ".vtable A: A.f, A.g" in text and ".vtable B: A.f, B.g" in text


def test_array_and_stack_instructions():
    text = asm("Array<int> a = new Array<int>(3); a[1] = 2; int x = a[1]; "
               "Stack<int> s = new Stack<int>(); s.push(1); int y = s.peek(); int z = s.pop(); int e = s.isEmpty();")
    for mn in ("NEWARR", "STX", "LDX", "NEWSTK", "SPUSH", "SPEEK", "SPOP", "SEMPTY"):
        assert mn in text


def test_void_call_has_no_result_store():
    text = asm("func void f() { } f();")
    body = fn_lines(text, "__main")
    assert "CALL f, 0" in body and body[body.index("CALL f, 0") + 1] == "RET"


def test_annotation_adds_tac_comments():
    text = asm("int x = 2 + 3;", annotate=True)
    assert "; t1 = 2 + 3" in text and "; @x = t1" in text


def test_unsupported_string_arithmetic_is_rejected_not_miscompiled():
    from zara.tac import IRFunction, IRProgram, Op, StrLit, TACInstr
    ir = to_tac("int x = 1;")
    ir.functions.insert(0, IRFunction("bad", [], [TACInstr(Op.ADD, StrLit("a"), StrLit("b"), "t1", "string")]))
    with pytest.raises(CodegenError):
        generate(ir)


# ----------------------------------------------------------------------------- whole listings are well formed
SAMPLES = ["week05_valid.zr", "week06_sdt.zr", "week07_tac.zr", "week08_optimize.zr", "week09_oop.zr", "week10_codegen.zr"]


@pytest.mark.parametrize("name", SAMPLES)
def test_sample_listing_is_well_formed(name):
    assert validate_listing(asm((ROOT / "samples" / name).read_text())) == []


@pytest.mark.parametrize("name", SAMPLES)
def test_optimized_sample_listing_is_well_formed_and_not_longer(name):
    ir = to_tac((ROOT / "samples" / name).read_text())
    plain = generate(ir)
    better = generate(optimize(ir).program)
    assert validate_listing(better) == []
    assert len(better.splitlines()) <= len(plain.splitlines())


def test_generation_is_deterministic():
    src = (ROOT / "samples/week10_codegen.zr").read_text()
    assert asm(src) == asm(src)


# ----------------------------------------------------------------------------- the checker itself
def test_checker_rejects_unknown_instruction():
    assert any("unknown instruction" in p for p in validate_listing(".entry m\nm:\n    ENTER 0\n    FOO R0\n"))


def test_checker_rejects_wrong_operand_count():
    assert any("operand" in p for p in validate_listing(".entry m\nm:\n    ENTER 0\n    ADD R0, R1\n"))


def test_checker_rejects_undefined_jump_target_and_callee():
    probs = validate_listing(".entry m\nm:\n    ENTER 0\n    JMP m.L9\n    CALL nope, 0\n    RET\n")
    assert any("undefined label" in p for p in probs) and any("undefined function" in p for p in probs)


def test_checker_rejects_missing_entry_and_slot_overlap():
    assert any(".entry" in p for p in validate_listing("m:\n    ENTER 0\n    RET\n"))
    assert any("overlaps" in p for p in validate_listing(".entry m\nm:\n    ENTER 0\n    LD R0, [FP+1]\n    RET\n"))


def test_checker_rejects_undeclared_global_and_string():
    probs = validate_listing(".entry m\nm:\n    ENTER 0\n    LDG R0, nope\n    LDS R0, str9\n    RET\n")
    assert any("global" in p for p in probs) and any("string" in p for p in probs)
