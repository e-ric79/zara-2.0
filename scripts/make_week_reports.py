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
REQ.update({
    4: "Develop a bottom-up parser using Shift-Reduce or LR parsing techniques. Support arithmetic expressions, conditionals and loops. Demonstrate parsing operations, identify parsing conflicts and explain how ambiguities are resolved.",
    5: "Implement type checking, scope management, function and method validation, and array and stack type consistency. Test the semantic analyzer using programs containing both correct and incorrect semantic constructs.",
    6: "Implement syntax-directed translation rules for Zara expressions, loops and subprograms. Use synthesized attributes to generate intermediate instructions and demonstrate the translation process using sample Zara programs.",
    7: "Develop a Three-Address Code (TAC) generator for Zara programs. Generate intermediate code for arithmetic operations, control structures and method calls. Test and verify the generated intermediate instructions.",
    8: "Implement constant folding, dead code elimination and loop-invariant code motion. Demonstrate how these techniques optimize the intermediate code generated in Week 7. Compare the code before and after optimization.",
    9: "Extend the Zara compiler to support classes, inheritance, objects and methods. Demonstrate class hierarchies and either method overloading or inheritance. Test object creation and method calls.",
    10: "Extend the Zara compiler to generate low-level assembly or machine instructions for arithmetic expressions, control flow, method calls and object creation. Demonstrate how Zara programs are translated into target instructions.",
    11: "Implement lexical, syntax and semantic error handling. Provide meaningful error messages and appropriate recovery mechanisms. Test the compiler using Zara programs containing errors and demonstrate the fully integrated compiler.",
})
TITLES = {1: "Overview of Compilers and Symbol Table", 2: "Lexical Analysis", 3: "Syntax Analysis - Top-Down Parsing",
          4: "Syntax Analysis - Bottom-Up Parsing", 5: "Semantic Analysis", 6: "Syntax-Directed Translation",
          7: "Intermediate Representation (TAC)", 8: "Code Optimization", 9: "Object-Oriented Code",
          10: "Machine Code Generation", 11: "Error Handling and Recovery"}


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



def front(src: str, name: str):
    """Lex, parse and analyze; returns (program, info, reporter)."""
    from zara.semantic import analyze
    rep = ErrorReporter(name)
    prog = parse_rd(tokenize(src, rep), rep)
    info = analyze(prog, rep) if not rep.has_errors else None
    return prog, info, rep


def week4() -> str:
    from zara.ast_nodes import dump_ast
    from zara.parser_lr import conflict_report, format_trace, get_tables, parse_lr
    out = []
    tb = get_tables()
    out.append("### Parser generated from the grammar (our own SLR(1) table generator)\n\n" + fence(conflict_report()))
    out.append("### Grammar (first 25 of %d productions)\n\n" % (len(tb.productions) - 1)
               + fence("\n".join(f"{p.index:>3}. {p}" for p in tb.productions[1:26])))
    expr = "x = 2 * 3 - 4;"
    rows: list = []
    rep = ErrorReporter()
    parse_lr(tokenize(expr, rep), rep, trace=rows)
    out.append(f"### Parsing operations (shift/reduce trace) for `{expr}`\n\n" + fence(format_trace(rows))
               + "\n\nThe `*` is reduced before the `-`, so multiplication binds tighter. "
               "The shift/reduce trace is the proof that precedence comes from the grammar levels.")
    dangling = "if (a) if (b) x = 1; else x = 2;"
    rows = []
    rep = ErrorReporter()
    prog = parse_lr(tokenize(dangling, rep), rep, trace=rows)
    key = [r for r in rows if r.lookahead == "else"]
    out.append("### Ambiguity resolution: the dangling else\n\n"
               f"Program: `{dangling}`\n\n"
               "An `else` after an inner `if` could belong to either `if`. In state "
               f"{get_tables().conflicts[0].state} the parser can reduce the inner `if` or shift `else`. "
               "The generator records the conflict and resolves it by shifting, which attaches `else` to the nearest `if`.\n\n"
               + fence(format_trace(key[:1])) + "\n\nResulting tree (the else belongs to the inner if):\n\n" + fence(dump_ast(prog)))
    results = []
    for name in ["week01_symbol_table.zr", "week02_tokens.zr", "week03_valid.zr", "week05_valid.zr", "week06_sdt.zr", "week07_tac.zr"]:
        src = (ROOT / "samples" / name).read_text()
        r1, r2 = ErrorReporter(), ErrorReporter()
        a = parse_lr(tokenize(src, r1), r1)
        b = parse_rd(tokenize(src, r2), r2)
        results.append(f"- {name}: LR parse ok = {not r1.has_errors}, same AST as recursive descent = {a == b}")
    out.append("### Both parsers build the same tree\n\n" + "\n".join(results))
    bad = "int a = ;"
    rep = ErrorReporter("bad.zr")
    parse_lr(tokenize(bad, rep), rep)
    out.append("### A syntax error in the LR parser\n\n" + fence(bad + "\n\n" + rep.format(bad))
               + "\n\nLimitation: the LR parser stops at the first syntax error. Error recovery is provided by the recursive descent parser (Week 11).")
    return "\n\n".join(out)


