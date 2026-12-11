# Zara Compiler (CCS 3207, 2026, Group X)

An educational compiler for the **Zara** language, built in Python for the CCS 3207 Compiler Construction project
(Option A: intermediate code, optimization and a documented target instruction set; generated code is not run on a processor).

Pipeline: lexer -> parser (recursive descent, or our own table-driven SLR(1) parser) -> semantic analysis ->
syntax-directed translation to three-address code (TAC) -> optimizer -> ZIS target listing.

## Setup

Python 3.11 or newer.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e . pytest mypy
```

Without installing, put `src` on the path: `PYTHONPATH=src python -m zara ...`.

## Running

```bash
zarac samples/week11_integrated.zr                  # compile; prints a success line, exit code 0
zarac prog.zr --dump-tokens --dump-ast              # inspect phases
zarac prog.zr --dump-symbols --dump-tac --dump-opt  # symbol table, TAC, optimized TAC with before/after counts
zarac prog.zr --dump-asm -o prog.zis                # ZIS listing
zarac prog.zr --parser lr --trace-lr                # our SLR(1) parser with a shift/reduce trace
zarac --lr-report                                   # LR table size and the one recorded conflict
zarac prog.zr --run-tac                             # execute the TAC with the interpreter (a test oracle)
```

Exit codes: 0 compiled, 1 errors in the Zara program (printed to stderr; no code is generated), 2 usage or unreadable file.

## Tests and reports

```bash
pytest                      # 400 tests, one file per project week (tests/test_wNN_*.py)
mypy src                    # type check
python scripts/make_week_reports.py 1 2 3 4 5 6 7 8 9 10 11   # rebuild docs/weeks/weekNN_report.md
```

`docs/TEST_RESULTS.md` (written by pytest) lists every test per week as expected behaviour versus actual result.
`docs/weeks/` has one report per project week with real program output.

## Supported language

Types `int`, `float`, `string`, `Array<T>`, `Stack<T>` and classes; `+ - * / > ==` and unary `-`; assignment;
`if`/`else`, `while`, `do`/`while`, `for`; functions `func <type> name(params) { }` (`void` allowed as a return type);
classes with fields, methods, single inheritance (`extends`), method overriding with the same signature, `this`, `new C()`;
`new Array<T>(n)`, indexing, `Stack` methods `push`, `pop`, `peek`, `isEmpty`; `//` and `/* */` comments.
Top-level statements run in a generated `__main`. Comparisons yield int 1 or 0 and conditions must be int.
The full specification and the list of team decisions D1-D12 are in the project specification document.

## Layout

```
src/zara/   tokens lexer diagnostics symbol_table ast_nodes parser_rd parser_lr types semantic
            tac translator interpreter optimizer codegen_zis compiler cli
tests/      test_w01_ ... test_w11_ and shared helpers
samples/    one demonstration program per week (valid and invalid)
docs/       TEST_RESULTS.md and docs/weeks/weekNN_report.md
scripts/    make_week_reports.py
```

## Known limitations

- The LR parser stops at the first syntax error; error recovery is in the recursive descent parser.
- The LR grammar has exactly one shift/reduce conflict (dangling `else`), resolved by shifting.
- Uninitialised `Array`, `Stack` and object variables are not checked statically; use is a run-time fault in the interpreter.
- Optimizer propagation is block-local; the optimizer is validated by running the TAC interpreter before and after, not proved.
- The ZIS listing is generated, statically checked and compared with expected text. **It is never assembled or executed.**

## Team

| Member | Role in this repository |
| --- | --- |
| (to be filled in by the team) | (each member records their own commits and contributions) |
