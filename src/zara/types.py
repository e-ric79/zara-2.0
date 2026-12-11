"""Zara types (section B of the specification)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Type:
    def __str__(self) -> str:  # pragma: no cover - overridden
        return "?"


@dataclass(frozen=True)
class PrimitiveType(Type):
    name: str

    def __str__(self) -> str:
        return self.name


@dataclass(frozen=True)
class VoidType(Type):
    def __str__(self) -> str:
        return "void"


@dataclass(frozen=True)
class ErrorType(Type):
    """Assigned after a reported error; accepted everywhere so one mistake gives one message."""

    def __str__(self) -> str:
        return "<error>"


@dataclass(frozen=True)
class ArrayType(Type):
    elem: Type

    def __str__(self) -> str:
        return f"Array<{self.elem}>"


@dataclass(frozen=True)
class StackType(Type):
    elem: Type

    def __str__(self) -> str:
        return f"Stack<{self.elem}>"


@dataclass(frozen=True)
class ClassType(Type):
    name: str

    def __str__(self) -> str:
        return self.name


INT = PrimitiveType("int")
FLOAT = PrimitiveType("float")
STRING = PrimitiveType("string")
VOID = VoidType()
ERROR = ErrorType()


def is_numeric(t: Type) -> bool:
    return t == INT or t == FLOAT


def is_error(t: Type) -> bool:
    return isinstance(t, ErrorType)


def type_tag(t: Type) -> str:
    """Tag carried by TAC instructions: how an operation treats its operands."""
    if t == INT:
        return "int"
    if t == FLOAT:
        return "float"
    if t == STRING:
        return "string"
    return "ref"