def week5() -> str:
    from zara.semantic import format_class_layouts
    ok = (ROOT / "samples/week05_valid.zr").read_text()
    bad = (ROOT / "samples/week05_errors.zr").read_text()
    prog, info, rep = front(ok, "week05_valid.zr")
    prog2, info2, rep2 = front(bad, "week05_errors.zr")
    return "\n\n".join([
        "### Correct program\n\n" + fence(ok),
        f"Errors reported: {rep.error_count}",
        "### Symbol table built during analysis\n\n" + fence(info.symtab.format_log()),
        "### Class layout produced\n\n" + fence(format_class_layouts(info)),
        "### Program with semantic errors\n\n" + fence(bad),
        "### Diagnostics produced\n\n" + fence(rep2.format(bad)),
        f"{rep2.error_count} errors reported, each at its own line; the undeclared name on line 2 caused one message, not a chain.",
    ])


def week6() -> str:
    from zara.translator import translate
    src = (ROOT / "samples/week06_sdt.zr").read_text()
    prog, info, rep = front(src, "week06_sdt.zr")
    trace: list[str] = []
    ir = translate(prog, info, trace)
    small_src = "int x = 2 * 3 - 4;"
    p2, i2, _ = front(small_src, "small")
    t2: list[str] = []
    translate(p2, i2, t2)
    return "\n\n".join([
        "### Translation scheme (synthesized attributes: type, place, code)\n\n" + fence(
            "E -> E1 op E2   E.place = newtemp()\n"
            "                E.code  = E1.code || E2.code || [E.place = E1.place op E2.place]\n"
            "literal         place = the constant           code = []\n"
            "identifier      place = the variable's name    code = []\n"
            "x = E           code  = E.code || [x = E.place]\n"
            "while (C) S     Lb: C.code; if_false C.place goto Le; S.code; goto Lb; Le:\n"
            "do S while (C)  Lb: S.code; C.code; if_true C.place goto Lb\n"
            "for (I;C;U) S   I.code; Lc: C.code; if_false C.place goto Le; S.code; U.code; goto Lc; Le:\n"
            "f(a1..an)       args' code; param each; t = call f, n"),
        f"### Attributes computed bottom-up for `{small_src}`\n\n" + fence("\n".join(t2))
        + "\n\nEach line is one node; its `place` and `code` are built only from its children's attributes.",
        "### Demonstration program\n\n" + fence(src),
        "### Intermediate instructions generated\n\n" + fence(ir.dump()),
        "### Check by execution\n\n" + exec_summary(ir, ["@x", "@n", "@y"]),
    ])


def exec_summary(ir, names) -> str:
    from zara.interpreter import Interpreter
    state = Interpreter(ir).run_main()
    return fence("\n".join(f"{n} = {state[n]!r}" for n in names)) + "\n(executed by the TAC interpreter used as a test oracle)"


