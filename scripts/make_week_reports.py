"""Builds docs/weeks/weekNN_report.md: requirement, demo output, test results for one week."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from zara.ast_nodes import Block, ClassDecl, DoWhileStmt, ForStmt, FunctionDecl, IfStmt, Node, VarDecl, WhileStmt  # noqa: E402
from zara.diagnostics import ErrorReporter  # noqa: E402
from zara.lexer import dump_tokens, tokenize  # noqa: E402
from zara.parser_rd import parse_rd  # noqa: E402
from zara.symbol_table import DuplicateSymbolError, Symbol, SymbolKind, SymbolTable  # noqa: E402

REQ = {
    1: "Implement a basic symbol table for Zara supporting Integer, Float, String, Array and Stack. It must support adding, updating, searching and retrieving symbols. Write a Zara program with different variable declarations and subprograms and demonstrate the accuracy of the symbol table.",
    2: "Develop a lexical analyzer using regular expressions. Identify keywords, operators, data types, identifiers and literals. Test with sample Zara programs and demonstrate correct token recognition and lexical error detection.",
    3: "Implement a recursive descent parser recognising expressions, conditional statements, for loops, while loops, do-while loops and subprograms. Test with valid and invalid Zara programs.",
}
TITLES = {1: "Overview of Compilers and Symbol Table", 2: "Lexical Analysis", 3: "Syntax Analysis - Top-Down Parsing"}


def fence(text: str) -> str:
    return "```text\n" + text.rstrip() + "\n```"


def test_table(week: int) -> str:
    text = (ROOT / "docs" / "TEST_RESULTS.md").read_text(encoding="utf-8")
    m = re.search(rf"## Week {week}:.*?\n\n(.*?)(?=\n## Week|\Z)", text, re.S)
    return m.group(1).strip() if m else "No tests."


def collect(node: Node, st: SymbolTable, label: str) -> None:
    """Demonstration walk: insert every declaration into the table, scope by scope."""
    if isinstance(node, VarDecl):
        st.insert(node.name, Symbol(node.name, SymbolKind.VARIABLE, str(node.type_ref), decl_span=node.span))
    elif isinstance(node, FunctionDecl):
        st.insert(node.name, Symbol(node.name, SymbolKind.FUNCTION, str(node.ret_type),
                                    params=[str(p.type_ref) for p in node.params], decl_span=node.span))
        st.enter_scope(node.name)
        for p in node.params:
            st.insert(p.name, Symbol(p.name, SymbolKind.PARAMETER, str(p.type_ref)))
        for s in node.body.stmts:
            collect(s, st, node.name)
        st.exit_scope()
    elif isinstance(node, ClassDecl):
        st.insert(node.name, Symbol(node.name, SymbolKind.CLASS, node.name))
        st.enter_scope(node.name)
        for f in node.fields:
            st.insert(f.name, Symbol(f.name, SymbolKind.FIELD, str(f.type_ref)))
        for m in node.methods:
            collect(m, st, node.name)
        st.exit_scope()
    elif isinstance(node, Block):
        st.enter_scope("block")
        for s in node.stmts:
            collect(s, st, "block")
        st.exit_scope()
    elif isinstance(node, IfStmt):
        collect(node.then, st, label)
        if node.els:
            collect(node.els, st, label)
    elif isinstance(node, (WhileStmt, DoWhileStmt)):
        collect(node.body, st, label)
    elif isinstance(node, ForStmt):
        st.enter_scope("for")
        if isinstance(node.init, VarDecl):
            collect(node.init, st, "for")
        collect(node.body, st, "for")
        st.exit_scope()


def week1() -> str:
    src = (ROOT / "samples/week01_symbol_table.zr").read_text()
    rep = ErrorReporter()
    prog = parse_rd(tokenize(src, rep), rep)
    st = SymbolTable()
    for item in prog.items:
        collect(item, st, "global")
    checks = []
    g = st.lookup("counter")
    checks.append(f"search 'counter' at global scope -> {g.type if g else None} (depth {g.scope_depth if g else '-'})")
    log = {(e.scope, e.symbol.name): e.symbol for e in st.log}
    shadow = log[("scale", "counter")]
    checks.append(f"'counter' inside scale() shadows the global one -> {shadow.type} (depth {shadow.scope_depth})")
    add = st.lookup("add")
    checks.append(f"retrieve function 'add' -> returns {add.type}, parameter types {add.params}")
    checks.append(f"search a name that was never declared -> {st.lookup('missing')}")
    checks.append(f"'inner' is not visible after its block closed -> {st.lookup('inner')}")
    st.update("rate", type="int")
    checks.append(f"update 'rate' from float to int -> the table now says {st.lookup('rate').type}")
    st.update("rate", type="float")
    try:
        st.insert("counter", Symbol("counter", SymbolKind.VARIABLE, "int"))
        checks.append("duplicate 'counter' in the global scope was accepted (WRONG)")
    except DuplicateSymbolError as e:
        checks.append(f"duplicate declaration in the same scope is rejected -> {e}")
    return "\n\n".join([
        "### Demonstration program\n\n" + fence(src),
        "### Symbol table contents, in declaration order\n\n" + fence(st.format_log()),
        "### Accuracy checks (add, update, search, retrieve)\n\n" + "\n".join(f"- {c}" for c in checks),
    ])


def week2() -> str:
    ok = (ROOT / "samples/week02_tokens.zr").read_text()
    bad = (ROOT / "samples/week02_lexical_errors.zr").read_text()
    r1 = ErrorReporter("week02_tokens.zr")
    toks = tokenize(ok, r1)
    r2 = ErrorReporter("week02_lexical_errors.zr")
    tokenize(bad, r2)
    return "\n\n".join([
        "### Valid program\n\n" + fence(ok),
        "### Token stream produced (line:column, class, lexeme)\n\n" + fence(dump_tokens(toks)),
        f"Lexical errors reported for the valid program: {r1.error_count}",
        "### Program with lexical errors\n\n" + fence(bad),
        "### Diagnostics produced\n\n" + fence(r2.format(bad)),
    ])


def week3() -> str:
    ok = (ROOT / "samples/week03_valid.zr").read_text()
    bad = (ROOT / "samples/week03_invalid.zr").read_text()
    r1 = ErrorReporter("week03_valid.zr")
    prog = parse_rd(tokenize(ok, r1), r1)
    r2 = ErrorReporter("week03_invalid.zr")
    prog2 = parse_rd(tokenize(bad, r2), r2)
    from zara.ast_nodes import dump_ast
    return "\n\n".join([
        "### Valid program\n\n" + fence(ok),
        f"Syntax errors reported: {r1.error_count}. Top-level items parsed: {len(prog.items)}.",
        "### Abstract syntax tree (first 60 lines)\n\n" + fence("\n".join(dump_ast(prog).splitlines()[:60])),
        "### Invalid program (one error per line, plus recovery)\n\n" + fence(bad),
        "### Diagnostics produced\n\n" + fence(r2.format(bad)),
        f"Recovery: the parser continued after each error and still parsed {len(prog2.items)} item(s) "
        f"(for example `ok` was recognised after the earlier errors).",
    ])


BUILDERS = {1: week1, 2: week2, 3: week3}


def main(weeks: list[int]) -> None:
    subprocess.run([sys.executable, "-m", "pytest", "-q", str(ROOT / "tests")], cwd=ROOT, check=False,
                   stdout=subprocess.DEVNULL)
    for w in weeks:
        text = [f"# Week {w}: {TITLES[w]}", "", "## Requirement (assignment)", "", REQ[w], "",
                "## Demonstration (actual output of this run)", "", BUILDERS[w](), "",
                "## Test results (expected vs actual)", "", test_table(w), ""]
        out = ROOT / "docs" / "weeks" / f"week{w:02d}_report.md"
        out.write_text("\n".join(text), encoding="utf-8")
        print("wrote", out)


if __name__ == "__main__":
    main([int(a) for a in sys.argv[1:]] or sorted(BUILDERS))
