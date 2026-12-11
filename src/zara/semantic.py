"""Semantic analysis (Week 5, with the class rules of Week 9).

Pass 1 collects classes, inheritance links and every function and method signature,
so forward references work. Pass 2 checks bodies: scopes, types, calls, returns,
arrays, stacks and objects. After a reported error an expression gets ErrorType,
and checks involving ErrorType are skipped, which prevents cascading messages.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from zara.ast_nodes import (
    AssignExpr, BinaryExpr, Block, CallExpr, ClassDecl, DoWhileStmt, Expr, ExprStmt, ForStmt,
    FunctionDecl, Identifier, IfStmt, IndexExpr, Literal, MemberAccessExpr, NewArrayExpr,
    NewObjectExpr, NewStackExpr, Node, Param, Program, ReturnStmt, ThisExpr, TypeRef, UnaryExpr,
    VarDecl, WhileStmt,
)
from zara.diagnostics import ErrorReporter, Phase, Span
from zara.symbol_table import DuplicateSymbolError, Symbol, SymbolKind, SymbolTable
from zara.types import (
    ERROR, FLOAT, INT, STRING, VOID, ArrayType, ClassType, StackType, Type, is_error, is_numeric,
)

STACK_METHODS = {"push": 1, "pop": 0, "peek": 0, "isEmpty": 0}


# ---- information handed to later phases ---------------------------------------
@dataclass
class FieldInfo:
    name: str
    type: Type
    owner: str  # class that declares the field
    offset: int  # slot in the object (slot 0 holds the method-table id)


@dataclass
class MethodInfo:
    name: str
    owner: str  # class that declares (or overrides) the method
    params: list[tuple[str, Type]]
    ret: Type
    slot: int
    decl: FunctionDecl | None = None

    @property
    def qualified(self) -> str:
        return f"{self.owner}.{self.name}"


@dataclass
class ClassInfo:
    name: str
    base: str | None
    decl: ClassDecl
    own_fields: list[FieldInfo] = field(default_factory=list)
    all_fields: dict[str, FieldInfo] = field(default_factory=dict)  # inherited first
    all_methods: dict[str, MethodInfo] = field(default_factory=dict)  # newest override wins
    vtable: list[MethodInfo] = field(default_factory=list)  # one entry per slot
    laid_out: bool = False

    @property
    def size(self) -> int:
        return 1 + len(self.all_fields)


@dataclass
class FunctionInfo:
    name: str  # "f" or "Class.method"
    params: list[tuple[str, Type]]  # (unique name, type); methods exclude the receiver
    ret: Type
    owner: str | None = None


@dataclass
class VarRef:
    kind: str  # "local" | "global" | "field"
    name: str  # TAC name: unique local name, "@global", or field name
    field: FieldInfo | None = None
    type: Type | None = None  # declared type (set on declarations)


@dataclass
class CallInfo:
    kind: str  # "func" | "method" | "stack"
    name: str
    cls: str | None = None  # static class of the receiver, for methods
    method: MethodInfo | None = None
    implicit_this: bool = False
    param_types: list[Type] = field(default_factory=list)


@dataclass
class SemanticInfo:
    classes: dict[str, ClassInfo]
    functions: dict[str, FunctionInfo]
    globals: list[tuple[str, Type]]
    symtab: SymbolTable


def format_class_layouts(info: SemanticInfo) -> str:
    out: list[str] = []
    for c in info.classes.values():
        out.append(f"class {c.name}" + (f" extends {c.base}" if c.base else "") + f"  (object size {c.size} slots)")
        out.append("  slot 0: method-table id")
        for f in c.all_fields.values():
            out.append(f"  slot {f.offset}: field {f.name}: {f.type}  (declared in {f.owner})")
        for i, m in enumerate(c.vtable):
            out.append(f"  method slot {i}: {m.name} -> {m.qualified}")
    return "\n".join(out)


# ---- the analyzer --------------------------------------------------------------
class Analyzer:
    def __init__(self, reporter: ErrorReporter) -> None:
        self.rep = reporter
        self.st = SymbolTable()
        self.classes: dict[str, ClassInfo] = {}
        self.functions: dict[str, FunctionInfo] = {}
        self.globals: list[tuple[str, Type]] = []
        self.cur_class: ClassInfo | None = None
        self.cur_ret: Type | None = None
        self.names: dict[str, int] = {}

    # ---- helpers ----------------------------------------------------------
    def err(self, code: str, msg: str, span: Span | None, hint: str | None = None) -> None:
        self.rep.report(Phase.SEMANTIC, code, msg, span or Span(1, 1), hint=hint)

    def unique(self, name: str) -> str:
        n = self.names.get(name, 0)
        self.names[name] = n + 1
        return name if n == 0 else f"{name}.{n}"

    def is_subclass(self, derived: str, base: str) -> bool:
        seen = set()
        cur: str | None = derived
        while cur is not None and cur not in seen:
            if cur == base:
                return True
            seen.add(cur)
            cur = self.classes[cur].base if cur in self.classes else None
        return False

    def assignable(self, target: Type, value: Type) -> bool:
        if is_error(target) or is_error(value) or target == value:
            return True
        if target == FLOAT and value == INT:
            return True
        if isinstance(target, ClassType) and isinstance(value, ClassType):
            return self.is_subclass(value.name, target.name)
        return False

    def resolve(self, ref: TypeRef, allow_void: bool = False) -> Type:
        if ref.name == "void":
            return VOID
        if ref.name in ("Array", "Stack"):
            elem = self.resolve_name(ref.elem or "", ref.span)
            if is_error(elem):
                return ERROR
            return ArrayType(elem) if ref.name == "Array" else StackType(elem)
        return self.resolve_name(ref.name, ref.span)

    def resolve_name(self, name: str, span: Span | None) -> Type:
        if name == "int":
            return INT
        if name == "float":
            return FLOAT
        if name == "string":
            return STRING
        if name in self.classes:
            return ClassType(name)
        self.err("SEM013", f"unknown class '{name}'", span)
        return ERROR

    # ---- pass 1 -------------------------------------------------------------
    def collect(self, prog: Program) -> None:
        for item in prog.items:
            if isinstance(item, ClassDecl):
                if item.name in self.classes:
                    self.err("SEM002", f"class '{item.name}' is already declared", item.span)
                else:
                    self.classes[item.name] = ClassInfo(item.name, item.base, item)
        for c in list(self.classes.values()):
            self.check_base(c)
        for c in self.classes.values():
            self.layout(c)
        for item in prog.items:
            if isinstance(item, FunctionDecl):
                self.declare_function(item)
        for item in prog.items:  # classes and functions become global symbols
            if isinstance(item, ClassDecl) and self.classes.get(item.name, None) and \
                    self.classes[item.name].decl is item:
                self.insert_global(item.name, Symbol(item.name, SymbolKind.CLASS, ClassType(item.name),
                                                     decl_span=item.span), item.span)
            elif isinstance(item, FunctionDecl) and item.info is not None and item.info.owner is None:
                self.insert_global(item.name, Symbol(item.name, SymbolKind.FUNCTION, item.info.ret,
                                                     params=[t for _, t in item.info.params],
                                                     decl_span=item.span), item.span)

    def insert_global(self, name: str, sym: Symbol, span: Span | None) -> None:
        try:
            self.st.insert(name, sym)
        except DuplicateSymbolError:
            self.err("SEM002", f"'{name}' is already declared", span)

    def check_base(self, c: ClassInfo) -> None:
        if c.base is None:
            return
        if c.base == c.name:
            self.err("SEM014", f"class '{c.name}' cannot extend itself", c.decl.span)
            c.base = None
        elif c.base not in self.classes:
            self.err("SEM014", f"unknown base class '{c.base}'", c.decl.span)
            c.base = None
        else:
            seen = {c.name}
            cur: str | None = c.base
            while cur is not None:
                if cur in seen:
                    self.err("SEM014", f"inheritance cycle involving class '{c.name}'", c.decl.span)
                    c.base = None
                    break
                seen.add(cur)
                cur = self.classes[cur].base

    def layout(self, c: ClassInfo) -> None:
        """Fields get offsets (base fields first); methods get slots (overrides reuse a slot)."""
        if c.laid_out:
            return
        c.laid_out = True
        if c.base:
            parent = self.classes[c.base]
            self.layout(parent)
            c.all_fields = dict(parent.all_fields)
            c.all_methods = dict(parent.all_methods)
            c.vtable = list(parent.vtable)
        seen_own: set[str] = set()
        for f in c.decl.fields:
            ty = self.resolve(f.type_ref)
            if f.name in seen_own:
                self.err("SEM002", f"field '{f.name}' is already declared in class '{c.name}'", f.span)
            elif f.name in c.all_fields:
                self.err("SEM015", f"field '{f.name}' is already declared in base class "
                         f"'{c.all_fields[f.name].owner}'", f.span, hint="fields cannot be redeclared in a subclass")
            else:
                info = FieldInfo(f.name, ty, c.name, 1 + len(c.all_fields))
                c.all_fields[f.name] = info
                c.own_fields.append(info)
            seen_own.add(f.name)
        seen_methods: set[str] = set()
        for m in c.decl.methods:
            params = [(p.name, self.resolve(p.type_ref)) for p in m.params]
            ret = self.resolve(m.ret_type)
            if m.name in seen_methods:
                self.err("SEM002", f"method '{m.name}' is already declared in class '{c.name}'", m.span)
                continue
            seen_methods.add(m.name)
            inherited = c.all_methods.get(m.name)
            if inherited is not None:
                same = [t for _, t in params] == [t for _, t in inherited.params] and ret == inherited.ret
                if not same and not any(is_error(t) for _, t in params):
                    self.err("SEM016", f"method '{m.name}' overrides {inherited.qualified} with a different "
                             f"signature", m.span, hint="an override must keep the same parameter and return types")
                    continue
                slot = inherited.slot
            else:
                slot = len(c.vtable)
                c.vtable.append(None)  # type: ignore[arg-type]
            mi = MethodInfo(m.name, c.name, params, ret, slot, m)
            c.vtable[slot] = mi
            c.all_methods[m.name] = mi
            m.info = FunctionInfo(f"{c.name}.{m.name}", [], ret, owner=c.name)
            m.info.params = [(n, t) for n, t in params]

    def declare_function(self, f: FunctionDecl) -> None:
        if f.name in self.functions:
            self.err("SEM002", f"function '{f.name}' is already declared", f.span)
            return
        params = [(p.name, self.resolve(p.type_ref)) for p in f.params]
        info = FunctionInfo(f.name, params, self.resolve(f.ret_type))
        self.functions[f.name] = info
        f.info = info

    # ---- pass 2 -------------------------------------------------------------
    def check_program(self, prog: Program) -> None:
        self.collect(prog)
        self.names = {}
        deferred: list[tuple[FunctionDecl, ClassInfo | None]] = []
        for item in prog.items:
            if isinstance(item, ClassDecl):
                ci = self.classes.get(item.name)
                if ci is not None and ci.decl is item:
                    deferred += [(m, ci) for m in item.methods if m.info is not None]
            elif isinstance(item, FunctionDecl):
                if item.info is not None:
                    deferred.append((item, None))
            else:
                self.stmt(item)  # top-level statements form the implicit main
        for fn, owner in deferred:
            self.check_function(fn, owner)

    def check_function(self, fn: FunctionDecl, owner: ClassInfo | None) -> None:
        saved = (self.cur_class, self.cur_ret, self.names)
        self.cur_class, self.names = owner, {}
        info: FunctionInfo = fn.info
        self.cur_ret = info.ret
        self.st.enter_scope(info.name)
        if owner is not None:
            self.names["this"] = 1
        params: list[tuple[str, Type]] = []
        for p in fn.params:
            ty = self.resolve(p.type_ref)
            uname = self.unique(p.name)
            try:
                self.st.insert(p.name, Symbol(p.name, SymbolKind.PARAMETER, ty, unique_name=uname, decl_span=p.span))
            except DuplicateSymbolError:
                self.err("SEM002", f"parameter '{p.name}' is already declared", p.span)
            p.info = uname
            params.append((uname, ty))
        info.params = params
        if owner is not None:
            owner.all_methods[fn.name].params = params
        for s in fn.body.stmts:
            self.stmt(s)
        if info.ret != VOID and not is_error(info.ret) and not self.always_returns(fn.body):
            self.err("SEM010", f"function '{info.name}' may reach its end without returning a value", fn.span,
                     hint="add a return statement on every path")
        self.st.exit_scope()
        self.cur_class, self.cur_ret, self.names = saved

    def always_returns(self, node: Node) -> bool:
        if isinstance(node, ReturnStmt):
            return True
        if isinstance(node, Block):
            return bool(node.stmts) and self.always_returns(node.stmts[-1])
        if isinstance(node, IfStmt):
            return node.els is not None and self.always_returns(node.then) and self.always_returns(node.els)
        return False

    # ---- statements ---------------------------------------------------------
    def scoped(self, node: Node, label: str = "block") -> None:
        if isinstance(node, Block):
            self.stmt(node)
        else:
            self.st.enter_scope(label)
            self.stmt(node)
            self.st.exit_scope()

    def condition(self, e: Expr) -> None:
        t = self.expr(e)
        if not is_error(t) and t != INT:
            self.err("SEM005", f"condition must be int, found {t}", e.span,
                     hint="use a comparison such as 'x > 0' or 'x == 1'")

    def stmt(self, s: Node) -> None:
        if isinstance(s, VarDecl):
            self.var_decl(s)
        elif isinstance(s, Block):
            self.st.enter_scope("block")
            for x in s.stmts:
                self.stmt(x)
            self.st.exit_scope()
        elif isinstance(s, IfStmt):
            self.condition(s.cond)
            self.scoped(s.then)
            if s.els is not None:
                self.scoped(s.els)
        elif isinstance(s, WhileStmt):
            self.condition(s.cond)
            self.scoped(s.body)
        elif isinstance(s, DoWhileStmt):
            self.scoped(s.body)
            self.condition(s.cond)
        elif isinstance(s, ForStmt):
            self.st.enter_scope("for")
            if isinstance(s.init, VarDecl):
                self.var_decl(s.init)
            elif s.init is not None:
                self.expr(s.init, allow_void=True)  # type: ignore[arg-type]
            if s.cond is not None:
                self.condition(s.cond)
            if s.update is not None:
                self.expr(s.update, allow_void=True)
            self.scoped(s.body)
            self.st.exit_scope()
        elif isinstance(s, ReturnStmt):
            self.return_stmt(s)
        elif isinstance(s, ExprStmt):
            self.expr(s.expr, allow_void=True)
        elif isinstance(s, (ClassDecl, FunctionDecl)):
            pass  # only reachable through top-level handling
        else:  # pragma: no cover
            raise TypeError(f"unknown statement {type(s).__name__}")

    def var_decl(self, d: VarDecl) -> None:
        ty = self.resolve(d.type_ref)
        if d.init is not None:
            vt = self.expr(d.init)
            if not self.assignable(ty, vt):
                self.err("SEM003", f"cannot initialise {ty} variable '{d.name}' with {vt}", d.init.span)
        is_global = self.st.current_depth == 0
        uname = d.name if is_global else self.unique(d.name)
        try:
            self.st.insert(d.name, Symbol(d.name, SymbolKind.VARIABLE, ty, unique_name=uname, decl_span=d.span))
        except DuplicateSymbolError:
            self.err("SEM002", f"'{d.name}' is already declared in this scope", d.span)
            return
        if is_global:
            self.globals.append((f"@{d.name}", ty))
            d.info = VarRef("global", f"@{d.name}", None, ty)
        else:
            d.info = VarRef("local", uname, None, ty)

    def return_stmt(self, s: ReturnStmt) -> None:
        if self.cur_ret is None:
            self.err("SEM009", "'return' outside of a function", s.span)
            if s.value is not None:
                self.expr(s.value)
            return
        if s.value is None:
            if self.cur_ret != VOID and not is_error(self.cur_ret):
                self.err("SEM009", f"missing return value; function returns {self.cur_ret}", s.span)
            return
        vt = self.expr(s.value)
        if self.cur_ret == VOID:
            self.err("SEM009", "a void function cannot return a value", s.value.span)
        elif not self.assignable(self.cur_ret, vt):
            self.err("SEM009", f"cannot return {vt} from a function that returns {self.cur_ret}", s.value.span)

    # ---- expressions ----------------------------------------------------------
    def expr(self, e: Expr, allow_void: bool = False) -> Type:
        t = self.expr_inner(e)
        if t == VOID and not allow_void:
            self.err("SEM021", "a void call has no value to use here", e.span)
            t = ERROR
        e.type = t
        return t

    def find_field(self, cls: str, name: str) -> FieldInfo | None:
        c = self.classes.get(cls)
        return c.all_fields.get(name) if c else None

    def expr_inner(self, e: Expr) -> Type:
        if isinstance(e, Literal):
            return {"int": INT, "float": FLOAT, "string": STRING}[e.kind]
        if isinstance(e, Identifier):
            return self.identifier(e)
        if isinstance(e, ThisExpr):
            if self.cur_class is None:
                self.err("SEM019", "'this' can only be used inside a method", e.span)
                return ERROR
            return ClassType(self.cur_class.name)
        if isinstance(e, UnaryExpr):
            t = self.expr(e.operand)
            if is_error(t):
                return ERROR
            if not is_numeric(t):
                self.err("SEM004", f"unary '-' cannot be applied to {t}", e.span)
                return ERROR
            return t
        if isinstance(e, BinaryExpr):
            return self.binary(e)
        if isinstance(e, AssignExpr):
            return self.assign(e)
        if isinstance(e, CallExpr):
            return self.call(e)
        if isinstance(e, MemberAccessExpr):
            return self.member(e)
        if isinstance(e, IndexExpr):
            ot = self.expr(e.obj)
            it = self.expr(e.index)
            if not is_error(it) and it != INT:
                self.err("SEM011", f"array index must be int, found {it}", e.index.span)
            if is_error(ot):
                return ERROR
            if not isinstance(ot, ArrayType):
                self.err("SEM011", f"cannot index a value of type {ot}", e.span)
                return ERROR
            return ot.elem
        if isinstance(e, NewObjectExpr):
            return self.resolve_name(e.class_name, e.span)
        if isinstance(e, NewArrayExpr):
            elem = self.resolve_name(e.elem, e.span)
            st = self.expr(e.size)
            if not is_error(st) and st != INT:
                self.err("SEM011", f"array size must be int, found {st}", e.size.span)
            return ERROR if is_error(elem) else ArrayType(elem)
        if isinstance(e, NewStackExpr):
            elem = self.resolve_name(e.elem, e.span)
            return ERROR if is_error(elem) else StackType(elem)
        raise TypeError(f"unknown expression {type(e).__name__}")  # pragma: no cover

    def identifier(self, e: Identifier) -> Type:
        sym = self.st.lookup(e.name)
        if sym is not None and sym.scope_depth > 0 and sym.kind in (SymbolKind.VARIABLE, SymbolKind.PARAMETER):
            e.info = VarRef("local", sym.unique_name)
            return sym.type
        if self.cur_class is not None:
            f = self.cur_class.all_fields.get(e.name)
            if f is not None:
                e.info = VarRef("field", e.name, f)
                return f.type
        if sym is not None:
            if sym.kind is SymbolKind.VARIABLE:
                e.info = VarRef("global", f"@{e.name}")
                return sym.type
            self.err("SEM001", f"'{e.name}' is a {sym.kind.value}, not a variable", e.span)
            return ERROR
        self.err("SEM001", f"'{e.name}' is not declared", e.span,
                 hint="declare it before use, in a scope that encloses this use")
        return ERROR

    def binary(self, e: BinaryExpr) -> Type:
        lt, rt = self.expr(e.left), self.expr(e.right)
        if e.op == "/" and self.is_zero(e.right):
            self.err("SEM020", "division by constant zero", e.right.span)
        if is_error(lt) or is_error(rt):
            return ERROR
        if e.op in ("*", "/", "-", "+"):
            if is_numeric(lt) and is_numeric(rt):
                return FLOAT if FLOAT in (lt, rt) else INT
        elif e.op == ">":
            if is_numeric(lt) and is_numeric(rt):
                return INT
        elif e.op == "==":
            if (is_numeric(lt) and is_numeric(rt)) or (lt == STRING and rt == STRING):
                return INT
            if isinstance(lt, ClassType) and isinstance(rt, ClassType) and \
                    (self.is_subclass(lt.name, rt.name) or self.is_subclass(rt.name, lt.name)):
                return INT
        self.err("SEM004", f"operator '{e.op}' cannot be applied to {lt} and {rt}", e.span)
        return ERROR

    @staticmethod
    def is_zero(e: Expr) -> bool:
        while isinstance(e, UnaryExpr):
            e = e.operand
        return isinstance(e, Literal) and e.kind in ("int", "float") and e.value == 0

    def assign(self, e: AssignExpr) -> Type:
        tt = self.expr(e.target)
        vt = self.expr(e.value)
        if is_error(tt):
            return ERROR
        if not self.assignable(tt, vt):
            self.err("SEM003", f"cannot assign {vt} to {tt}", e.value.span)
        return tt

    def member(self, e: MemberAccessExpr) -> Type:
        ot = self.expr(e.obj)
        if is_error(ot):
            return ERROR
        if not isinstance(ot, ClassType):
            self.err("SEM018", f"cannot access member '{e.name}' of a value of type {ot}", e.span)
            return ERROR
        f = self.find_field(ot.name, e.name)
        if f is None:
            self.err("SEM017", f"class '{ot.name}' has no field '{e.name}'", e.span)
            return ERROR
        e.info = f
        return f.type

    def check_args(self, e: CallExpr, label: str, params: list[Type]) -> None:
        arg_types = [self.expr(a) for a in e.args]
        if len(e.args) != len(params):
            self.err("SEM007", f"{label} expects {len(params)} argument(s), got {len(e.args)}", e.span)
            return
        for i, (a, at, pt) in enumerate(zip(e.args, arg_types, params), start=1):
            if not self.assignable(pt, at):
                self.err("SEM008", f"argument {i} of {label}: cannot pass {at} as {pt}", a.span)

    def call(self, e: CallExpr) -> Type:
        callee = e.callee
        if isinstance(callee, Identifier):
            m = self.cur_class.all_methods.get(callee.name) if self.cur_class else None
            if m is not None:
                e.info = CallInfo("method", m.name, self.cur_class.name if self.cur_class else "", m, True, [t for _, t in m.params])
                self.check_args(e, f"method '{m.name}'", [t for _, t in m.params])
                return m.ret
            sym = self.st.lookup(callee.name)
            if sym is not None and sym.kind is SymbolKind.FUNCTION:
                info = self.functions[callee.name]
                e.info = CallInfo("func", callee.name, param_types=[t for _, t in info.params])
                self.check_args(e, f"function '{callee.name}'", [t for _, t in info.params])
                return info.ret
            for a in e.args:
                self.expr(a)
            self.err("SEM006", f"call to undeclared function '{callee.name}'", callee.span)
            return ERROR
        if isinstance(callee, MemberAccessExpr):
            ot = self.expr(callee.obj)
            name = callee.name
            if is_error(ot):
                for a in e.args:
                    self.expr(a)
                return ERROR
            if isinstance(ot, StackType):
                if name not in STACK_METHODS:
                    for a in e.args:
                        self.expr(a)
                    self.err("SEM017", f"Stack has no method '{name}'", callee.span,
                             hint="available: push, pop, peek, isEmpty")
                    return ERROR
                e.info = CallInfo("stack", name)
                params = [ot.elem] if name == "push" else []
                arg_types = [self.expr(a) for a in e.args]
                if len(e.args) != STACK_METHODS[name]:
                    self.err("SEM007", f"Stack.{name} expects {STACK_METHODS[name]} argument(s), got {len(e.args)}",
                             e.span)
                elif name == "push" and not self.assignable(ot.elem, arg_types[0]):
                    self.err("SEM012", f"cannot push {arg_types[0]} onto Stack<{ot.elem}>", e.args[0].span)
                del params
                return {"push": VOID, "pop": ot.elem, "peek": ot.elem, "isEmpty": INT}[name]
            if isinstance(ot, ClassType):
                c = self.classes.get(ot.name)
                m = c.all_methods.get(name) if c else None
                if m is None:
                    for a in e.args:
                        self.expr(a)
                    self.err("SEM017", f"class '{ot.name}' has no method '{name}'", callee.span)
                    return ERROR
                callee.info = None
                e.info = CallInfo("method", name, ot.name, m, False, [t for _, t in m.params])
                self.check_args(e, f"method '{ot.name}.{name}'", [t for _, t in m.params])
                return m.ret
            for a in e.args:
                self.expr(a)
            if name in STACK_METHODS:
                self.err("SEM011", f"'{name}' is a Stack method but the value has type {ot}", callee.span)
            else:
                self.err("SEM018", f"cannot call method '{name}' on a value of type {ot}", callee.span)
            return ERROR
        for a in e.args:
            self.expr(a)
        self.err("SEM006", "this expression is not callable", e.span)
        return ERROR


def analyze(program: Program, reporter: ErrorReporter) -> SemanticInfo:
    a = Analyzer(reporter)
    a.check_program(program)
    return SemanticInfo(a.classes, a.functions, a.globals, a.st)