def week7() -> str:
    from zara.translator import translate
    src = (ROOT / "samples/week07_tac.zr").read_text()
    prog, info, rep = front(src, "week07_tac.zr")
    ir = translate(prog, info)
    return "\n\n".join([
        "### Demonstration program\n\n" + fence(src),
        "### Three-address code (quadruples, dump form)\n\n" + fence(ir.dump()),
        "### Instruction set used\n\n" + fence(
            "arithmetic     t = a + b | a - b | a * b | a / b ; t = -a ; t = i2f a\n"
            "comparison     t = a > b ; t = a == b            (result 1 or 0)\n"
            "control        label: ; goto L ; if_true a goto L ; if_false a goto L\n"
            "calls          param a ; t = call f, n ; t = vcall Class.m, n ; return [a]\n"
            "objects        t = new C ; t = o.C.f ; o.C.f = a\n"
            "arrays/stacks  t = newarr T, n ; t = a[i] ; a[i] = v ; t = newstk T ; push s, a ; t = pop s ; peek ; isempty"),
        "### Verification: the TAC is executed and the results checked\n\n"
        + exec_summary(ir, ["@total", "@big", "@avg", "@fact"])
        + "\n\nExpected: total = 42 (40 + 2), big = 12, avg = 10.5, fact = 6.",
    ])

def week8() -> str:
    from zara.interpreter import Interpreter
    from zara.optimizer import optimize
    from zara.translator import translate
    src = (ROOT / "samples/week08_optimize.zr").read_text()
    prog, info, rep = front(src, "week08_optimize.zr")
    ir = translate(prog, info)
    res = optimize(ir)
    a, b = Interpreter(ir).run_main(), Interpreter(res.program).run_main()
    keys = ["@c", "@s", "@g", "@m"]
    focus = []
    for fn in ["constants", "sumloop", "guarded"]:
        focus.append(f"#### `{fn}`\n\nBefore (Week 7 TAC):\n\n" + fence(ir.function(fn).dump())
                     + "\n\nAfter optimization:\n\n" + fence(res.program.function(fn).dump()))
    return "\n\n".join([
        "### Demonstration program\n\n" + fence(src),
        "### Techniques and pass order\n\n" + fence(
            "constant folding   evaluate constant operations; block-local constant and copy propagation;\n"
            "                   constant conditions become goto or disappear; never folds x / 0 or leaves the number range\n"
            "dead code elim.    unreachable blocks, jumps to the next instruction, unused labels, dead stores\n"
            "                   (liveness analysis); calls, stores, allocations, stack ops, divisions are never removed\n"
            "loop-invariant     dominators and natural loops; hoists pure operations whose operands do not change\n"
            "code motion        in the loop into a new preheader label; globals only if the loop has no call\n"
            "order              fold -> dce -> licm -> dce, repeated until nothing changes (max 10 rounds)"),
        "### Before and after, function by function\n\n" + "\n\n".join(focus),
        "### Instruction counts\n\n" + fence(res.report()),
        "### Optimization log (what each pass did)\n\n" + fence("\n".join(res.log)),
        "### Same behaviour before and after\n\n" + fence("\n".join(
            f"{k}: before = {a[k]!r}, after = {b[k]!r}" for k in keys)) + f"\n\nAll globals equal: {a == b}",
        "Limitations: propagation is block-local (no global data-flow constant propagation); "
        "LICM hoists only pure operations into temporaries that are assigned once; "
        "the optimizer is checked by running the TAC interpreter before and after, not by a proof.",
    ])

