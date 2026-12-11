"""Week 11: error handling and recovery across all phases, and the integrated compiler (CLI + pipeline)."""
from pathlib import Path

import pytest

from zara.cli import main
from zara.codegen_zis import validate_listing
from zara.compiler import compile_source
from zara.interpreter import Interpreter

ROOT = Path(__file__).resolve().parent.parent
S = ROOT / "samples"
INTEGRATED = (S / "week11_integrated.zr").read_text()
ERRORS = (S / "week11_errors.zr").read_text()
SEMERR = (S / "week11_semantic_errors.zr").read_text()


# ----------------------------------------------------------------------------- integrated pipeline
def test_integrated_program_compiles_through_every_stage():
    r = compile_source(INTEGRATED, "i.zr")
    assert r.ok and r.stage == "asm"
    assert r.asm and validate_listing(r.asm) == []


def test_integrated_program_computes_expected_values():
    g = Interpreter(compile_source(INTEGRATED, upto="tac").ir).run_main()
    # 200 + 10% = 220; withdraw 50 -> 170; withdraw 1000 refused
    assert (g["@ok"], g["@refused"], g["@balance"]) == (1, 0, 170)
    assert g["@xs"] == [2, 6, 24]            # fact(2), fact(3), fact(4)
    assert g["@avg"] == 10.0                 # (2 + 6 + 24) / 3 = 10 (int division widened to float)
    assert (g["@last"], g["@same"]) == (1, 1)


def test_optimized_pipeline_gives_same_results_as_unoptimized():
    r = compile_source(INTEGRATED)
    assert Interpreter(r.ir).run_main() == Interpreter(r.opt.program).run_main()


def test_both_parsers_give_same_tree_and_same_tac():
    a = compile_source(INTEGRATED, parser="rd", upto="tac")
    b = compile_source(INTEGRATED, parser="lr", upto="tac")
    assert a.program == b.program
    assert a.ir.dump() == b.ir.dump()


@pytest.mark.parametrize("stage", ["lex", "parse", "sema", "tac", "opt", "asm"])
def test_pipeline_stops_at_requested_stage(stage):
    assert compile_source(INTEGRATED, upto=stage).stage == stage


def test_all_earlier_samples_compile_end_to_end():
    for name in ["week05_valid.zr", "week06_sdt.zr", "week07_tac.zr", "week08_optimize.zr",
                 "week09_oop.zr", "week10_codegen.zr", "week11_integrated.zr"]:
        r = compile_source((S / name).read_text(), name)
        assert r.ok and r.stage == "asm", name


# ----------------------------------------------------------------------------- lexical errors
def test_lexical_errors_do_not_stop_lexing():
    r = compile_source('int a = 1 @ 2; string s = "open;\nint b = 3 $ 4;', upto="lex")
    assert r.reporter.codes().count("LEX001") == 2 and "LEX002" in r.reporter.codes()


def test_illegal_character_reported_once_without_syntax_cascade():
    r = compile_source("int a = 5 @ 2;")
    assert r.reporter.codes() == ["LEX001"]


def test_unterminated_string_reported_once_without_syntax_cascade():
    r = compile_source('string s = "never closed;\nint ok = 1;')
    assert r.reporter.codes() == ["LEX002"]


def test_error_on_later_line_is_still_found_after_lexical_error():
    codes = compile_source(ERRORS).reporter.codes()
    assert codes[:2] == ["LEX001", "LEX002"] and "SYN003" in codes and "SYN001" in codes


# ----------------------------------------------------------------------------- syntax errors and recovery
def test_missing_close_paren_is_recovered_and_next_error_found():
    r = compile_source("int b = (1 + 2;\nint c = 3 +;\nint d = 1;")
    assert r.reporter.codes() == ["SYN003", "SYN001"]


def test_each_syntax_error_has_line_column_and_caret():
    r = compile_source("int a = ;")
    d = r.reporter.diagnostics[0]
    assert (d.span.line, d.span.col) == (1, 9)
    text = r.errors()
    assert "samples" not in text and "<input>:1:9" in text and "^" in text


def test_syntax_errors_in_two_functions_both_reported():
    src = "func int f() { return +; }\nfunc int g() { int x = ; return 1; }"
    assert len(compile_source(src).reporter.codes()) >= 2


def test_errors_inside_a_class_body_are_reported_and_parsing_continues():
    src = "class A { int ; func int f() { return 1; } }\nint x = ;"
    r = compile_source(src)
    assert any(d.span.line == 2 for d in r.reporter.diagnostics)


