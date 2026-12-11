"""The integrated compiler pipeline (Week 11): lexer -> parser -> semantic analysis -> TAC -> optimizer -> ZIS.

Error policy (proposed team decision): lexical errors are reported and lexing continues; the recursive
descent parser recovers and keeps reporting; semantic analysis runs only if lexing and parsing were clean,
because semantic messages about a broken tree would be noise; no TAC is produced if any error was reported.
The LR parser stops at its first syntax error.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from zara.ast_nodes import Program
from zara.codegen_zis import generate
from zara.diagnostics import ErrorReporter, Phase
from zara.lexer import tokenize
from zara.optimizer import OptResult, optimize
from zara.parser_lr import TraceRow, parse_lr
from zara.parser_rd import parse_rd
from zara.semantic import SemanticInfo, analyze
from zara.tac import IRProgram
from zara.tokens import Token
from zara.translator import translate


@dataclass
class CompileResult:
    source: str
    filename: str
    reporter: ErrorReporter
    tokens: list[Token] = field(default_factory=list)
    program: Program | None = None
    info: SemanticInfo | None = None
    ir: IRProgram | None = None
    opt: OptResult | None = None
    asm: str | None = None
    lr_trace: list[TraceRow] = field(default_factory=list)
    stage: str = "none"  # last stage that completed: lex, parse, sema, tac, opt, asm

    @property
    def ok(self) -> bool:
        return not self.reporter.has_errors

    def errors(self) -> str:
        return self.reporter.format(self.source)


def suppress_cascades(rep: ErrorReporter) -> None:
    """Drop syntax errors on a line that already has a lexical error: the lexical error is the root cause
    (a skipped character or a cut-off string leaves the parser with a damaged line)."""
    bad_lines = {d.span.line for d in rep.diagnostics if d.phase is Phase.LEXICAL}
    rep.diagnostics[:] = [d for d in rep.diagnostics
                          if not (d.phase is Phase.SYNTAX and d.span.line in bad_lines)]


STAGES = ["lex", "parse", "sema", "tac", "opt", "asm"]


def compile_source(source: str, filename: str = "<input>", parser: str = "rd", upto: str = "asm",
                   trace_lr: bool = False, optimize_tac: bool = True) -> CompileResult:
    """Run the pipeline up to and including stage `upto`; stops early when errors were reported."""
    rep = ErrorReporter(filename)
    res = CompileResult(source, filename, rep)
    want = STAGES.index(upto)

    res.tokens = tokenize(source, rep)
    res.stage = "lex"
    if want == 0:
        return res

    if parser == "lr":
        res.program = parse_lr(res.tokens, rep, trace=res.lr_trace if trace_lr else None)
    else:
        res.program = parse_rd(res.tokens, rep)
    res.stage = "parse"
    suppress_cascades(rep)
    if rep.has_errors or res.program is None or want == 1:
        return res

    res.info = analyze(res.program, rep)
    res.stage = "sema"
    if rep.has_errors or want == 2:
        return res

    res.ir = translate(res.program, res.info)
    res.stage = "tac"
    if want == 3:
        return res

    res.opt = optimize(res.ir)
    res.stage = "opt"
    if want == 4:
        return res

    res.asm = generate(res.opt.program if optimize_tac else res.ir)
    res.stage = "asm"
    return res
