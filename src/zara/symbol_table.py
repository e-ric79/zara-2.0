"""Scoped symbol table (Week 1).

A stack of scopes, each a hash table, linked to its parent. Lookup walks from
the innermost scope outwards, so inner declarations shadow outer ones.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from zara.diagnostics import Span


class SymbolKind(Enum):
    VARIABLE = "variable"
    PARAMETER = "parameter"
    FUNCTION = "function"
    CLASS = "class"
    FIELD = "field"
    METHOD = "method"


@dataclass
class Symbol:
    name: str
    kind: SymbolKind
    type: Any = None  # a zara.types.Type, kept generic so this module stands alone
    scope_depth: int = 0
    unique_name: str = ""
    decl_span: Span | None = None
    params: list[Any] | None = None  # parameter types for functions and methods
    info: Any = None  # free slot for later phases


class DuplicateSymbolError(Exception):
    def __init__(self, name: str) -> None:
        super().__init__(f"'{name}' is already declared in this scope")
        self.name = name


@dataclass
class Scope:
    depth: int
    label: str
    parent: Scope | None
    symbols: dict[str, Symbol] = field(default_factory=dict)


@dataclass
class LogEntry:
    """One insertion, kept so a program's symbol table can be dumped and checked."""
    depth: int
    scope: str
    symbol: Symbol


class SymbolTable:
    def __init__(self) -> None:
        self.global_scope = Scope(0, "global", None)
        self.current = self.global_scope
        self.log: list[LogEntry] = []

    @property
    def current_depth(self) -> int:
        return self.current.depth

    def enter_scope(self, label: str = "block") -> None:
        self.current = Scope(self.current.depth + 1, label, self.current)

    def exit_scope(self) -> None:
        if self.current.parent is None:
            raise RuntimeError("cannot exit the global scope")
        self.current = self.current.parent

    def insert(self, name: str, symbol: Symbol) -> Symbol:
        """Add a symbol to the current scope. Raises on a duplicate in the same scope."""
        if name in self.current.symbols:
            raise DuplicateSymbolError(name)
        symbol.scope_depth = self.current.depth
        if not symbol.unique_name:
            symbol.unique_name = name
        self.current.symbols[name] = symbol
        self.log.append(LogEntry(self.current.depth, self.current.label, symbol))
        return symbol

    def lookup(self, name: str) -> Symbol | None:
        """Retrieve the nearest visible symbol, searching outwards."""
        scope: Scope | None = self.current
        while scope is not None:
            if name in scope.symbols:
                return scope.symbols[name]
            scope = scope.parent
        return None

    def lookup_current_scope(self, name: str) -> Symbol | None:
        return self.current.symbols.get(name)

    def update(self, name: str, **fields: Any) -> Symbol:
        """Change attributes of the nearest visible symbol (for example its type)."""
        sym = self.lookup(name)
        if sym is None:
            raise KeyError(name)
        for key, value in fields.items():
            if not hasattr(sym, key):
                raise AttributeError(f"Symbol has no attribute '{key}'")
            setattr(sym, key, value)
        return sym

    def format_log(self) -> str:
        rows = ["depth  scope      kind       name            type"]
        for e in self.log:
            s = e.symbol
            rows.append(f"{e.depth:<6} {e.scope:<10} {s.kind.value:<10} {s.unique_name:<15} {s.type}")
        return "\n".join(rows)
