# Week 11: Error Handling and Recovery

## Requirement (assignment)

Implement lexical, syntax and semantic error handling. Provide meaningful error messages and appropriate recovery mechanisms. Test the compiler using Zara programs containing errors and demonstrate the fully integrated compiler.

## Demonstration (actual output of this run)

### Error handling policy

```text
lexical   report the error, skip the bad character or close the cut-off string, keep lexing
syntax    recursive descent: phrase-level insertion of a missing ) ] ; } (reported just after the previous
          token) plus panic-mode skipping to a statement boundary; the LR parser stops at the first error
cascades  a syntax error on a line that already has a lexical error is suppressed (the lexical error is the cause)
semantic  runs only when lexing and parsing were clean; an erroneous expression gets an error type so that
          one mistake produces one message, not a chain
codegen   no TAC or ZIS is produced when any error was reported
exit code 0 = compiled, 1 = errors in the program, 2 = usage or unreadable file
```

### Lexical and syntax errors in one file

```text
// Week 11 demo: errors from every phase in one file
int a = 5 @ 2;                 // LEX001 illegal character
string s = "unterminated;      // LEX002 unterminated string
int b = (1 + 2;                // SYN missing ')'
int c = 3 +;                   // SYN missing operand
int d = 1;
```

```text
error[LEX001] week11_errors.zr:2:11: illegal character '@'
    int a = 5 @ 2;                 // LEX001 illegal character
              ^
error[LEX002] week11_errors.zr:3:12: unterminated string literal
    string s = "unterminated;      // LEX002 unterminated string
               ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
    hint: add a closing double quote on the same line
error[SYN003] week11_errors.zr:4:15: expected ')' to close the parenthesis, found ';'
    int b = (1 + 2;                // SYN missing ')'
                  ^
error[SYN001] week11_errors.zr:5:12: unexpected ';', expected an expression
    int c = 3 +;                   // SYN missing operand
               ^

4 errors; no code generated
```

Line 2 has a bad character and line 3 an unterminated string; each is reported once. Lines 4 and 5 have different syntax errors and both are found, because the parser recovered after the first one.

### Semantic errors in one file

```text
// Week 11 demo: syntactically valid, semantically wrong; every error is reported, no code is generated
class Box { int w; func int area() { return w * w; } }
Box b = new Box();
int x = b.height;              // SEM017
int y = b.area(1);             // SEM007
float f = "text";              // SEM003
int z = undefined_name + 1;    // SEM001
func int g() { }               // SEM010
```

```text
error[SEM017] week11_semantic_errors.zr:4:11: class 'Box' has no field 'height'
    int x = b.height;              // SEM017
              ^^^^^^
error[SEM007] week11_semantic_errors.zr:5:11: method 'Box.area' expects 0 argument(s), got 1
    int y = b.area(1);             // SEM007
              ^^^^
error[SEM003] week11_semantic_errors.zr:6:11: cannot initialise float variable 'f' with string
    float f = "text";              // SEM003
              ^^^^^^
error[SEM001] week11_semantic_errors.zr:7:9: 'undefined_name' is not declared
    int z = undefined_name + 1;    // SEM001
            ^^^^^^^^^^^^^^
    hint: declare it before use, in a scope that encloses this use
error[SEM010] week11_semantic_errors.zr:8:10: function 'g' may reach its end without returning a value
    func int g() { }               // SEM010
             ^
    hint: add a return statement on every path

5 errors; no code generated
```

### LR parser versus recursive descent on two errors

```text
input: int a = ;  /  int b = ;
LR parser:           ['SYN001']
recursive descent:   ['SYN001', 'SYN001']
```

The table-driven LR parser stops at its first error; recovery is implemented in the recursive descent parser, which is the default driver.

### Fully integrated compile of a program that uses every feature

```text
// Week 11 demo: one program that uses every feature of Zara, compiled end to end
class Account {
    int balance;
    func void deposit(int amount) { balance = balance + amount; }
    func int withdraw(int amount) {
        if (amount > balance) return 0;      // refused
        balance = balance - amount;
        return 1;
    }
    func int get() { return balance; }
}

class Savings extends Account {
    int rate;                                // percent
    func void addInterest() { deposit(balance * rate / 100); }
}

func int fact(int n) {
    if (n > 1) return n * fact(n - 1);
    return 1;
}

func float mean(Array<int> xs, int n) {
    int total = 0;
    int i = 0;
    while (n > i) { total = total + xs[i]; i = i + 1; }
    return total / n;
}

Savings s = new Savings();
s.rate = 10;
s.deposit(200);
s.addInterest();
int ok = s.withdraw(50);
int refused = s.withdraw(1000);
int balance = s.get();

Array<int> xs = new Array<int>(3);
for (int k = 0; 3 > k; k = k + 1) { xs[k] = fact(k + 2); }
float avg = mean(xs, 3);

Stack<int> history = new Stack<int>();
history.push(balance);
history.push(ok);
int last = history.pop();
string tag = "ready";
int same = tag == "ready";
```

Command: `python -m zara samples/week11_integrated.zr --run-tac` (stages: lex, parse, semantic analysis, TAC, optimizer, ZIS)

```text
@ok = 1
@refused = 0
@balance = 170
@xs = [2, 6, 24]
@avg = 10.0
@last = 1
@same = 1
```

The program also produced a 259-line ZIS listing (statically validated, not executed). TAC size 94 instructions, 94 after optimization.

### Command-line options

```text
zarac FILE [--parser rd|lr] [--dump-tokens] [--dump-ast] [--dump-symbols] [--dump-tac] [--dump-opt]
           [--dump-asm] [--trace-lr] [--lr-report] [--run-tac] [--no-opt] [-o OUT.zis]
```

## Test results (expected vs actual)

| Expected behaviour | Actual result |
| --- | --- |
| integrated program compiles through every stage | PASSED |
| integrated program computes expected values | PASSED |
| optimized pipeline gives same results as unoptimized | PASSED |
| both parsers give same tree and same tac | PASSED |
| pipeline stops at requested stage[lex] | PASSED |
| pipeline stops at requested stage[parse] | PASSED |
| pipeline stops at requested stage[sema] | PASSED |
| pipeline stops at requested stage[tac] | PASSED |
| pipeline stops at requested stage[opt] | PASSED |
| pipeline stops at requested stage[asm] | PASSED |
| all earlier samples compile end to end | PASSED |
| lexical errors do not stop lexing | PASSED |
| illegal character reported once without syntax cascade | PASSED |
| unterminated string reported once without syntax cascade | PASSED |
| error on later line is still found after lexical error | PASSED |
| missing close paren is recovered and next error found | PASSED |
| each syntax error has line column and caret | PASSED |
| syntax errors in two functions both reported | PASSED |
| errors inside a class body are reported and parsing continues | PASSED |
| lr parser stops at first syntax error | PASSED |
| semantic errors all reported in one run | PASSED |
| semantic analysis skipped when syntax is broken | PASSED |
| no code generated when any error was reported | PASSED |
| undeclared name reported once without chain | PASSED |
| every diagnostic has code phase and position | PASSED |
| cli success message and exit code | PASSED |
| cli errors go to stderr with count and exit 1 | PASSED |
| cli missing file exit 2 | PASSED |
| cli without arguments exit 2 | PASSED |
| cli dump tokens | PASSED |
| cli dump ast symbols tac opt asm | PASSED |
| cli run tac prints globals | PASSED |
| cli lr options | PASSED |
| cli writes listing file | PASSED |
| cli no opt gives longer or equal listing | PASSED |
| cli dump flags do not generate code when errors | PASSED |
