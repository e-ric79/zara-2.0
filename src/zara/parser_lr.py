"""Bottom-up syntax analysis (Week 4): a table-driven SLR(1) shift-reduce parser.

We build the parser tables ourselves from the grammar below:

    grammar -> FIRST/FOLLOW -> LR(0) item sets -> SLR(1) action/goto tables

Conflicts are detected while the tables are filled, resolved by a stated rule
and recorded, so the report can explain them. The parser builds the same AST
as the recursive descent parser.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from zara.ast_nodes import (
    AssignExpr, BinaryExpr, Block, CallExpr, ClassDecl, DoWhileStmt, ExprStmt, FieldDecl, ForStmt,
    FunctionDecl, Identifier, IfStmt, IndexExpr, Literal, MemberAccessExpr, NewArrayExpr, NewObjectExpr,
    NewStackExpr, Param, Program, ReturnStmt, ThisExpr, TypeRef, UnaryExpr, VarDecl, WhileStmt,
)
from zara.diagnostics import ErrorReporter, Phase, Span
from zara.tokens import Token, TokenType as T

EPS: list[str] = []


@dataclass
class Ctx:
    rep: ErrorReporter


Action = Callable[[list[Any], Ctx], Any]


@dataclass
class Production:
    index: int
    lhs: str
    rhs: list[str]
    action: Action

    def __str__(self) -> str:
        return f"{self.lhs} -> {' '.join(self.rhs) if self.rhs else 'ε'}"


# ---------------------------------------------------------------------------
# The grammar. Each production carries the action that builds its AST value.
# Terminals are token lexemes, plus ID INT FLOAT STRING for the literal classes.
# ---------------------------------------------------------------------------
_RAW: list[tuple[str, str, Action | None]] = []


def prod(lhs: str, rhs: str, action: Action | None = None) -> None:
    _RAW.append((lhs, rhs, action))


def _lvalue_check(v: list[Any], c: Ctx) -> AssignExpr:
    target, op, value = v[0], v[1], v[2]
    if not isinstance(target, (Identifier, IndexExpr, MemberAccessExpr)):
        c.rep.report(Phase.SYNTAX, "SYN006", "left side of '=' is not a variable, element or field",
                     target.span or op.span)
    return AssignExpr(target, value, span=op.span)


def _binary(v: list[Any], c: Ctx) -> BinaryExpr:
    return BinaryExpr(v[1].lexeme, v[0], v[2], span=v[1].span)


def _class_decl(v: list[Any], c: Ctx) -> ClassDecl:
    members = v[4]
    return ClassDecl(v[1].lexeme, v[2], [m for m in members if isinstance(m, FieldDecl)],
                     [m for m in members if isinstance(m, FunctionDecl)], span=v[1].span)


prod("program", "items", lambda v, c: Program(v[0], span=v[0][0].span if v[0] else Span(1, 1)))
prod("items", "", lambda v, c: [])
prod("items", "items item", lambda v, c: v[0] + [v[1]])
prod("item", "classDecl")
prod("item", "funcDecl")
prod("item", "statement")

prod("classDecl", "class ID classBase { members }", _class_decl)
prod("classBase", "", lambda v, c: None)
prod("classBase", "extends ID", lambda v, c: v[1].lexeme)
prod("members", "", lambda v, c: [])
prod("members", "members member", lambda v, c: v[0] + [v[1]])
prod("member", "fieldDecl")
prod("member", "funcDecl")
prod("fieldDecl", "type ID ;", lambda v, c: FieldDecl(v[0], v[1].lexeme, span=v[1].span))
prod("funcDecl", "func retType ID ( paramsOpt ) block",
     lambda v, c: FunctionDecl(v[1], v[2].lexeme, v[4], v[6], span=v[2].span))
prod("paramsOpt", "", lambda v, c: [])
prod("paramsOpt", "params")
prod("params", "param", lambda v, c: [v[0]])
prod("params", "params , param", lambda v, c: v[0] + [v[2]])
prod("param", "type ID", lambda v, c: Param(v[0], v[1].lexeme, span=v[1].span))
prod("retType", "void", lambda v, c: TypeRef("void", span=v[0].span))
prod("retType", "type")

prod("type", "int", lambda v, c: TypeRef("int", span=v[0].span))
prod("type", "float", lambda v, c: TypeRef("float", span=v[0].span))
prod("type", "string", lambda v, c: TypeRef("string", span=v[0].span))
prod("type", "Array < elemType >", lambda v, c: TypeRef("Array", v[2], span=v[0].span))
prod("type", "Stack < elemType >", lambda v, c: TypeRef("Stack", v[2], span=v[0].span))
prod("type", "ID", lambda v, c: TypeRef(v[0].lexeme, span=v[0].span))
for _t in ("int", "float", "string", "ID"):
    prod("elemType", _t, lambda v, c: v[0].lexeme)

prod("block", "{ stmts }", lambda v, c: Block(v[1], span=v[0].span))
prod("stmts", "", lambda v, c: [])
prod("stmts", "stmts statement", lambda v, c: v[0] + [v[1]])
for _s in ("varDecl", "ifStmt", "whileStmt", "doWhileStmt", "forStmt", "returnStmt", "block", "exprStmt"):
    prod("statement", _s)

prod("varDecl", "type ID ;", lambda v, c: VarDecl(v[0], v[1].lexeme, None, span=v[1].span))
prod("varDecl", "type ID = expr ;", lambda v, c: VarDecl(v[0], v[1].lexeme, v[3], span=v[1].span))
prod("ifStmt", "if ( expr ) statement", lambda v, c: IfStmt(v[2], v[4], None, span=v[0].span))
prod("ifStmt", "if ( expr ) statement else statement", lambda v, c: IfStmt(v[2], v[4], v[6], span=v[0].span))
prod("whileStmt", "while ( expr ) statement", lambda v, c: WhileStmt(v[2], v[4], span=v[0].span))
prod("doWhileStmt", "do statement while ( expr ) ;", lambda v, c: DoWhileStmt(v[1], v[4], span=v[0].span))
prod("forStmt", "for ( forInit ; optExpr ; optExpr ) statement",
     lambda v, c: ForStmt(v[2], v[4], v[6], v[8], span=v[0].span))
prod("forInit", "", lambda v, c: None)
prod("forInit", "type ID = expr", lambda v, c: VarDecl(v[0], v[1].lexeme, v[3], span=v[1].span))
prod("forInit", "expr")
prod("optExpr", "", lambda v, c: None)
prod("optExpr", "expr")
prod("returnStmt", "return ;", lambda v, c: ReturnStmt(None, span=v[0].span))
prod("returnStmt", "return expr ;", lambda v, c: ReturnStmt(v[1], span=v[0].span))
prod("exprStmt", "expr ;", lambda v, c: ExprStmt(v[0], span=v[0].span))

prod("expr", "assignment")
prod("assignment", "equality")
prod("assignment", "equality = assignment", _lvalue_check)
prod("equality", "relational")
prod("equality", "equality == relational", _binary)
prod("relational", "additive")
prod("relational", "relational > additive", _binary)
prod("additive", "term")
prod("additive", "additive - term", _binary)
prod("additive", "additive + term", _binary)
prod("term", "unary")
prod("term", "term * unary", _binary)
prod("term", "term / unary", _binary)
prod("unary", "- unary", lambda v, c: UnaryExpr("-", v[1], span=v[0].span))
prod("unary", "postfix")
prod("postfix", "primary")
prod("postfix", "postfix [ expr ]", lambda v, c: IndexExpr(v[0], v[2], span=v[1].span))
prod("postfix", "postfix . ID", lambda v, c: MemberAccessExpr(v[0], v[2].lexeme, span=v[2].span))
prod("postfix", "postfix ( argsOpt )", lambda v, c: CallExpr(v[0], v[2], span=v[0].span))
prod("argsOpt", "", lambda v, c: [])
prod("argsOpt", "args")
prod("args", "expr", lambda v, c: [v[0]])
prod("args", "args , expr", lambda v, c: v[0] + [v[2]])
prod("primary", "INT", lambda v, c: Literal(v[0].value, "int", span=v[0].span))
prod("primary", "FLOAT", lambda v, c: Literal(v[0].value, "float", span=v[0].span))
prod("primary", "STRING", lambda v, c: Literal(v[0].value, "string", span=v[0].span))
prod("primary", "ID", lambda v, c: Identifier(v[0].lexeme, span=v[0].span))
prod("primary", "this", lambda v, c: ThisExpr(span=v[0].span))
prod("primary", "( expr )", lambda v, c: v[1])
prod("primary", "new ID ( )", lambda v, c: NewObjectExpr(v[1].lexeme, span=v[1].span))
prod("primary", "new Array < elemType > ( expr )", lambda v, c: NewArrayExpr(v[3], v[6], span=v[0].span))
prod("primary", "new Stack < elemType > ( )", lambda v, c: NewStackExpr(v[3], span=v[0].span))

START = "program"
AUG = "S'"
EOF_SYM = "$"


# ---------------------------------------------------------------------------
# Table construction
# ---------------------------------------------------------------------------
Item = tuple[int, int]  # (production index, dot position)


@dataclass
class Conflict:
    state: int
    terminal: str
    kind: str  # "shift/reduce" or "reduce/reduce"
    detail: str
    resolution: str


@dataclass
class Tables:
    productions: list[Production]
    action: list[dict[str, tuple[str, int]]]
    goto: list[dict[str, int]]
    conflicts: list[Conflict]
    states: list[frozenset[Item]]
    first: dict[str, set[str]]
    follow: dict[str, set[str]]
    nonterminals: set[str]
    terminals: set[str] = field(default_factory=set)

    def item_str(self, item: Item) -> str:
        p = self.productions[item[0]]
        rhs = list(p.rhs)
        rhs.insert(item[1], "•")
        return f"{p.lhs} -> {' '.join(rhs)}"


def build_tables() -> Tables:
    prods = [Production(0, AUG, [START], lambda v, c: v[0])]
    for i, (lhs, rhs, act) in enumerate(_RAW, start=1):
        prods.append(Production(i, lhs, rhs.split(), act or (lambda v, c: v[0])))
    nts = {p.lhs for p in prods}
    terms = {s for p in prods for s in p.rhs if s not in nts} | {EOF_SYM}
    by_lhs: dict[str, list[Production]] = {}
    for p in prods:
        by_lhs.setdefault(p.lhs, []).append(p)

    # FIRST sets (a nonterminal's set contains "" when it can derive the empty string)
    first: dict[str, set[str]] = {n: set() for n in nts}
    changed = True
    while changed:
        changed = False
        for p in prods:
            before = len(first[p.lhs])
            nullable = True
            for s in p.rhs:
                if s in nts:
                    first[p.lhs] |= first[s] - {""}
                    if "" not in first[s]:
                        nullable = False
                        break
                else:
                    first[p.lhs].add(s)
                    nullable = False
                    break
            if nullable:
                first[p.lhs].add("")
            changed |= len(first[p.lhs]) != before

    # FOLLOW sets
    follow: dict[str, set[str]] = {n: set() for n in nts}
    follow[AUG].add(EOF_SYM)
    changed = True
    while changed:
        changed = False
        for p in prods:
            for i, s in enumerate(p.rhs):
                if s not in nts:
                    continue
                before = len(follow[s])
                nullable_rest = True
                for t in p.rhs[i + 1:]:
                    if t in nts:
                        follow[s] |= first[t] - {""}
                        if "" not in first[t]:
                            nullable_rest = False
                            break
                    else:
                        follow[s].add(t)
                        nullable_rest = False
                        break
                if nullable_rest:
                    follow[s] |= follow[p.lhs]
                changed |= len(follow[s]) != before

    # LR(0) item sets
    def closure(items: set[Item]) -> frozenset[Item]:
        result = set(items)
        work = list(items)
        while work:
            pi, dot = work.pop()
            rhs = prods[pi].rhs
            if dot < len(rhs) and rhs[dot] in nts:
                for q in by_lhs[rhs[dot]]:
                    it = (q.index, 0)
                    if it not in result:
                        result.add(it)
                        work.append(it)
        return frozenset(result)

    def goto_set(state: frozenset[Item], sym: str) -> frozenset[Item]:
        moved = {(pi, dot + 1) for pi, dot in state if dot < len(prods[pi].rhs) and prods[pi].rhs[dot] == sym}
        return closure(moved) if moved else frozenset()

    start_state = closure({(0, 0)})
    states: list[frozenset[Item]] = [start_state]
    index = {start_state: 0}
    transitions: list[dict[str, int]] = [{}]
    i = 0
    while i < len(states):
        syms = sorted({prods[pi].rhs[dot] for pi, dot in states[i] if dot < len(prods[pi].rhs)})
        for sym in syms:
            target = goto_set(states[i], sym)
            if target not in index:
                index[target] = len(states)
                states.append(target)
                transitions.append({})
            transitions[i][sym] = index[target]
        i += 1

    tables = Tables(prods, [{} for _ in states], [{} for _ in states], [], states, first, follow, nts, terms)

    def describe_items(state: int, terminal: str) -> str:
        shown = [tables.item_str(it) for it in states[state]
                 if (it[1] < len(prods[it[0]].rhs) and prods[it[0]].rhs[it[1]] == terminal)
                 or it[1] == len(prods[it[0]].rhs)]
        return "; ".join(shown)

    def set_action(state: int, terminal: str, new: tuple[str, int]) -> None:
        old = tables.action[state].get(terminal)
        if old is None or old == new:
            tables.action[state][terminal] = new
            return
        kinds = {old[0], new[0]}
        if kinds == {"s", "r"}:
            shift = old if old[0] == "s" else new
            reduce = old if old[0] == "r" else new
            why = ("dangling else: 'else' binds to the nearest 'if'" if terminal == "else"
                   else "default rule: prefer shift")
            tables.conflicts.append(Conflict(state, terminal, "shift/reduce",
                                             describe_items(state, terminal),
                                             f"shift chosen over reduce by [{prods[reduce[1]]}] ({why})"))
            tables.action[state][terminal] = shift
        else:  # reduce/reduce
            keep = old if old[1] < new[1] else new
            tables.conflicts.append(Conflict(state, terminal, "reduce/reduce", describe_items(state, terminal),
                                             f"earlier production chosen: [{prods[keep[1]]}]"))
            tables.action[state][terminal] = keep

    for si, items in enumerate(states):
        for pi, dot in sorted(items):
            rhs_syms = prods[pi].rhs
            if dot < len(rhs_syms):
                sym2 = rhs_syms[dot]
                if sym2 not in nts:
                    set_action(si, sym2, ("s", transitions[si][sym2]))
            elif pi == 0:
                set_action(si, EOF_SYM, ("acc", 0))
            else:
                for t in sorted(follow[prods[pi].lhs]):
                    set_action(si, t, ("r", pi))
        for sym3, target_state in transitions[si].items():
            if sym3 in nts:
                tables.goto[si][sym3] = target_state
    return tables


_TABLES: Tables | None = None


def get_tables() -> Tables:
    global _TABLES
    if _TABLES is None:
        _TABLES = build_tables()
    return _TABLES


def conflict_report() -> str:
    t = get_tables()
    nt_count = len(t.nonterminals) - 1
    lines = [
        "SLR(1) parser generated from the Zara grammar",
        f"  productions: {len(t.productions) - 1}   states: {len(t.states)}   "
        f"terminals: {len(t.terminals)}   nonterminals: {nt_count}",
        f"  conflicts found: {len(t.conflicts)}",
    ]
    for c in t.conflicts:
        lines += [f"  state {c.state}, lookahead '{c.terminal}': {c.kind} conflict",
                  f"    items:      {c.detail}", f"    resolution: {c.resolution}"]
    if not t.conflicts:
        lines.append("  (none: the grammar is SLR(1))")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# The parser driver
# ---------------------------------------------------------------------------
def terminal_of(tok: Token) -> str:
    if tok.type in (T.ID, T.INT, T.FLOAT, T.STRING):
        return tok.type.value
    if tok.type is T.EOF:
        return EOF_SYM
    return tok.lexeme


@dataclass
class TraceRow:
    step: int
    stack: str
    lookahead: str
    action: str


def _error_code(stack_symbols: list[str], expected: list[str]) -> str:
    """Same code families as the recursive descent parser.

    SLR lookahead sets are coarse, so "expected" alone over-reports ';'. We therefore look at
    the nearest bracket still open on the stack: if its closer is acceptable the error is a
    missing closing bracket (SYN003); otherwise a missing ';' (SYN002); otherwise SYN001.
    """
    pending = {")": 0, "]": 0, "}": 0}
    pair = {"(": ")", "[": "]", "{": "}"}
    opener = None
    for sym in reversed(stack_symbols):
        if sym in pending:
            pending[sym] += 1
        elif sym in pair:
            if pending[pair[sym]] > 0:
                pending[pair[sym]] -= 1
            else:
                opener = sym
                break
    if opener is not None and pair[opener] in expected:
        return "SYN003"
    if ";" in expected:
        return "SYN002"
    return "SYN001"


def parse_lr(tokens: list[Token], reporter: ErrorReporter, trace: list[TraceRow] | None = None) -> Program | None:
    """Parse with the SLR(1) tables. Returns None after the first syntax error (no recovery)."""
    tb = get_tables()
    ctx = Ctx(reporter)
    stack: list[tuple[int, Any, str]] = [(0, None, "")]
    pos = 0
    step = 0
    while True:
        state = stack[-1][0]
        tok = tokens[pos]
        term = terminal_of(tok)
        act = tb.action[state].get(term)
        if trace is not None:
            step += 1
            syms = " ".join(s for _, _, s in stack[1:]) or "(empty)"
            if act is None:
                desc = "ERROR"
            elif act[0] == "s":
                desc = f"shift to state {act[1]}"
            elif act[0] == "r":
                desc = f"reduce by {tb.productions[act[1]]}"
            else:
                desc = "accept"
            trace.append(TraceRow(step, syms, tok.lexeme or "$", desc))
        if act is None:
            expected = sorted(tb.action[state])
            shown = ", ".join(f"'{e}'" for e in expected[:8]) + (" ..." if len(expected) > 8 else "")
            found = "end of file" if tok.type is T.EOF else f"'{tok.lexeme}'"
            code = _error_code([sym for _, _, sym in stack], expected)
            reporter.report(Phase.SYNTAX, code, f"unexpected {found}; expected one of: {shown}", tok.span)
            return None
        kind, arg = act
        if kind == "s":
            stack.append((arg, tok, term))
            pos += 1
        elif kind == "r":
            p = tb.productions[arg]
            n = len(p.rhs)
            values = [e[1] for e in stack[len(stack) - n:]] if n else []
            if n:
                del stack[-n:]
            value = p.action(values, ctx)
            stack.append((tb.goto[stack[-1][0]][p.lhs], value, p.lhs))
        else:
            return stack[-1][1]


def format_trace(rows: list[TraceRow]) -> str:
    out = [f"{'step':<5} {'stack':<44} {'lookahead':<10} action"]
    for r in rows:
        stack = r.stack if len(r.stack) <= 44 else "…" + r.stack[-43:]
        out.append(f"{r.step:<5} {stack:<44} {r.lookahead:<10} {r.action}")
    return "\n".join(out)
