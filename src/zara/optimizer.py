"""Code optimizer over TAC (Week 8): constant folding, dead code elimination, loop-invariant code motion.

Pass order (proposed team decision D11): constant folding -> dead code elimination -> LICM -> dead code
elimination, repeated until nothing changes (at most MAX_ROUNDS rounds).  Every pass is conservative: it
never removes or reorders calls, stores, allocations, stack operations, divisions or returns, and it never
folds an operation that would fault at run time (division by zero) or leave the finite number range.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field, replace

from zara.interpreter import wrap64
from zara.tac import BINARY_OPS, IRFunction, IRProgram, Op, StrLit, TACInstr

MAX_ROUNDS = 10
TEMP = re.compile(r"^t\d+$")
PURE = {Op.COPY, Op.ADD, Op.SUB, Op.MUL, Op.GT, Op.EQ, Op.NEG, Op.I2F}
_NUM = (int, float)


def is_const(x: object) -> bool:
    return isinstance(x, _NUM) and not isinstance(x, bool)


def is_var(x: object) -> bool:
    return isinstance(x, str)


def is_global(x: object) -> bool:
    return isinstance(x, str) and x.startswith("@")


# ----------------------------------------------------------------------------- operand roles
def use_fields(ins: TACInstr) -> tuple[str, ...]:
    """Names of the TACInstr fields that are read (as variables or constants)."""
    o = ins.op
    if o in BINARY_OPS:
        return ("a1", "a2")
    if o in (Op.NEG, Op.I2F, Op.COPY, Op.IF_TRUE, Op.IF_FALSE, Op.PARAM, Op.RETURN,
             Op.POP, Op.PEEK, Op.ISEMPTY):
        return ("a1",)
    if o is Op.LOADF:
        return ("a1",)
    if o is Op.STOREF:
        return ("a1", "res")
    if o is Op.NEWARR:
        return ("a2",)
    if o in (Op.LOADX, Op.PUSH):
        return ("a1", "a2")
    if o is Op.STOREX:
        return ("a1", "a2", "res")
    return ()


# Positions where a *constant* may replace a variable (never where an object, array or stack is required).
CONST_OK = {Op.ADD: ("a1", "a2"), Op.SUB: ("a1", "a2"), Op.MUL: ("a1", "a2"), Op.DIV: ("a1", "a2"),
            Op.GT: ("a1", "a2"), Op.EQ: ("a1", "a2"), Op.NEG: ("a1",), Op.I2F: ("a1",), Op.COPY: ("a1",),
            Op.IF_TRUE: ("a1",), Op.IF_FALSE: ("a1",), Op.PARAM: ("a1",), Op.RETURN: ("a1",),
            Op.NEWARR: ("a2",), Op.LOADX: ("a2",), Op.STOREX: ("a2", "res"), Op.STOREF: ("res",),
            Op.PUSH: ("a2",)}


def uses(ins: TACInstr) -> set[str]:
    out: set[str] = set()
    for f in use_fields(ins):
        v = getattr(ins, f)
        if is_var(v):
            out.add(v)
    return out


def defs(ins: TACInstr) -> str | None:
    o = ins.op
    if o in BINARY_OPS or o in (Op.NEG, Op.I2F, Op.COPY, Op.NEW, Op.LOADF, Op.NEWARR, Op.LOADX,
                                Op.NEWSTK, Op.POP, Op.PEEK, Op.ISEMPTY, Op.CALL, Op.VCALL):
        return ins.res if isinstance(ins.res, str) else None
    return None


def is_jump(ins: TACInstr) -> bool:
    return ins.op in (Op.JUMP, Op.IF_TRUE, Op.IF_FALSE)


def jump_target(ins: TACInstr) -> str:
    return str(ins.a1 if ins.op is Op.JUMP else ins.a2)


# ----------------------------------------------------------------------------- control-flow graph
@dataclass
class Block:
    index: int
    instrs: list[TACInstr]
    succs: list[int] = field(default_factory=list)
    preds: list[int] = field(default_factory=list)

    def labels(self) -> list[str]:
        out = []
        for i in self.instrs:
            if i.op is not Op.LABEL:
                break
            out.append(str(i.a1))
        return out


def build_cfg(instrs: list[TACInstr]) -> list[Block]:
    blocks: list[Block] = []
    cur: list[TACInstr] = []
    for k, ins in enumerate(instrs):
        if ins.op is Op.LABEL and cur and cur[-1].op is not Op.LABEL:
            blocks.append(Block(len(blocks), cur))
            cur = []
        cur.append(ins)
        if is_jump(ins) or ins.op is Op.RETURN:
            blocks.append(Block(len(blocks), cur))
            cur = []
    if cur:
        blocks.append(Block(len(blocks), cur))
    where = {lab: b.index for b in blocks for lab in b.labels()}
    for b in blocks:
        last = b.instrs[-1]
        nxt = b.index + 1 if b.index + 1 < len(blocks) else None
        if last.op is Op.JUMP:
            b.succs = [where[str(last.a1)]]
        elif last.op in (Op.IF_TRUE, Op.IF_FALSE):
            b.succs = [where[str(last.a2)]] + ([nxt] if nxt is not None else [])
        elif last.op is Op.RETURN:
            b.succs = []
        else:
            b.succs = [nxt] if nxt is not None else []
    for b in blocks:
        for s in b.succs:
            blocks[s].preds.append(b.index)
    return blocks


def flatten(blocks: list[Block]) -> list[TACInstr]:
    return [i for b in blocks for i in b.instrs]


# ----------------------------------------------------------------------------- constant folding
def fold_value(ins: TACInstr) -> int | float | None:
    """The constant value of a binary/unary instruction whose operands are constants, or None."""
    o, a, b = ins.op, ins.a1, ins.a2
    if o is Op.I2F:
        return float(a) if is_const(a) and isinstance(a, int) else None  # type: ignore[arg-type]
    if o is Op.NEG:
        if not is_const(a):
            return None
        if ins.ty == "float":
            return -a if isinstance(a, float) else None  # type: ignore[operator]
        return wrap64(-a) if isinstance(a, int) else None  # type: ignore[operator]
    if o not in BINARY_OPS or not (is_const(a) and is_const(b)):
        return None
    if o is Op.GT:
        return int(a > b)  # type: ignore[operator]
    if o is Op.EQ:
        return None if ins.ty in ("ref", "string") else int(a == b)
    want = float if ins.ty == "float" else int
    if type(a) is not want or type(b) is not want:
        return None
    if o is Op.ADD:
        r = a + b  # type: ignore[operator]
    elif o is Op.SUB:
        r = a - b  # type: ignore[operator]
    elif o is Op.MUL:
        r = a * b  # type: ignore[operator]
    else:  # DIV: never fold a division by zero, the fault must stay a run-time fault
        if b == 0:
            return None
        if want is float:
            r = a / b  # type: ignore[operator]
        else:
            q = abs(a) // abs(b)  # type: ignore[arg-type]
            r = -q if (a < 0) != (b < 0) else q  # type: ignore[operator]
    if want is float:
        return r if math.isfinite(r) else None
    return wrap64(int(r))


def fold_function(fn: IRFunction, log: list[str]) -> bool:
    """Constant folding with block-local constant and copy propagation."""
    changed = False
    blocks = build_cfg(fn.instrs)
    for blk in blocks:
        env: dict[str, int | float | str] = {}

        def kill(name: str) -> None:
            env.pop(name, None)
            for k in [k for k, v in env.items() if v == name and isinstance(v, str)]:
                del env[k]

        out: list[TACInstr] = []
        for ins in blk.instrs:
            before = str(ins)
            # 1. propagate known constants and copies into the operands
            for f in use_fields(ins):
                v = getattr(ins, f)
                if not is_var(v) or v not in env:
                    continue
                rep = env[v]
                if is_const(rep):
                    if f in CONST_OK.get(ins.op, ()) and ins.ty not in ("ref", "string"):
                        setattr(ins, f, rep)
                elif isinstance(rep, str):
                    setattr(ins, f, rep)
            # 2. fold
            val = fold_value(ins)
            if val is not None:
                ins = TACInstr(Op.COPY, val, None, ins.res, ins.ty)
            elif ins.op in (Op.IF_TRUE, Op.IF_FALSE) and is_const(ins.a1):
                taken = (ins.a1 != 0) == (ins.op is Op.IF_TRUE)
                after = f"goto {ins.a2}" if taken else "(branch never taken, removed)"
                log.append(f"fold    {before}  ->  {after}")
                changed = True
                if taken:
                    out.append(TACInstr(Op.JUMP, ins.a2))
                continue
            if str(ins) != before:
                log.append(f"fold    {before}  ->  {ins}")
                changed = True
            # 3. update what is known after this instruction
            if ins.op in (Op.CALL, Op.VCALL):
                for k in [k for k in env if k.startswith("@")]:
                    del env[k]
            d = defs(ins)
            if d is not None:
                kill(d)
                if ins.op is Op.COPY:
                    if is_const(ins.a1):
                        env[d] = ins.a1  # type: ignore[assignment]
                    elif is_var(ins.a1) and not is_global(ins.a1) and ins.a1 != d:
                        env[d] = ins.a1  # type: ignore[assignment]
            out.append(ins)
        blk.instrs = out
    fn.instrs = flatten(blocks)
    return changed


# ----------------------------------------------------------------------------- dead code elimination
def remove_unreachable(fn: IRFunction, log: list[str]) -> bool:
    if not fn.instrs:
        return False
    blocks = build_cfg(fn.instrs)
    seen = {0}
    work = [0]
    while work:
        for s in blocks[work.pop()].succs:
            if s not in seen:
                seen.add(s)
                work.append(s)
    changed = False
    keep: list[Block] = []
    for b in blocks:
        if b.index in seen:
            keep.append(b)
        else:
            changed = True
            for i in b.instrs:
                if i.op is not Op.LABEL:
                    log.append(f"dce     unreachable: {i}")
    fn.instrs = flatten(keep)
    return changed


def remove_redundant_jumps(fn: IRFunction, log: list[str]) -> bool:
    changed = False
    out: list[TACInstr] = []
    code = fn.instrs
    for k, ins in enumerate(code):
        if is_jump(ins):
            j = k + 1
            following = set()
            while j < len(code) and code[j].op is Op.LABEL:
                following.add(str(code[j].a1))
                j += 1
            if jump_target(ins) in following:
                log.append(f"dce     jump to the next instruction: {ins}")
                changed = True
                continue
        if ins.op is Op.COPY and ins.a1 == ins.res:
            log.append(f"dce     self copy: {ins}")
            changed = True
            continue
        out.append(ins)
    fn.instrs = out
    return changed


def remove_unused_labels(fn: IRFunction, log: list[str]) -> bool:
    targets = {jump_target(i) for i in fn.instrs if is_jump(i)}
    out = [i for i in fn.instrs if not (i.op is Op.LABEL and str(i.a1) not in targets)]
    if len(out) != len(fn.instrs):
        log.append(f"dce     removed {len(fn.instrs) - len(out)} unused label(s)")
        fn.instrs = out
        return True
    return False


def remove_dead_stores(fn: IRFunction, log: list[str]) -> bool:
    """Liveness analysis over locals and temporaries; globals are never removed."""
    blocks = build_cfg(fn.instrs)
    if not blocks:
        return False
    live_in: list[set[str]] = [set() for _ in blocks]
    live_out: list[set[str]] = [set() for _ in blocks]

    def transfer(b: Block, live: set[str]) -> set[str]:
        live = set(live)
        for ins in reversed(b.instrs):
            d = defs(ins)
            if d is not None and not is_global(d):
                live.discard(d)
            live |= {u for u in uses(ins) if not is_global(u)}
        return live

    changed = True
    while changed:
        changed = False
        for b in reversed(blocks):
            out: set[str] = set()
            for s in b.succs:
                out |= live_in[s]
            new_in = transfer(b, out)
            if out != live_out[b.index] or new_in != live_in[b.index]:
                live_out[b.index], live_in[b.index] = out, new_in
                changed = True
    removed = False
    for b in blocks:
        live = set(live_out[b.index])
        kept: list[TACInstr] = []
        for ins in reversed(b.instrs):
            d = defs(ins)
            if d is not None and not is_global(d) and d not in live:
                if ins.op in PURE:
                    log.append(f"dce     dead store: {ins}")
                    removed = True
                    continue
                if ins.op in (Op.CALL, Op.VCALL):
                    log.append(f"dce     unused call result dropped: {ins}")
                    ins = replace(ins, res=None)
                    removed = True
            if d is not None and not is_global(d):
                live.discard(d)
            live |= {u for u in uses(ins) if not is_global(u)}
            kept.append(ins)
        kept.reverse()
        b.instrs = kept
    fn.instrs = flatten(blocks)
    return removed


def dce_function(fn: IRFunction, log: list[str]) -> bool:
    changed = False
    for _ in range(MAX_ROUNDS):
        step = remove_unreachable(fn, log)
        step |= remove_redundant_jumps(fn, log)
        step |= remove_unused_labels(fn, log)
        step |= remove_dead_stores(fn, log)
        changed |= step
        if not step:
            break
    return changed


# ----------------------------------------------------------------------------- loop-invariant code motion
def dominators(blocks: list[Block]) -> list[set[int]]:
    n = len(blocks)
    dom = [set(range(n)) for _ in blocks]
    dom[0] = {0}
    changed = True
    while changed:
        changed = False
        for b in blocks[1:]:
            if not b.preds:
                continue
            new = set.intersection(*(dom[p] for p in b.preds)) | {b.index}
            if new != dom[b.index]:
                dom[b.index] = new
                changed = True
    return dom


def natural_loops(blocks: list[Block]) -> list[tuple[int, set[int]]]:
    """(header, body) for every back edge n -> h where h dominates n; loops sharing a header are merged."""
    dom = dominators(blocks)
    loops: dict[int, set[int]] = {}
    for b in blocks:
        for s in b.succs:
            if s in dom[b.index]:
                body = {s, b.index}
                work = [b.index]
                while work:
                    m = work.pop()
                    if m == s:
                        continue
                    for p in blocks[m].preds:
                        if p not in body:
                            body.add(p)
                            work.append(p)
                loops.setdefault(s, set()).update(body)
    return sorted(loops.items(), key=lambda kv: len(kv[1]))  # innermost (smallest) first


def fresh_label(fn: IRFunction) -> str:
    nums = [int(str(i.a1)[1:]) for i in fn.instrs if i.op is Op.LABEL and re.fullmatch(r"L\d+", str(i.a1))]
    return f"L{max(nums, default=0) + 1}"


def licm_once(fn: IRFunction, log: list[str]) -> bool:
    blocks = build_cfg(fn.instrs)
    if not blocks:
        return False
    def_count: dict[str, int] = {p: 1 for p in fn.params}
    for ins in fn.instrs:
        d = defs(ins)
        if d is not None:
            def_count[d] = def_count.get(d, 0) + 1
    for header, body in natural_loops(blocks):
        hblk = blocks[header]
        # the code before the header must not fall into it from inside the loop
        if header > 0 and (header - 1) in body and header in blocks[header - 1].succs \
                and blocks[header - 1].instrs[-1].op not in (Op.JUMP, Op.RETURN):
            continue
        loop_blocks = [blocks[i] for i in sorted(body)]
        has_call = any(i.op in (Op.CALL, Op.VCALL) for b in loop_blocks for i in b.instrs)
        loop_defs = {d for b in loop_blocks for i in b.instrs if (d := defs(i)) is not None}
        hoisted: list[tuple[Block, TACInstr]] = []
        moved: set[str] = set()

        def invariant(x: object) -> bool:
            if x is None or is_const(x) or isinstance(x, StrLit):
                return True
            if not isinstance(x, str):
                return False
            if is_global(x) and has_call:
                return False
            return x not in loop_defs or x in moved

        for b in loop_blocks:
            for ins in b.instrs:
                d = defs(ins)
                if ins.op in PURE and d is not None and TEMP.match(d) and def_count.get(d) == 1 \
                        and all(invariant(getattr(ins, f)) for f in use_fields(ins)):
                    hoisted.append((b, ins))
                    moved.add(d)
        if not hoisted:
            continue
        outside = [b for b in blocks if b.index not in body]
        lp = fresh_label(fn)
        hlabels = set(hblk.labels())
        for b in outside:
            for ins in b.instrs:
                if is_jump(ins) and jump_target(ins) in hlabels:
                    if ins.op is Op.JUMP:
                        ins.a1 = lp
                    else:
                        ins.a2 = lp
        ids = {id(i) for _, i in hoisted}
        for b in loop_blocks:
            b.instrs = [i for i in b.instrs if id(i) not in ids]
        hblk.instrs = [TACInstr(Op.LABEL, lp)] + [i for _, i in hoisted] + hblk.instrs
        for _, i in hoisted:
            log.append(f"licm    hoisted `{i}` out of the loop headed by {sorted(hlabels)[0]}")
        fn.instrs = flatten(blocks)
        return True
    return False


def licm_function(fn: IRFunction, log: list[str]) -> bool:
    changed = False
    for _ in range(50):
        if not licm_once(fn, log):
            break
        changed = True
    return changed


# ----------------------------------------------------------------------------- driver
@dataclass
class OptResult:
    program: IRProgram
    log: list[str]
    rounds: int
    before: dict[str, int]
    after: dict[str, int]

    def report(self) -> str:
        w = max((len(n) for n in self.before), default=8)
        lines = [f"{'function':<{w}}  before  after"]
        for n in self.before:
            lines.append(f"{n:<{w}}  {self.before[n]:>6}  {self.after[n]:>5}")
        lines.append(f"{'total':<{w}}  {sum(self.before.values()):>6}  {sum(self.after.values()):>5}")
        return "\n".join(lines)


def clone(prog: IRProgram) -> IRProgram:
    fns = [IRFunction(f.name, list(f.params), [replace(i) for i in f.instrs]) for f in prog.functions]
    return IRProgram(fns, prog.classes, list(prog.globals), prog.info)


def optimize(prog: IRProgram, passes: tuple[str, ...] = ("fold", "dce", "licm", "dce")) -> OptResult:
    """Return an optimized copy of `prog`; the input is left untouched."""
    out = clone(prog)
    before = {f.name: len(f.instrs) for f in out.functions}
    log: list[str] = []
    rounds = 0
    table = {"fold": fold_function, "dce": dce_function, "licm": licm_function}
    for fn in out.functions:
        for r in range(MAX_ROUNDS):
            flog: list[str] = []
            changed = False
            for p in passes:
                changed |= table[p](fn, flog)
            if flog:
                log.append(f"-- {fn.name}, round {r + 1}")
                log.extend(flog)
            rounds = max(rounds, r + 1)
            if not changed:
                break
    after = {f.name: len(f.instrs) for f in out.functions}
    return OptResult(out, log, rounds, before, after)
