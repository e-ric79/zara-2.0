"""A small TAC interpreter used as a test oracle (decision D5).

It runs IR programs so tests can check that translation and optimization preserve
meaning. It executes TAC, not the target instruction set. Observable behaviour is the
final values of global variables and the return value of any function called directly.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from zara.tac import IRFunction, IRProgram, Op, StrLit, TACInstr
from zara.types import FLOAT, INT, STRING, Type


class ZaraRuntimeError(Exception):
    pass


@dataclass
class Obj:
    cls: str
    fields: dict[str, Any] = field(default_factory=dict)


MASK = (1 << 64) - 1


def wrap64(n: int) -> int:
    n &= MASK
    return n - (1 << 64) if n >= (1 << 63) else n


def default_for(t: Type | None) -> Any:
    if t == INT:
        return 0
    if t == FLOAT:
        return 0.0
    if t == STRING:
        return ""
    return None


def default_for_tag(tag: str | None) -> Any:
    return {"int": 0, "float": 0.0, "string": ""}.get(tag or "")


class Interpreter:
    def __init__(self, prog: IRProgram, max_steps: int = 2_000_000) -> None:
        self.prog = prog
        self.funcs = {f.name: f for f in prog.functions}
        self.labels = {f.name: {i.a1: n for n, i in enumerate(f.instrs) if i.op is Op.LABEL} for f in prog.functions}
        self.globals: dict[str, Any] = {name: default_for(t) for name, t in prog.globals}
        self.max_steps = max_steps
        self.steps = 0
        self.depth = 0

    # ---- public API -----------------------------------------------------------
    def run_main(self) -> dict[str, Any]:
        self.call("__main", [])
        return self.snapshot()

    def call(self, name: str, args: list[Any]) -> Any:
        fn = self.funcs[name]
        if len(args) != len(fn.params):
            raise ZaraRuntimeError(f"{name} expects {len(fn.params)} arguments, got {len(args)}")
        self.depth += 1
        if self.depth > 400:
            raise ZaraRuntimeError("call stack too deep")
        try:
            return self.exec(fn, dict(zip(fn.params, args)))
        finally:
            self.depth -= 1

    def snapshot(self) -> dict[str, Any]:
        return {k: self.normal(v) for k, v in self.globals.items()}

    def normal(self, v: Any, depth: int = 0) -> Any:
        if depth > 6:
            return "..."
        if isinstance(v, Obj):
            return (v.cls, tuple(sorted((k, self.normal(x, depth + 1)) for k, x in v.fields.items())))
        if isinstance(v, list):
            return [self.normal(x, depth + 1) for x in v]
        return v

    # ---- execution -------------------------------------------------------------
    def val(self, frame: dict[str, Any], x: Any) -> Any:
        if isinstance(x, StrLit):
            return x.text
        if isinstance(x, str):
            return self.globals.get(x) if x.startswith("@") else frame.get(x)
        return x

    def store(self, frame: dict[str, Any], name: str, value: Any) -> None:
        if name.startswith("@"):
            self.globals[name] = value
        else:
            frame[name] = value

    def exec(self, fn: IRFunction, frame: dict[str, Any]) -> Any:
        pending: list[Any] = []
        labels = self.labels[fn.name]
        pc = 0
        code = fn.instrs
        while pc < len(code):
            self.steps += 1
            if self.steps > self.max_steps:
                raise ZaraRuntimeError("step limit exceeded (possible infinite loop)")
            ins = code[pc]
            pc += 1
            op = ins.op
            if op is Op.LABEL:
                continue
            if op is Op.JUMP:
                pc = labels[ins.a1]
            elif op in (Op.IF_TRUE, Op.IF_FALSE):
                v = self.val(frame, ins.a1)
                if (v != 0) == (op is Op.IF_TRUE):
                    pc = labels[ins.a2]
            elif op is Op.RETURN:
                return None if ins.a1 is None else self.val(frame, ins.a1)
            elif op is Op.PARAM:
                pending.append(self.val(frame, ins.a1))
            elif op in (Op.CALL, Op.VCALL):
                n = int(ins.a2)  # type: ignore[arg-type]
                args = pending[len(pending) - n:] if n else []
                del pending[len(pending) - n:]
                target = ins.a1
                if op is Op.VCALL:
                    recv = args[0]
                    if not isinstance(recv, Obj):
                        raise ZaraRuntimeError("method call on a missing object")
                    static_cls, mname = str(ins.a1).split(".", 1)
                    slot = self.prog.classes[static_cls].all_methods[mname].slot
                    target = self.prog.classes[recv.cls].vtable[slot].qualified
                result = self.call(str(target), args)
                if ins.res is not None:
                    self.store(frame, str(ins.res), result)
            else:
                self.simple(ins, frame)
        return None

    def simple(self, ins: TACInstr, frame: dict[str, Any]) -> None:
        op, v = ins.op, self.val
        r = ins.res
        if op in (Op.ADD, Op.SUB, Op.MUL, Op.DIV, Op.GT, Op.EQ):
            a, b = v(frame, ins.a1), v(frame, ins.a2)
            if op is Op.EQ:
                out = int(a is b) if ins.ty == "ref" else int(a == b)
            elif a is None or b is None:
                raise ZaraRuntimeError("use of an uninitialised value")
            elif op is Op.GT:
                out = int(a > b)
            elif op is Op.ADD:
                out = a + b if ins.ty == "float" else wrap64(a + b)
            elif op is Op.SUB:
                out = a - b if ins.ty == "float" else wrap64(a - b)
            elif op is Op.MUL:
                out = a * b if ins.ty == "float" else wrap64(a * b)
            else:
                if b == 0:
                    raise ZaraRuntimeError("division by zero")
                if ins.ty == "float":
                    out = a / b
                else:
                    q = abs(a) // abs(b)
                    out = wrap64(-q if (a < 0) != (b < 0) else q)
            self.store(frame, str(r), out)
        elif op is Op.NEG:
            a = v(frame, ins.a1)
            self.store(frame, str(r), -a if ins.ty == "float" else wrap64(-a))
        elif op is Op.I2F:
            self.store(frame, str(r), float(v(frame, ins.a1)))
        elif op is Op.COPY:
            self.store(frame, str(r), v(frame, ins.a1))
        elif op is Op.NEW:
            cls = self.prog.classes[str(ins.a1)]
            obj = Obj(cls.name, {f"{f.owner}.{f.name}": default_for(f.type) for f in cls.all_fields.values()})
            self.store(frame, str(r), obj)
        elif op is Op.LOADF:
            self.store(frame, str(r), self.obj(v(frame, ins.a1)).fields[str(ins.a2)])
        elif op is Op.STOREF:
            self.obj(v(frame, ins.a1)).fields[str(ins.a2)] = v(frame, r)
        elif op is Op.NEWARR:
            n = v(frame, ins.a2)
            if n < 0:
                raise ZaraRuntimeError("negative array size")
            self.store(frame, str(r), [default_for_tag(str(ins.a1))] * n)
        elif op is Op.LOADX:
            arr, i = self.arr(v(frame, ins.a1)), v(frame, ins.a2)
            self.store(frame, str(r), arr[self.index(arr, i)])
        elif op is Op.STOREX:
            arr, i = self.arr(v(frame, ins.a1)), v(frame, ins.a2)
            arr[self.index(arr, i)] = v(frame, r)
        elif op is Op.NEWSTK:
            self.store(frame, str(r), [])
        elif op is Op.PUSH:
            self.arr(v(frame, ins.a1)).append(v(frame, ins.a2))
        elif op in (Op.POP, Op.PEEK):
            stack = self.arr(v(frame, ins.a1))
            if not stack:
                raise ZaraRuntimeError("pop or peek on an empty stack")
            self.store(frame, str(r), stack.pop() if op is Op.POP else stack[-1])
        elif op is Op.ISEMPTY:
            self.store(frame, str(r), int(not self.arr(v(frame, ins.a1))))
        else:  # pragma: no cover
            raise ZaraRuntimeError(f"cannot execute {op}")

    @staticmethod
    def obj(x: Any) -> Obj:
        if not isinstance(x, Obj):
            raise ZaraRuntimeError("use of a missing object")
        return x

    @staticmethod
    def arr(x: Any) -> list[Any]:
        if not isinstance(x, list):
            raise ZaraRuntimeError("use of a missing array or stack")
        return x

    @staticmethod
    def index(arr: list[Any], i: int) -> int:
        if not 0 <= i < len(arr):
            raise ZaraRuntimeError(f"array index {i} out of range (length {len(arr)})")
        return i
