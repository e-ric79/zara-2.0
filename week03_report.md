# Week 3: Syntax Analysis - Top-Down Parsing

## Requirement (assignment)

Implement a recursive descent parser recognising expressions, conditional statements, for loops, while loops, do-while loops and subprograms. Test with valid and invalid Zara programs.

## Demonstration (actual output of this run)

### Valid program

```text
// Week 3 demo: expressions, conditionals, for, while, do-while, subprograms
func int fact(int n) {
    int r = 1;
    for (int i = n; i > 0; i = i - 1) { r = r * i; }
    return r;
}
func int gcd(int a, int b) {
    while (b > 0) {
        int t = b;
        b = a - (a / b) * b;
        a = t;
    }
    return a;
}
int total = 0;
int k = 3;
do { total = total + k; k = k - 1; } while (k > 0);
if (total == 6) total = fact(3); else total = 0;
```

Syntax errors reported: 0. Top-level items parsed: 6.

### Abstract syntax tree (first 60 lines)

```text
Program
  .items:
    FunctionDecl name='fact'
      .ret_type:
        TypeRef name='int'
      .params:
        Param name='n'
          .type_ref:
            TypeRef name='int'
      .body:
        Block
          .stmts:
            VarDecl name='r'
              .type_ref:
                TypeRef name='int'
              .init:
                Literal value=1 kind='int'
            ForStmt
              .init:
                VarDecl name='i'
                  .type_ref:
                    TypeRef name='int'
                  .init:
                    Identifier name='n'
              .cond:
                BinaryExpr op='>'
                  .left:
                    Identifier name='i'
                  .right:
                    Literal value=0 kind='int'
              .update:
                AssignExpr
                  .target:
                    Identifier name='i'
                  .value:
                    BinaryExpr op='-'
                      .left:
                        Identifier name='i'
                      .right:
                        Literal value=1 kind='int'
              .body:
                Block
                  .stmts:
                    ExprStmt
                      .expr:
                        AssignExpr
                          .target:
                            Identifier name='r'
                          .value:
                            BinaryExpr op='*'
                              .left:
                                Identifier name='r'
                              .right:
                                Identifier name='i'
            ReturnStmt
              .value:
                Identifier name='r'
    FunctionDecl name='gcd'
      .ret_type:
        TypeRef name='int'
```

### Invalid program (one error per line, plus recovery)

```text
int a = ;
if (a > 0 { a = 1; }
do { a = a - 1; } a = 2;
func int broken(int x { return x; }
1 + 2 = 3;
int ok = 5;
int last = 1
```

### Diagnostics produced

```text
error[SYN001] week03_invalid.zr:1:9: unexpected ';', expected an expression
    int a = ;
            ^
error[SYN003] week03_invalid.zr:2:10: expected ')' after the condition, found '{'
    if (a > 0 { a = 1; }
             ^
error[SYN005] week03_invalid.zr:3:19: 'do' body must be followed by 'while'
    do { a = a - 1; } a = 2;
                      ^
    hint: write: do { ... } while (condition);
error[SYN003] week03_invalid.zr:4:22: expected ')' after the parameters, found '{'
    func int broken(int x { return x; }
                         ^
error[SYN006] week03_invalid.zr:5:3: left side of '=' is not a variable, element or field
    1 + 2 = 3;
      ^
error[SYN002] week03_invalid.zr:7:13: expected ';' after the declaration, found end of file
    int last = 1
                ^
```

Recovery: the parser continued after each error and still parsed 5 item(s) (for example `ok` was recognised after the earlier errors).

## Test results (expected vs actual)

| Expected behaviour | Actual result |
| --- | --- |
| empty program | PASSED |
| declarations of all types | PASSED |
| precedence multiplication binds tighter than subtraction | PASSED |
| subtraction is left associative | PASSED |
| plus has same level as minus | PASSED |
| comparison precedence | PASSED |
| assignment is right associative expression | PASSED |
| unary minus and parentheses | PASSED |
| postfix chain | PASSED |
| if else and dangling else binds nearest | PASSED |
| while do while for | PASSED |
| for with empty parts | PASSED |
| for with expression initializer | PASSED |
| function and return | PASSED |
| void function with no params | PASSED |
| class with inheritance | PASSED |
| class typed declaration and object creation | PASSED |
| array indexing assignment | PASSED |
| nested blocks | PASSED |
| ast dump is stable text | PASSED |
| invalid programs report code[int x = ;-SYN001] | PASSED |
| invalid programs report code[int x = 1-SYN002] | PASSED |
| invalid programs report code[if (a { x = 1; }-SYN003] | PASSED |
| invalid programs report code[{ int x = 1;-SYN003] | PASSED |
| invalid programs report code[int = 3;-SYN001] | PASSED |
| invalid programs report code[class { }-SYN001] | PASSED |
| invalid programs report code[class A { 5; }-SYN004] | PASSED |
| invalid programs report code[do { x = 1; } x = 2;-SYN005] | PASSED |
| invalid programs report code[1 + 2 = 3;-SYN006] | PASSED |
| invalid programs report code[else x = 1;-SYN001] | PASSED |
| invalid programs report code[func f() { }-SYN001] | PASSED |
| invalid programs report code[Array<Array<int>> a;-SYN004] | PASSED |
| invalid programs report code[x = new 5;-SYN004] | PASSED |
| invalid programs report code[while a > 0) x = 1;-SYN002] | PASSED |
| invalid programs report code[{ func g() { } }-SYN001] | PASSED |
| error position is reported | PASSED |
| recovery reports several errors | PASSED |
| recovery keeps valid statements | PASSED |
| recovery inside block continues after bad statement | PASSED |
| garbage never hangs or crashes[}] | PASSED |
| garbage never hangs or crashes[{] | PASSED |
| garbage never hangs or crashes[)] | PASSED |
| garbage never hangs or crashes[((((] | PASSED |
| garbage never hangs or crashes[class] | PASSED |
| garbage never hangs or crashes[func] | PASSED |
| garbage never hangs or crashes[for(] | PASSED |
| garbage never hangs or crashes[if] | PASSED |
| garbage never hangs or crashes[int] | PASSED |
| garbage never hangs or crashes[a.] | PASSED |
| garbage never hangs or crashes[new] | PASSED |
| garbage never hangs or crashes[}}}} int x;] | PASSED |
| garbage never hangs or crashes[@@@] | PASSED |
| garbage never hangs or crashes[int x = 1 + ;;; y] | PASSED |
| missing closing paren is one error not a cascade | PASSED |
| missing semicolon is one error and next statement survives | PASSED |
| bad assignment target still reported after earlier errors | PASSED |
