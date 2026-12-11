"""ZIS target code generator (Week 10): TAC -> textual register-machine listing.

ZIS (section F of the specification, proposed decision D10) is written as text.  The generator is a plain
template translation: every variable and temporary lives in a frame slot, and each TAC instruction loads
its operands into registers R0-R2, computes, and stores the result.  Listings are checked by
`validate_listing` and by golden tests; they are NOT assembled or executed.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from zara.optimizer import defs, use_fields
from zara.tac import BINARY_OPS, IRFunction, IRProgram, Op, StrLit, TACInstr

# mnemonic -> number of operands
ISA: dict[str, int] = {
    "LDI": 2, "LDS": 2, "LD": 2, "ST": 2, "LDG": 2, "STG": 2, "MOV": 2,
    "ADD": 3, "SUB": 3, "MUL": 3, "DIV": 3, "NEG": 2,
    "FADD": 3, "FSUB": 3, "FMUL": 3, "FDIV": 3, "FNEG": 2, "ITOF": 2,
    "GT": 3, "EQ": 3, "FGT": 3, "FEQ": 3, "SEQ": 3,
    "JMP": 1, "JZ": 2, "JNZ": 2,
    "ENTER": 1, "PUSH": 1, "CALL": 2, "VCALL": 2, "RET": 0,
    "NEWOBJ": 2, "LDF": 3, "STF": 3,
    "NEWARR": 2, "LDX": 3, "STX": 3,
    "NEWSTK": 1, "SPUSH": 2, "SPOP": 2, "SPEEK": 2, "SEMPTY": 2,
}
JUMPS = {"JMP", "JZ", "JNZ"}

_INT_OP = {Op.ADD: "ADD", Op.SUB: "SUB", Op.MUL: "MUL", Op.DIV: "DIV", Op.GT: "GT", Op.EQ: "EQ"}
_FLT_OP = {Op.ADD: "FADD", Op.SUB: "FSUB", Op.MUL: "FMUL", Op.DIV: "FDIV", Op.GT: "FGT", Op.EQ: "FEQ"}


class CodegenError(Exception):
    pass


@dataclass
class Frame:
    slots: dict[str, int]
    n_params: int

    @property
    def n_locals(self) -> int:
        return len(self.slots) - self.n_params


def frame_for(fn: IRFunction) -> Frame:
    """[FP+0] saved FP, [FP+1] return address, parameters from [FP+2], then locals/temps by first appearance."""
    slots: dict[str, int] = {}
    for p in fn.params:
        slots[p] = 2 + len(slots)
    n_params = len(slots)
    for ins in fn.instrs:
        names = [getattr(ins, f) for f in use_fields(ins)] + [defs(ins)]
        for n in names:
            if isinstance(n, str) and not n.startswith("@") and n not in slots:
                slots[n] = 2 + len(slots)
    return Frame(slots, n_params)


@dataclass
class Generator:
    prog: IRProgram
    annotate: bool = False
    strings: dict[str, int] = field(default_factory=dict)
    out: list[str] = field(default_factory=list)

    # ---- helpers
    def emit(self, text: str) -> None:
        self.out.append("    " + text)

    def string_id(self, s: StrLit) -> str:
        if s.text not in self.strings:
            self.strings[s.text] = len(self.strings)
        return f"str{self.strings[s.text]}"

    def load(self, reg: str, x: object, fr: Frame) -> None:
        if isinstance(x, StrLit):
            self.emit(f"LDS {reg}, {self.string_id(x)}")
        elif isinstance(x, bool):
            raise CodegenError("unexpected boolean operand")
        elif isinstance(x, (int, float)):
            self.emit(f"LDI {reg}, {x!r}")
        elif isinstance(x, str) and x.startswith("@"):
            self.emit(f"LDG {reg}, {x[1:]}")
        elif isinstance(x, str):
            self.emit(f"LD {reg}, [FP+{fr.slots[x]}]")
        else:
            raise CodegenError(f"cannot load operand {x!r}")

    def store(self, x: object, reg: str, fr: Frame) -> None:
        if not isinstance(x, str):
            raise CodegenError(f"cannot store into {x!r}")
        if x.startswith("@"):
            self.emit(f"STG {x[1:]}, {reg}")
        else:
            self.emit(f"ST [FP+{fr.slots[x]}], {reg}")

    def label(self, fn: IRFunction, name: object) -> str:
        return f"{fn.name}.{name}"

    def field_offset(self, qualified: str) -> int:
        owner, name = qualified.split(".", 1)
        return self.prog.classes[owner].all_fields[name].offset

    # ---- one TAC instruction
    def instr(self, fn: IRFunction, ins: TACInstr, fr: Frame) -> None:
        o, a1, a2, r = ins.op, ins.a1, ins.a2, ins.res
        if self.annotate and o is not Op.LABEL:
            self.out.append(f"    ; {ins}")
        if o is Op.LABEL:
            self.out.append(f"{self.label(fn, a1)}:")
        elif o in BINARY_OPS:
            if ins.ty == "string":
                if o is not Op.EQ:
                    raise CodegenError(f"string operation {o.value} is not supported")
                mn = "SEQ"
            elif ins.ty == "float":
                mn = _FLT_OP[o]
            else:  # int and reference comparisons
                mn = _INT_OP[o]
            self.load("R0", a1, fr)
            self.load("R1", a2, fr)
            self.emit(f"{mn} R2, R0, R1")
            self.store(r, "R2", fr)
        elif o is Op.NEG:
            self.load("R0", a1, fr)
            self.emit(f"{'FNEG' if ins.ty == 'float' else 'NEG'} R1, R0")
            self.store(r, "R1", fr)
        elif o is Op.I2F:
            self.load("R0", a1, fr)
            self.emit("ITOF R1, R0")
            self.store(r, "R1", fr)
        elif o is Op.COPY:
            self.load("R0", a1, fr)
            self.store(r, "R0", fr)
        elif o is Op.JUMP:
            self.emit(f"JMP {self.label(fn, a1)}")
        elif o in (Op.IF_TRUE, Op.IF_FALSE):
            self.load("R0", a1, fr)
            self.emit(f"{'JNZ' if o is Op.IF_TRUE else 'JZ'} R0, {self.label(fn, a2)}")
        elif o is Op.PARAM:
            self.load("R0", a1, fr)
            self.emit("PUSH R0")
        elif o is Op.CALL:
            self.emit(f"CALL {a1}, {a2}")
            if r is not None:
                self.store(r, "R0", fr)
        elif o is Op.VCALL:
            cls, m = str(a1).split(".", 1)
            slot = self.prog.classes[cls].all_methods[m].slot
            self.emit(f"VCALL {slot}, {a2}    ; {a1}")
            if r is not None:
                self.store(r, "R0", fr)
        elif o is Op.RETURN:
            if a1 is not None:
                self.load("R0", a1, fr)
            self.emit("RET")
        elif o is Op.NEW:
            self.emit(f"NEWOBJ R0, {a1}")
            self.store(r, "R0", fr)
        elif o is Op.LOADF:
            self.load("R0", a1, fr)
            self.emit(f"LDF R1, R0, {self.field_offset(str(a2))}")
            self.store(r, "R1", fr)
        elif o is Op.STOREF:
            self.load("R0", a1, fr)
            self.load("R1", r, fr)
            self.emit(f"STF R0, {self.field_offset(str(a2))}, R1")
        elif o is Op.NEWARR:
            self.load("R0", a2, fr)
            self.emit("NEWARR R1, R0")
            self.store(r, "R1", fr)
        elif o is Op.LOADX:
            self.load("R0", a1, fr)
            self.load("R1", a2, fr)
            self.emit("LDX R2, R0, R1")
            self.store(r, "R2", fr)
        elif o is Op.STOREX:
            self.load("R0", a1, fr)
            self.load("R1", a2, fr)
            self.load("R2", r, fr)
            self.emit("STX R0, R1, R2")
        elif o is Op.NEWSTK:
            self.emit("NEWSTK R0")
            self.store(r, "R0", fr)
        elif o is Op.PUSH:
            self.load("R0", a1, fr)
            self.load("R1", a2, fr)
            self.emit("SPUSH R0, R1")
        elif o in (Op.POP, Op.PEEK, Op.ISEMPTY):
            mn = {Op.POP: "SPOP", Op.PEEK: "SPEEK", Op.ISEMPTY: "SEMPTY"}[o]
            self.load("R0", a1, fr)
            self.emit(f"{mn} R1, R0")
            self.store(r, "R1", fr)
        else:  # pragma: no cover
            raise CodegenError(f"no template for {o}")

    # ---- whole program
    def function(self, fn: IRFunction) -> None:
        fr = frame_for(fn)
        self.out.append(f"{fn.name}:")
        self.emit(f"ENTER {fr.n_locals}")
        for ins in fn.instrs:
            self.instr(fn, ins, fr)
        if not fn.instrs or fn.instrs[-1].op is not Op.RETURN:
            self.emit("RET")
        self.out.append("")

    def run(self) -> str:
        names = [f.name for f in self.prog.functions]
        if "__main" not in names:
            raise CodegenError("program has no __main")
        for f in self.prog.functions:
            self.function(f)
        head: list[str] = [".entry __main"]
        for n, _ in self.prog.globals:
            head.append(f".global {n[1:]}")
        for c in self.prog.classes.values():
            head.append(f".vtable {c.name}: " + ", ".join(m.qualified for m in c.vtable))
        for text, i in self.strings.items():
            head.append(f".string str{i} {StrLit(text)}")
        return "\n".join(head + [""] + self.out).rstrip() + "\n"


def generate(prog: IRProgram, annotate: bool = False) -> str:
    return Generator(prog, annotate).run()


# ----------------------------------------------------------------------------- listing checker
_FRAME = re.compile(r"^\[FP\+(\d+)\]$")


def validate_listing(text: str) -> list[str]:
    """Static checks only: known mnemonics, operand counts, defined labels and functions, frame bounds."""
    problems: list[str] = []
    labels: set[str] = set()
    funcs: set[str] = set()
    globals_: set[str] = set()
    strings: set[str] = set()
    tables: dict[str, int] = {}
    entry = None
    for line in text.splitlines():
        s = line.split(";")[0].rstrip() if not line.lstrip().startswith(".string") else line.strip()
        if s.startswith(".entry"):
            entry = s.split()[1]
        elif s.startswith(".global"):
            globals_.add(s.split()[1])
        elif s.startswith(".string"):
            strings.add(s.split()[1])
        elif s.startswith(".vtable"):
            nm, rest = s[len(".vtable"):].split(":", 1)
            tables[nm.strip()] = len([x for x in rest.split(",") if x.strip()])
        elif s and not s.startswith(" ") and s.endswith(":"):
            if s[:-1] in labels:
                problems.append(f"label {s[:-1]} defined twice")
            labels.add(s[:-1])
            if not re.search(r"\.L\d+$", s[:-1]):
                funcs.add(s[:-1])
    seen_enter = False
    for no, line in enumerate(text.splitlines(), 1):
        raw = line.split(";")[0].rstrip()
        s = raw.strip()
        if not s or s.startswith("."):
            continue
        if not raw.startswith(" "):
            if s.endswith(":") and not re.search(r"\.L\d+:$", s):
                seen_enter = False
            continue
        mn, _, rest = s.partition(" ")
        ops = [x.strip() for x in rest.split(",")] if rest.strip() else []
        if mn not in ISA:
            problems.append(f"line {no}: unknown instruction {mn}")
            continue
        if len(ops) != ISA[mn]:
            problems.append(f"line {no}: {mn} takes {ISA[mn]} operand(s), found {len(ops)}")
            continue
        if mn == "ENTER":
            seen_enter = True
        elif not seen_enter:
            problems.append(f"line {no}: instruction before ENTER")
        for op in ops:
            m = _FRAME.match(op)
            if m and int(m.group(1)) < 2:
                problems.append(f"line {no}: frame slot {op} overlaps the saved FP / return address")
            if re.fullmatch(r"R\d", op) and int(op[1]) > 3:
                problems.append(f"line {no}: register {op} does not exist")
        if mn in JUMPS and ops[-1] not in labels:
            problems.append(f"line {no}: jump to undefined label {ops[-1]}")
        if mn == "CALL" and ops[0] not in funcs:
            problems.append(f"line {no}: call to undefined function {ops[0]}")
        if mn in ("LDG", "STG"):
            g = ops[1] if mn == "LDG" else ops[0]
            if g not in globals_:
                problems.append(f"line {no}: undeclared global {g}")
        if mn == "LDS" and ops[1] not in strings:
            problems.append(f"line {no}: undeclared string {ops[1]}")
    if entry is None or entry not in funcs:
        problems.append("missing or undefined .entry")
    return problems