def test_lr_parser_stops_at_first_syntax_error():
    r = compile_source("int a = ;\nint b = ;", parser="lr")
    assert r.reporter.codes() == ["SYN001"]
    assert len(compile_source("int a = ;\nint b = ;", parser="rd").reporter.codes()) == 2


# ----------------------------------------------------------------------------- semantic errors
def test_semantic_errors_all_reported_in_one_run():
    r = compile_source(SEMERR)
    assert sorted(r.reporter.codes()) == ["SEM001", "SEM003", "SEM007", "SEM010", "SEM017"]


def test_semantic_analysis_skipped_when_syntax_is_broken():
    r = compile_source("int a = ;\nint b = undefined;")
    assert r.reporter.codes() == ["SYN001"] and r.stage == "parse"


def test_no_code_generated_when_any_error_was_reported():
    for src in (ERRORS, SEMERR):
        r = compile_source(src)
        assert not r.ok and r.ir is None and r.asm is None


def test_undeclared_name_reported_once_without_chain():
    r = compile_source("int a = missing + 1; int b = a * 2; int c = b - a;")
    assert r.reporter.codes() == ["SEM001"]


def test_every_diagnostic_has_code_phase_and_position():
    for src in (ERRORS, SEMERR):
        for d in compile_source(src).reporter.diagnostics:
            assert d.code[:3] in ("LEX", "SYN", "SEM") and d.span.line >= 1 and d.span.col >= 1 and d.message


# ----------------------------------------------------------------------------- command line
def test_cli_success_message_and_exit_code(capsys):
    assert main([str(S / "week11_integrated.zr")]) == 0
    assert "compiled successfully" in capsys.readouterr().out


def test_cli_errors_go_to_stderr_with_count_and_exit_1(capsys):
    assert main([str(S / "week11_errors.zr")]) == 1
    cap = capsys.readouterr()
    assert "4 errors; no code generated" in cap.err and cap.out == ""


def test_cli_missing_file_exit_2(capsys):
    assert main(["no_such_file.zr"]) == 2
    assert "cannot read" in capsys.readouterr().err


def test_cli_without_arguments_exit_2(capsys):
    assert main([]) == 2


def test_cli_dump_tokens(capsys):
    main([str(S / "week11_integrated.zr"), "--dump-tokens"])
    assert "=== tokens ===" in capsys.readouterr().out


def test_cli_dump_ast_symbols_tac_opt_asm(capsys):
    f = str(S / "week11_integrated.zr")
    for flag, marker in [("--dump-ast", "=== syntax tree ==="), ("--dump-symbols", "=== class layouts ==="),
                         ("--dump-tac", "=== three-address code ==="), ("--dump-opt", "=== optimization report ==="),
                         ("--dump-asm", "=== ZIS listing ===")]:
        assert main([f, flag]) == 0
        assert marker in capsys.readouterr().out, flag


def test_cli_run_tac_prints_globals(capsys):
    main([str(S / "week11_integrated.zr"), "--run-tac"])
    out = capsys.readouterr().out
    assert "@balance = 170" in out and "@same = 1" in out


def test_cli_lr_options(capsys):
    f = str(S / "week11_integrated.zr")
    assert main([f, "--parser", "lr", "--dump-ast"]) == 0
    capsys.readouterr()
    assert main(["--lr-report"]) == 0
    assert "conflict" in capsys.readouterr().out.lower()
    assert main([str(S / "week03_valid.zr"), "--trace-lr"]) == 0
    assert "=== LR trace ===" in capsys.readouterr().out


def test_cli_writes_listing_file(tmp_path, capsys):
    out = tmp_path / "out.zis"
    assert main([str(S / "week10_codegen.zr"), "-o", str(out)]) == 0
    assert validate_listing(out.read_text()) == []


def test_cli_no_opt_gives_longer_or_equal_listing(tmp_path):
    a, b = tmp_path / "a.zis", tmp_path / "b.zis"
    f = str(S / "week08_optimize.zr")
    main([f, "-o", str(a)])
    main([f, "--no-opt", "-o", str(b)])
    assert len(a.read_text().splitlines()) < len(b.read_text().splitlines())


def test_cli_dump_flags_do_not_generate_code_when_errors(capsys):
    assert main([str(S / "week11_semantic_errors.zr"), "--dump-tac"]) == 1
    assert "three-address code" not in capsys.readouterr().out
