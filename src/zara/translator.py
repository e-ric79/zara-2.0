"""Syntax-directed translation (Week 6) producing three-address code (Week 7).

The translation is S-attributed: each AST node synthesises its attributes from its
children's, bottom-up, in one post-order walk.

    type   the static type (from semantic analysis)
    place  where the value lives: a constant, a variable or a temporary
    code   the TAC list that computes it

Statements synthesise only `code`. Zara has no break or continue, so each
statement makes its own labels and no inherited attributes are needed.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from zara.ast_nodes import (
    AssignExpr, BinaryExpr, Block, CallExpr, ClassDecl, DoWhileStmt, Expr, ExprStmt, ForStmt,
    FunctionDecl, Identifier, IfStmt, IndexExpr, Literal, MemberAccessExpr, NewArrayExpr, NewObjectExpr,
    NewStackExpr, Node, Program, ReturnStmt, ThisExpr, UnaryExpr, VarDecl, WhileStmt,
)
from zara.semantic import CallInfo, FieldInfo, SemanticInfo, VarRef
from zara.tac import IRFunction, IRProgram, Op, Operand, StrLit, TACInstr
from zara.types import FLOAT, INT, STRING, VOID, StackType, Type, type_tag


@dataclass
class Attr:
    """The synthesized attributes of an expression."""
    type: Type
    place: Operand
    code: list[TACInstr] = field(default_factory=list)


class Translator:
    def __init__(self, info: SemanticInfo, trace: list[str] | None = None) -> None:
        self.info = info
        self.trace = trace
        self.temp_n = 0
        self.label_n = 0

    # ---- fresh names ----------------------------------------------------------
    def newtemp(self) -> str:
        self.temp_n += 1
        return f"t{self.temp_n}"

    def newlabel(self) -> str:
        self.label_n += 1
        return f"L{self.label_n}"

    def reset(self) -> None:
        self.temp_n = 0
        self.label_n = 0

    # ---- program --------------------------------------------------------------
    def program(self, prog: Program) -> IRProgram:
        funcs: list[IRFunction] = []
        main_code: list[TACInstr] = []
        self.reset()
        for item in prog.items:
            if isinstance(item, ClassDecl):
                ci = self.info.classes.get(item.name)
                if ci is not None and ci.decl is item:
                    for m in item.methods:
                        if m.info is not None:
                            funcs.append(self.function(m, receiver=True))
            elif isinstance(item, FunctionDecl):
                if item.info is not None:
                    funcs.append(self.function(item, receiver=False))
            else:
                main_code += self.stmt(item)
        self.finish_main(funcs, main_code)
        return IRProgram(funcs, self.info.classes, self.info.globals, self.info)

    def finish_main(self, funcs: list[IRFunction], main_code: list[TACInstr]) -> None:
        # Top-level statements were translated first with their own counters; keep them as __main.
        main_code = list(main_code)
        if not main_code or main_code[-1].op is not Op.RETURN:
            main_code.append(TACInstr(Op.RETURN))
        funcs.append(IRFunction("__main", [], main_code))

    def function(self, fn: FunctionDecl, receiver: bool) -> IRFunction:
        saved = (self.temp_n, self.label_n, self.cur_ret_type)
        self.reset()
        info = fn.info
        self.cur_ret_type = info.ret
        code: list[TACInstr] = []
        for s in fn.body.stmts:
            code += self.stmt(s)
        if not code or code[-1].op is not Op.RETURN:
            code.append(TACInstr(Op.RETURN))
        params = (["this"] if receiver else []) + [n for n, _ in info.params]
        self.temp_n, self.label_n, self.cur_ret_type = saved
        return IRFunction(info.name, params, code)

    # ---- statements -----------------------------------------------------------
    def stmt(self, s: Node) -> list[TACInstr]:
        if isinstance(s, VarDecl):
            return self.var_decl(s)
        if isinstance(s, ExprStmt):
            return self.expr(s.expr).code
        if isinstance(s, Block):
            return [i for x in s.stmts for i in self.stmt(x)]
        if isinstance(s, ReturnStmt):
            return self.return_stmt(s)
        if isinstance(s, IfStmt):
            c = self.expr(s.cond)
            if s.els is None:
                end = self.newlabel()
                return c.code + [TACInstr(Op.IF_FALSE, c.place, end)] + self.stmt(s.then) + [TACInstr(Op.LABEL, end)]
            else_l, end = self.newlabel(), self.newlabel()
            return (c.code + [TACInstr(Op.IF_FALSE, c.place, else_l)] + self.stmt(s.then)
                    + [TACInstr(Op.JUMP, end), TACInstr(Op.LABEL, else_l)] + self.stmt(s.els)
                    + [TACInstr(Op.LABEL, end)])
        if isinstance(s, WhileStmt):
            begin, end = self.newlabel(), self.newlabel()
            c = self.expr(s.cond)
            return ([TACInstr(Op.LABEL, begin)] + c.code + [TACInstr(Op.IF_FALSE, c.place, end)]
                    + self.stmt(s.body) + [TACInstr(Op.JUMP, begin), TACInstr(Op.LABEL, end)])
        if isinstance(s, DoWhileStmt):
            begin = self.newlabel()
            body = self.stmt(s.body)
            c = self.expr(s.cond)
            return [TACInstr(Op.LABEL, begin)] + body + c.code + [TACInstr(Op.IF_TRUE, c.place, begin)]
        if isinstance(s, ForStmt):
            return self.for_stmt(s)
        raise TypeError(f"cannot translate {type(s).__name__}")  # pragma: no cover

    def for_stmt(self, s: ForStmt) -> list[TACInstr]:
        if isinstance(s.init, VarDecl):
            init = self.var_decl(s.init)
        elif s.init is not None:
            init = self.expr(s.init).code  # type: ignore[arg-type]
        else:
            init = []
        cond_l, end = self.newlabel(), self.newlabel()
        code = init + [TACInstr(Op.LABEL, cond_l)]
        if s.cond is not None:
            c = self.expr(s.cond)
            code += c.code + [TACInstr(Op.IF_FALSE, c.place, end)]
        code += self.stmt(s.body)
        if s.update is not None:
            code += self.expr(s.update).code
        return code + [TACInstr(Op.JUMP, cond_l), TACInstr(Op.LABEL, end)]

    def var_decl(self, d: VarDecl) -> list[TACInstr]:
        ref: VarRef = d.info
        ty = ref.type
        assert ty is not None
        if d.init is not None:
            v = self.coerce(self.expr(d.init), ty)
            return v.code + [TACInstr(Op.COPY, v.place, None, ref.name)]
        default = {INT: 0, FLOAT: 0.0, STRING: StrLit("")}.get(ty)  # type: ignore[call-overload]
        if default is None:
            return []  # arrays, stacks and objects start with no value
        return [TACInstr(Op.COPY, default, None, ref.name)]

    def return_stmt(self, s: ReturnStmt) -> list[TACInstr]:
        if s.value is None:
            return [TACInstr(Op.RETURN)]
        v = self.expr(s.value)
        if self.cur_ret_type is not None:
            v = self.coerce(v, self.cur_ret_type)
        return v.code + [TACInstr(Op.RETURN, v.place)]

    cur_ret_type: Type | None = None

    # ---- expressions ----------------------------------------------------------
    def coerce(self, a: Attr, target: Type) -> Attr:
        """Widen int to float where the target needs it."""
        if target == FLOAT and a.type == INT:
            t = self.newtemp()
            return Attr(FLOAT, t, a.code + [TACInstr(Op.I2F, a.place, None, t)])
        return a

    def note(self, e: Expr, a: Attr) -> Attr:
        if self.trace is not None:
            self.trace.append(f"{type(e).__name__:<17} type={a.type!s:<8} place={a.place!s:<6} "
                              f"code=[{'; '.join(str(i) for i in a.code)}]")
        return a

    def expr(self, e: Expr) -> Attr:
        return self.note(e, self.expr_inner(e))

    def expr_inner(self, e: Expr) -> Attr:
        if isinstance(e, Literal):
            if e.kind == "string":
                return Attr(e.type, StrLit(e.value))
            return Attr(e.type, e.value)
        if isinstance(e, Identifier):
            ref: VarRef = e.info
            if ref.kind == "field":
                t = self.newtemp()
                return Attr(e.type, t, [TACInstr(Op.LOADF, "this", f"{ref.field.owner if ref.field else ''}.{ref.name}", t)])
            return Attr(e.type, ref.name)
        if isinstance(e, ThisExpr):
            return Attr(e.type, "this")
        if isinstance(e, UnaryExpr):
            a = self.expr(e.operand)
            t = self.newtemp()
            return Attr(e.type, t, a.code + [TACInstr(Op.NEG, a.place, None, t, type_tag(e.type))])
        if isinstance(e, BinaryExpr):
            return self.binary(e)
        if isinstance(e, AssignExpr):
            return self.assign(e)
        if isinstance(e, CallExpr):
            return self.call(e)
        if isinstance(e, MemberAccessExpr):
            o = self.expr(e.obj)
            f: FieldInfo = e.info
            t = self.newtemp()
            return Attr(e.type, t, o.code + [TACInstr(Op.LOADF, o.place, f"{f.owner}.{f.name}", t)])
        if isinstance(e, IndexExpr):
            o, i = self.expr(e.obj), self.expr(e.index)
            t = self.newtemp()
            return Attr(e.type, t, o.code + i.code + [TACInstr(Op.LOADX, o.place, i.place, t)])
        if isinstance(e, NewObjectExpr):
            t = self.newtemp()
            return Attr(e.type, t, [TACInstr(Op.NEW, e.class_name, None, t)])
        if isinstance(e, NewArrayExpr):
            n = self.expr(e.size)
            t = self.newtemp()
            return Attr(e.type, t, n.code + [TACInstr(Op.NEWARR, type_tag(e.type.elem), n.place, t)])
        if isinstance(e, NewStackExpr):
            t = self.newtemp()
            return Attr(e.type, t, [TACInstr(Op.NEWSTK, type_tag(e.type.elem), None, t)])
        raise TypeError(f"cannot translate {type(e).__name__}")  # pragma: no cover

    def binary(self, e: BinaryExpr) -> Attr:
        l, r = self.expr(e.left), self.expr(e.right)
        if l.type == FLOAT or r.type == FLOAT:  # mixed arithmetic: promote the int side
            l, r = self.coerce(l, FLOAT), self.coerce(r, FLOAT)
        op = {"+": Op.ADD, "-": Op.SUB, "*": Op.MUL, "/": Op.DIV, ">": Op.GT, "==": Op.EQ}[e.op]
        t = self.newtemp()
        ty = type_tag(l.type)
        return Attr(e.type, t, l.code + r.code + [TACInstr(op, l.place, r.place, t, ty)])

    def assign(self, e: AssignExpr) -> Attr:
        tgt = e.target
        if isinstance(tgt, Identifier) and tgt.info.kind != "field":
            v = self.coerce(self.expr(e.value), tgt.type)
            name = tgt.info.name
            return Attr(tgt.type, name, v.code + [TACInstr(Op.COPY, v.place, None, name)])
        if isinstance(tgt, Identifier):  # field of this, written without 'this.'
            v = self.coerce(self.expr(e.value), tgt.type)
            f = tgt.info.field
            return Attr(tgt.type, v.place, v.code + [TACInstr(Op.STOREF, "this", f"{f.owner}.{f.name}", v.place)])
        if isinstance(tgt, MemberAccessExpr):
            o = self.expr(tgt.obj)
            v = self.coerce(self.expr(e.value), tgt.type)
            f = tgt.info
            return Attr(tgt.type, v.place, o.code + v.code + [TACInstr(Op.STOREF, o.place, f"{f.owner}.{f.name}", v.place)])
        assert isinstance(tgt, IndexExpr)
        o, i = self.expr(tgt.obj), self.expr(tgt.index)
        v = self.coerce(self.expr(e.value), tgt.type)
        return Attr(tgt.type, v.place, o.code + i.code + v.code + [TACInstr(Op.STOREX, o.place, i.place, v.place)])

    def call(self, e: CallExpr) -> Attr:
        ci: CallInfo = e.info
        code: list[TACInstr] = []
        recv: Operand = None
        if ci.kind == "stack":
            o = self.expr(e.callee.obj)  # type: ignore[attr-defined]
            code += o.code
            stack_t: StackType = e.callee.obj.type  # type: ignore[attr-defined]
            if ci.name == "push":
                a = self.coerce(self.expr(e.args[0]), stack_t.elem)
                code += a.code
                code.append(TACInstr(Op.PUSH, o.place, a.place))
                return Attr(e.type, None, code)
            t = self.newtemp()
            op = {"pop": Op.POP, "peek": Op.PEEK, "isEmpty": Op.ISEMPTY}[ci.name]
            code.append(TACInstr(op, o.place, None, t))
            return Attr(e.type, t, code)
        if ci.kind == "method":
            if ci.implicit_this:
                recv = "this"
            else:
                o = self.expr(e.callee.obj)  # type: ignore[attr-defined]
                code += o.code
                recv = o.place
        args = [self.coerce(self.expr(a), pt) for a, pt in zip(e.args, ci.param_types)]
        for a in args:
            code += a.code
        params = ([TACInstr(Op.PARAM, recv)] if ci.kind == "method" else []) + [TACInstr(Op.PARAM, a.place) for a in args]
        code += params
        n = len(params)
        res = None if e.type == VOID else self.newtemp()
        if ci.kind == "method":
            code.append(TACInstr(Op.VCALL, f"{ci.cls}.{ci.name}", n, res))
        else:
            code.append(TACInstr(Op.CALL, ci.name, n, res))
        return Attr(e.type, res, code)


def translate(program: Program, info: SemanticInfo, trace: list[str] | None = None) -> IRProgram:
    """Translate an analysed program to TAC. Call only when semantic analysis reported no errors."""
    tr = Translator(info, trace)
    return tr.program(program)