def week9() -> str:
    from zara.interpreter import Interpreter
    from zara.semantic import format_class_layouts
    from zara.translator import translate
    src = (ROOT / "samples/week09_oop.zr").read_text()
    bad = (ROOT / "samples/week09_oop_errors.zr").read_text()
    prog, info, rep = front(src, "week09_oop.zr")
    ir = translate(prog, info)
    g = Interpreter(ir).run_main()
    _, _, rep2 = front(bad, "week09_oop_errors.zr")
    vt = [f"{c.name}: " + ", ".join(f"[{i}] {m.qualified}" for i, m in enumerate(c.vtable)) for c in info.classes.values()]
    main = [str(i) for i in ir.function("__main").instrs if i.op.value in ("new", "vcall", "param")]
    return "\n\n".join([
        "### Demonstration program (hierarchy Shape -> Rect -> Square, Shape -> Tri)\n\n" + fence(src),
        "### Class layouts: field offsets and method tables\n\n" + fence(format_class_layouts(info))
        + "\n\nA subclass keeps the offsets of inherited fields. An override reuses the slot of the method it replaces, "
        "so a call compiled against `Shape` finds the right method in the table of any subclass.",
        "### Method tables (vtables)\n\n" + fence("\n".join(vt)),
        "### Generated code for methods\n\n" + fence(ir.function("Square.make").dump() + "\n\n" + ir.function("Shape.describe").dump())
        + "\n\n`Shape.describe` calls `area()` through `vcall Shape.area`; at run time the receiver's own table decides which `area` runs.",
        "### Object creation and method calls in the main program (excerpt)\n\n" + fence("\n".join(main[:24])),
        "### Execution results (TAC interpreter)\n\n" + fence("\n".join(
            f"{k} = {g[k]!r}" for k in ["@a0", "@a1", "@a2", "@a3", "@d1", "@d2"]))
        + "\n\nExpected: Shape.area 0; Rect 3x5 = 15; `p` is declared Shape but holds a Square 4x4 = 16 (dynamic dispatch); "
        "Tri 6*5/2 = 15; `describe` = sides*100 + area = 415 for the Rect and 416 for the Square.",
        "### Errors in class declarations and member use\n\n" + fence(bad) + "\n\n" + fence(rep2.format(bad)),
        "Scope (proposed team decision D2/D8): single inheritance, same-signature overriding, no overloading, public members, "
        "no constructor parameters and no `super`.",
    ])

def week10() -> str:
    from zara.codegen_zis import ISA, generate, validate_listing
    from zara.optimizer import optimize
    from zara.translator import translate
    src = (ROOT / "samples/week10_codegen.zr").read_text()
    prog, info, rep = front(src, "week10_codegen.zr")
    ir = translate(prog, info)
    text = generate(ir, annotate=True)
    plain = generate(ir)
    opt = generate(optimize(ir).program)
    small = "func int f(int a, int b) { return a * b + 1; }"
    p2, i2, _ = front(small, "small")
    small_ir = translate(p2, i2)
    return "\n\n".join([
        "### Target machine ZIS (educational register instruction set, text only)\n\n" + fence(
            "registers  R0-R3 (64-bit); R0 carries return values; FP, SP address a stack of 64-bit slots\n"
            "frame      [FP+0] saved FP, [FP+1] return address, [FP+2..] parameters (receiver first),\n"
            "           then locals and temporaries in order of first appearance\n"
            "object     slot 0 = method-table id, fields follow (base-class fields first)\n"
            "tables     .entry  .global  .vtable C: m0, m1, ...  .string strN \"text\"\n"
            "mnemonics  " + " ".join(sorted(ISA))),
        "### One TAC instruction becomes a short fixed template\n\n" + fence(
            "t = a * b        LD R0,[a] / LD R1,[b] / MUL R2,R0,R1 / ST [t],R2\n"
            "x = a            LD R0,[a] / ST [x],R0\n"
            "if_false t goto  LD R0,[t] / JZ R0, Fn.L\n"
            "param a; call    LD R0,[a] / PUSH R0 ... CALL f, n / ST [t],R0\n"
            "t = vcall C.m    PUSH receiver and arguments, VCALL slot(C.m), n / ST [t],R0\n"
            "t = new C        NEWOBJ R0, C / ST [t],R0\n"
            "t = o.f          LD R0,[o] / LDF R1,R0,offset / ST [t],R1"),
        "### Small example\n\n`" + small + "`\n\nTAC:\n\n" + fence(small_ir.function("f").dump())
        + "\n\nZIS:\n\n" + fence(generate(small_ir, annotate=True).split("f:")[1].split("__main:")[0].strip()),
        "### Demonstration program\n\n" + fence(src),
        "### Generated ZIS listing (each TAC instruction shown as a comment above its template)\n\n" + fence(text),
        "### Checks performed on the listing\n\n" + fence(
            f"static validation problems: {validate_listing(plain)}\n"
            f"lines of ZIS from plain TAC:      {len(plain.splitlines())}\n"
            f"lines of ZIS from optimized TAC:  {len(opt.splitlines())}"),
        "**Important:** the ZIS listing is generated and checked for form (known instructions, operand counts, defined labels, "
        "functions, globals and strings, frame slots outside the saved-FP and return-address slots) and compared with expected "
        "text in golden tests. It is **not assembled or executed**, so these results do not show that the generated program "
        "computes the right values; that is covered at the TAC level by the interpreter (Weeks 6-9).",
    ])

