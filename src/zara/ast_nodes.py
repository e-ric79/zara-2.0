"""AST node definitions (shared by both parsers).

Equality ignores spans, semantic annotations and types, so two parsers that
build the same tree compare equal. Semantic analysis fills `type` on
expressions and `info` on nodes that later phases need.
"""
from __future__ import annotations

from dataclasses import dataclass, field, fields, is_dataclass
from typing import Any

from zara.diagnostics import Span


@dataclass
class Node:
    span: Span | None = field(default=None, compare=False, repr=False, kw_only=True)
    info: Any = field(default=None, compare=False, repr=False, kw_only=True)  # semantic annotations for later phases


@dataclass
class Expr(Node):
    type: Any = field(default=None, compare=False, repr=False, kw_only=True)  # filled by semantic analysis


@dataclass
class Stmt(Node):
    pass


@dataclass
class TypeRef(Node):
    name: str  # int float string void Array Stack or a class name
    elem: str | None = None  # element type name for Array / Stack

    def __str__(self) -> str:
        return f"{self.name}<{self.elem}>" if self.elem else self.name


# ---- declarations ---------------------------------------------------------
@dataclass
class Param(Node):
    type_ref: TypeRef
    name: str


@dataclass
class FieldDecl(Node):
    type_ref: TypeRef
    name: str


@dataclass
class FunctionDecl(Node):
    ret_type: TypeRef
    name: str
    params: list[Param]
    body: Block


@dataclass
class ClassDecl(Node):
    name: str
    base: str | None
    fields: list[FieldDecl]
    methods: list[FunctionDecl]


@dataclass
class Program(Node):
    items: list[Node]


# ---- statements -----------------------------------------------------------
@dataclass
class VarDecl(Stmt):
    type_ref: TypeRef
    name: str
    init: Expr | None


@dataclass
class Block(Stmt):
    stmts: list[Node]


@dataclass
class IfStmt(Stmt):
    cond: Expr
    then: Node
    els: Node | None


@dataclass
class WhileStmt(Stmt):
    cond: Expr
    body: Node


@dataclass
class DoWhileStmt(Stmt):
    body: Node
    cond: Expr


@dataclass
class ForStmt(Stmt):
    init: Node | None  # VarDecl or Expr
    cond: Expr | None
    update: Expr | None
    body: Node


@dataclass
class ReturnStmt(Stmt):
    value: Expr | None


@dataclass
class ExprStmt(Stmt):
    expr: Expr


# ---- expressions ----------------------------------------------------------
@dataclass
class BinaryExpr(Expr):
    op: str
    left: Expr
    right: Expr


@dataclass
class UnaryExpr(Expr):
    op: str
    operand: Expr


@dataclass
class AssignExpr(Expr):
    target: Expr
    value: Expr


@dataclass
class CallExpr(Expr):
    callee: Expr
    args: list[Expr]


@dataclass
class MemberAccessExpr(Expr):
    obj: Expr
    name: str


@dataclass
class IndexExpr(Expr):
    obj: Expr
    index: Expr


@dataclass
class NewObjectExpr(Expr):
    class_name: str


@dataclass
class NewArrayExpr(Expr):
    elem: str
    size: Expr


@dataclass
class NewStackExpr(Expr):
    elem: str


@dataclass
class ThisExpr(Expr):
    pass


@dataclass
class Literal(Expr):
    value: Any
    kind: str  # "int" | "float" | "string"


@dataclass
class Identifier(Expr):
    name: str


_HIDDEN = {"span", "info", "type"}


def dump_ast(node: Any, show_types: bool = False, indent: int = 0) -> str:
    """Indented text form of a tree, one node per line (stable, for golden tests)."""
    pad = "  " * indent
    if isinstance(node, list):
        return "\n".join(dump_ast(n, show_types, indent) for n in node)
    if not is_dataclass(node):
        return f"{pad}{node!r}"
    scalars, children = [], []
    for f in fields(node):
        if f.name in _HIDDEN:
            continue
        v = getattr(node, f.name)
        if isinstance(v, (Node, list)) and v != []:
            children.append((f.name, v))
        elif isinstance(v, list):
            scalars.append(f"{f.name}=[]")
        elif v is not None:
            scalars.append(f"{f.name}={v}" if not isinstance(v, str) else f"{f.name}={v!r}")
    head = f"{pad}{type(node).__name__}"
    if scalars:
        head += " " + " ".join(scalars)
    if show_types and isinstance(node, Expr) and node.type is not None:
        head += f" : {node.type}"
    lines = [head]
    for name, v in children:
        if isinstance(v, list):
            lines.append(f"{pad}  .{name}:")
            lines.extend(dump_ast(n, show_types, indent + 2) for n in v)
        else:
            lines.append(f"{pad}  .{name}:")
            lines.append(dump_ast(v, show_types, indent + 2))
    return "\n".join(lines)
