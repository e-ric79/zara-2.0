"""Command-line driver: `zarac file.zr [options]` (python -m zara file.zr)."""
from __future__ import annotations

import argparse
import sys
from typing import Sequence

from zara.ast_nodes import dump_ast
from zara.compiler import CompileResult, compile_source
from zara.interpreter import Interpreter, ZaraRuntimeError
from zara.lexer import dump_tokens
from zara.parser_lr import conflict_report, format_trace
from zara.semantic import format_class_layouts


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="zarac", description="Zara educational compiler (CCS 3207)")
    p.add_argument("file", nargs="?", help="Zara source file (.zr)")
    p.add_argument("--parser", choices=["rd", "lr"], default="rd", help="recursive descent (default) or our SLR(1) parser")
    p.add_argument("--dump-tokens", action="store_true", help="print the token stream")
    p.add_argument("--dump-ast", action="store_true", help="print the syntax tree")
    p.add_argument("--dump-symbols", action="store_true", help="print the symbol table log and class layouts")
    p.add_argument("--dump-tac", action="store_true", help="print three-address code")
    p.add_argument("--dump-opt", action="store_true", help="print optimized TAC and the before/after report")
    p.add_argument("--dump-asm", action="store_true", help="print the ZIS listing")
    p.add_argument("--trace-lr", action="store_true", help="print the LR shift/reduce trace (implies --parser lr)")
    p.add_argument("--lr-report", action="store_true", help="print the LR table statistics and conflicts, then exit")
    p.add_argument("--run-tac", action="store_true", help="execute the TAC with the interpreter and print the globals")
    p.add_argument("--no-opt", action="store_true", help="generate ZIS from unoptimized TAC")
    p.add_argument("-o", "--output", help="write the ZIS listing to this file")
    return p


def last_stage(a: argparse.Namespace) -> str:
    if a.dump_asm or a.output:
        return "asm"
    if a.dump_opt:
        return "opt"
    if a.dump_tac or a.run_tac:
        return "tac"
    if a.dump_symbols:
        return "sema"
    if a.dump_ast or a.trace_lr:
        return "parse"
    if a.dump_tokens:
        return "lex"
    return "asm"


def section(title: str, body: str) -> None:
    print(f"=== {title} ===")
    print(body)
    print()


def run(a: argparse.Namespace, src: str) -> CompileResult:
    parser = "lr" if a.trace_lr else a.parser
    res = compile_source(src, a.file, parser=parser, upto=last_stage(a), trace_lr=a.trace_lr, optimize_tac=not a.no_opt)
    if a.dump_tokens:
        section("tokens", dump_tokens(res.tokens))
    if a.trace_lr and res.lr_trace:
        section("LR trace", format_trace(res.lr_trace))
    if res.reporter.has_errors:
        return res
    if a.dump_ast and res.program is not None:
        section("syntax tree", dump_ast(res.program))
    if a.dump_symbols and res.info is not None:
        section("symbol table log", res.info.symtab.format_log())
        section("class layouts", format_class_layouts(res.info))
    if a.dump_tac and res.ir is not None:
        section("three-address code", res.ir.dump())
    if a.dump_opt and res.opt is not None:
        section("optimized three-address code", res.opt.program.dump())
        section("optimization report", res.opt.report())
    if a.run_tac and res.ir is not None:
        try:
            state = Interpreter(res.ir).run_main()
            section("globals after running the TAC", "\n".join(f"{k} = {v!r}" for k, v in state.items()) or "(none)")
        except ZaraRuntimeError as e:
            print(f"runtime error: {e}", file=sys.stderr)
    if res.asm is not None:
        if a.dump_asm:
            section("ZIS listing", res.asm)
        if a.output:
            with open(a.output, "w", encoding="utf-8") as fh:
                fh.write(res.asm)
            print(f"wrote {a.output}")
    return res


def main(argv: Sequence[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    if a.lr_report:
        print(conflict_report())
        return 0
    if not a.file:
        print("zarac: no input file (see --help)", file=sys.stderr)
        return 2
    try:
        with open(a.file, encoding="utf-8") as fh:
            src = fh.read()
    except OSError as e:
        print(f"zarac: cannot read {a.file}: {e.strerror}", file=sys.stderr)
        return 2
    res = run(a, src)
    if res.reporter.has_errors:
        print(res.errors(), file=sys.stderr)
        n = res.reporter.error_count
        print(f"{n} error{'s' if n != 1 else ''}; no code generated", file=sys.stderr)
        return 1
    if not (a.dump_tokens or a.dump_ast or a.dump_symbols or a.dump_tac or a.dump_opt or a.dump_asm
            or a.run_tac or a.trace_lr or a.output):
        print(f"{a.file}: compiled successfully ({res.stage})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