def week11() -> str:
    from zara.compiler import compile_source
    from zara.interpreter import Interpreter
    err = (ROOT / "samples/week11_errors.zr").read_text()
    sem = (ROOT / "samples/week11_semantic_errors.zr").read_text()
    ok = (ROOT / "samples/week11_integrated.zr").read_text()
    r1 = compile_source(err, "week11_errors.zr")
    r2 = compile_source(sem, "week11_semantic_errors.zr")
    r3 = compile_source(ok, "week11_integrated.zr")
    g = Interpreter(r3.ir).run_main()
    lr = compile_source("int a = ;\nint b = ;", "two_errors.zr", parser="lr")
    rd = compile_source("int a = ;\nint b = ;", "two_errors.zr", parser="rd")
    return "\n\n".join([
        "### Error handling policy\n\n" + fence(
            "lexical   report the error, skip the bad character or close the cut-off string, keep lexing\n"
            "syntax    recursive descent: phrase-level insertion of a missing ) ] ; } (reported just after the previous\n"
            "          token) plus panic-mode skipping to a statement boundary; the LR parser stops at the first error\n"
            "cascades  a syntax error on a line that already has a lexical error is suppressed (the lexical error is the cause)\n"
            "semantic  runs only when lexing and parsing were clean; an erroneous expression gets an error type so that\n"
            "          one mistake produces one message, not a chain\n"
            "codegen   no TAC or ZIS is produced when any error was reported\n"
            "exit code 0 = compiled, 1 = errors in the program, 2 = usage or unreadable file"),
        "### Lexical and syntax errors in one file\n\n" + fence(err) + "\n\n" + fence(r1.errors() + f"\n\n{r1.reporter.error_count} errors; no code generated"),
        "Line 2 has a bad character and line 3 an unterminated string; each is reported once. Lines 4 and 5 have different "
        "syntax errors and both are found, because the parser recovered after the first one.",
        "### Semantic errors in one file\n\n" + fence(sem) + "\n\n" + fence(r2.errors() + f"\n\n{r2.reporter.error_count} errors; no code generated"),
        "### LR parser versus recursive descent on two errors\n\n" + fence(
            f"input: int a = ;  /  int b = ;\nLR parser:           {lr.reporter.codes()}\nrecursive descent:   {rd.reporter.codes()}")
        + "\n\nThe table-driven LR parser stops at its first error; recovery is implemented in the recursive descent parser, "
        "which is the default driver.",
        "### Fully integrated compile of a program that uses every feature\n\n" + fence(ok)
        + "\n\nCommand: `python -m zara samples/week11_integrated.zr --run-tac` (stages: lex, parse, semantic analysis, TAC, optimizer, ZIS)\n\n"
        + fence("\n".join(f"{k} = {g[k]!r}" for k in ["@ok", "@refused", "@balance", "@xs", "@avg", "@last", "@same"]))
        + f"\n\nThe program also produced a {len(r3.asm.splitlines())}-line ZIS listing (statically validated, not executed). "
        f"TAC size {sum(r3.opt.before.values())} instructions, {sum(r3.opt.after.values())} after optimization.",
        "### Command-line options\n\n" + fence(
            "zarac FILE [--parser rd|lr] [--dump-tokens] [--dump-ast] [--dump-symbols] [--dump-tac] [--dump-opt]\n"
            "           [--dump-asm] [--trace-lr] [--lr-report] [--run-tac] [--no-opt] [-o OUT.zis]"),
    ])


BUILDERS = {1: week1, 2: week2, 3: week3, 4: week4, 5: week5, 6: week6, 7: week7, 8: week8, 9: week9, 10: week10, 11: week11}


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
