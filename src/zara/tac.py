"""Three-address code: instruction format, functions and the textual dump (section D)."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Union

from zara.semantic import ClassInfo, SemanticInfo
from zara.types import Type


class Op(Enum):
    ADD = "+"
    SUB = "-"
    MUL = "*"
    DIV = "/"
    GT = ">"
    EQ = "=="
    NEG = "neg"
    I2F = "i2f"
    COPY = "copy"
    LABEL = "label"
    JUMP = "goto"
    IF_TRUE = "if_true"
    IF_FALSE = "if_false"
    PARAM = "param"
    CALL = "call"
    VCALL = "vcall"
    RETURN = "return"
    NEW = "new"
    LOADF = "loadf"
    STOREF = "storef"
    NEWARR = "newarr"
    LOADX = "loadx"
    STOREX = "storex"
    NEWSTK = "newstk"
    PUSH = "push"
    POP = "pop"
    PEEK = "peek"
    ISEMPTY = "isempty"


BINARY_OPS = {Op.ADD, Op.SUB, Op.MUL, Op.DIV, Op.GT, Op.EQ}


@dataclass(frozen=True)
class StrLit:
    text: str

    def __str__(self) -> str:
        return '"' + self.text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t") + '"'


Operand = Union[str, int, float, StrLit, None]


@dataclass
class TACInstr:
    """A quadruple (op, a1, a2, res) plus a type tag.

    For the store instructions STOREF and STOREX the value being stored is held in `res`.
    """
    op: Op
    a1: Operand = None
    a2: Operand = None
    res: Operand = None
    ty: str | None = None  # "int" | "float" | "string" | "ref" where the operation depends on it

    def __str__(self) -> str:
        o = self.op
        a1, a2, r = self.a1, self.a2, self.res
        if o in BINARY_OPS:
            return f"{r} = {a1} {o.value} {a2}"
        simple = {
            Op.NEG: f"{r} = -{a1}", Op.I2F: f"{r} = i2f {a1}", Op.COPY: f"{r} = {a1}",
            Op.LABEL: f"{a1}:", Op.JUMP: f"goto {a1}", Op.IF_TRUE: f"if_true {a1} goto {a2}",
            Op.IF_FALSE: f"if_false {a1} goto {a2}", Op.PARAM: f"param {a1}",
            Op.NEW: f"{r} = new {a1}", Op.LOADF: f"{r} = {a1}.{a2}", Op.STOREF: f"{a1}.{a2} = {r}",
            Op.NEWARR: f"{r} = newarr {a1}, {a2}", Op.LOADX: f"{r} = {a1}[{a2}]",
            Op.STOREX: f"{a1}[{a2}] = {r}", Op.NEWSTK: f"{r} = newstk {a1}", Op.PUSH: f"push {a1}, {a2}",
            Op.POP: f"{r} = pop {a1}", Op.PEEK: f"{r} = peek {a1}", Op.ISEMPTY: f"{r} = isempty {a1}",
        }
        if o in simple:
            return simple[o]
        if o in (Op.CALL, Op.VCALL):
            prefix = f"{r} = " if r is not None else ""
            return f"{prefix}{o.value} {a1}, {a2}"
        if o is Op.RETURN:
            return "return" if a1 is None else f"return {a1}"
        raise ValueError(o)  # pragma: no cover


@dataclass
class IRFunction:
    name: str
    params: list[str]
    instrs: list[TACInstr] = field(default_factory=list)

    def dump(self) -> str:
        lines = [f"{self.name}({', '.join(self.params)}):"]
        for i in self.instrs:
            lines.append(str(i) if i.op is Op.LABEL else f"    {i}")
        return "\n".join(lines)


@dataclass
class IRProgram:
    functions: list[IRFunction]
    classes: dict[str, ClassInfo]
    globals: list[tuple[str, Type]]
    info: SemanticInfo

    def function(self, name: str) -> IRFunction:
        for f in self.functions:
            if f.name == name:
                return f
        raise KeyError(name)

    def dump(self) -> str:
        return "\n\n".join(f.dump() for f in self.functions)


def count_instrs(prog: IRProgram) -> int:
    return sum(len(f.instrs) for f in prog.functions)
