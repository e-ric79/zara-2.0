# Week 4: Syntax Analysis - Bottom-Up Parsing

## Requirement (assignment)

Develop a bottom-up parser using Shift-Reduce or LR parsing techniques. Support arithmetic expressions, conditionals and loops. Demonstrate parsing operations, identify parsing conflicts and explain how ambiguities are resolved.

## Demonstration (actual output of this run)

### Parser generated from the grammar (our own SLR(1) table generator)

```text
SLR(1) parser generated from the Zara grammar
  productions: 90   states: 172   terminals: 39   nonterminals: 38
  conflicts found: 1
  state 140, lookahead 'else': shift/reduce conflict
    items:      ifStmt -> if ( expr ) statement •; ifStmt -> if ( expr ) statement • else statement
    resolution: shift chosen over reduce by [ifStmt -> if ( expr ) statement] (dangling else: 'else' binds to the nearest 'if')
```

### Grammar (first 25 of 90 productions)

```text
  1. program -> items
  2. items -> ε
  3. items -> items item
  4. item -> classDecl
  5. item -> funcDecl
  6. item -> statement
  7. classDecl -> class ID classBase { members }
  8. classBase -> ε
  9. classBase -> extends ID
 10. members -> ε
 11. members -> members member
 12. member -> fieldDecl
 13. member -> funcDecl
 14. fieldDecl -> type ID ;
 15. funcDecl -> func retType ID ( paramsOpt ) block
 16. paramsOpt -> ε
 17. paramsOpt -> params
 18. params -> param
 19. params -> params , param
 20. param -> type ID
 21. retType -> void
 22. retType -> type
 23. type -> int
 24. type -> float
 25. type -> string
```

### Parsing operations (shift/reduce trace) for `x = 2 * 3 - 4;`

```text
step  stack                                        lookahead  action
1     (empty)                                      x          reduce by items -> ε
2     items                                        x          shift to state 7
3     items ID                                     =          reduce by primary -> ID
4     items primary                                =          reduce by postfix -> primary
5     items postfix                                =          reduce by unary -> postfix
6     items unary                                  =          reduce by term -> unary
7     items term                                   =          reduce by additive -> term
8     items additive                               =          reduce by relational -> additive
9     items relational                             =          reduce by equality -> relational
10    items equality                               =          shift to state 55
11    items equality =                             2          shift to state 8
12    items equality = INT                         *          reduce by primary -> INT
13    items equality = primary                     *          reduce by postfix -> primary
14    items equality = postfix                     *          reduce by unary -> postfix
15    items equality = unary                       *          reduce by term -> unary
16    items equality = term                        *          shift to state 73
17    items equality = term *                      3          shift to state 8
18    items equality = term * INT                  -          reduce by primary -> INT
19    items equality = term * primary              -          reduce by postfix -> primary
20    items equality = term * postfix              -          reduce by unary -> postfix
21    items equality = term * unary                -          reduce by term -> term * unary
22    items equality = term                        -          reduce by additive -> term
23    items equality = additive                    -          shift to state 52
24    items equality = additive -                  4          shift to state 8
25    items equality = additive - INT              ;          reduce by primary -> INT
26    items equality = additive - primary          ;          reduce by postfix -> primary
27    items equality = additive - postfix          ;          reduce by unary -> postfix
28    items equality = additive - unary            ;          reduce by term -> unary
29    items equality = additive - term             ;          reduce by additive -> additive - term
30    items equality = additive                    ;          reduce by relational -> additive
31    items equality = relational                  ;          reduce by equality -> relational
32    items equality = equality                    ;          reduce by assignment -> equality
33    items equality = assignment                  ;          reduce by assignment -> equality = assignment
34    items assignment                             ;          reduce by expr -> assignment
35    items expr                                   ;          shift to state 57
36    items expr ;                                 $          reduce by exprStmt -> expr ;
37    items exprStmt                               $          reduce by statement -> exprStmt
38    items statement                              $          reduce by item -> statement
39    items item                                   $          reduce by items -> items item
40    items                                        $          reduce by program -> items
41    program                                      $          accept
```

The `*` is reduced before the `-`, so multiplication binds tighter. The shift/reduce trace is the proof that precedence comes from the grammar levels.

### Ambiguity resolution: the dangling else

Program: `if (a) if (b) x = 1; else x = 2;`

An `else` after an inner `if` could belong to either `if`. In state 140 the parser can reduce the inner `if` or shift `else`. The generator records the conflict and resolves it by shifting, which attaches `else` to the nearest `if`.

```text
step  stack                                        lookahead  action
49    items if ( expr ) if ( expr ) expr ;         else       reduce by exprStmt -> expr ;
```

Resulting tree (the else belongs to the inner if):

```text
Program
  .items:
    IfStmt
      .cond:
        Identifier name='a'
      .then:
        IfStmt
          .cond:
            Identifier name='b'
          .then:
            ExprStmt
              .expr:
                AssignExpr
                  .target:
                    Identifier name='x'
                  .value:
                    Literal value=1 kind='int'
          .els:
            ExprStmt
              .expr:
                AssignExpr
                  .target:
                    Identifier name='x'
                  .value:
                    Literal value=2 kind='int'
```

### Both parsers build the same tree

- week01_symbol_table.zr: LR parse ok = True, same AST as recursive descent = True
- week02_tokens.zr: LR parse ok = True, same AST as recursive descent = True
- week03_valid.zr: LR parse ok = True, same AST as recursive descent = True
- week05_valid.zr: LR parse ok = True, same AST as recursive descent = True
- week06_sdt.zr: LR parse ok = True, same AST as recursive descent = True
- week07_tac.zr: LR parse ok = True, same AST as recursive descent = True

### A syntax error in the LR parser

```text
int a = ;

error[SYN001] bad.zr:1:9: unexpected ';'; expected one of: '(', '-', 'FLOAT', 'ID', 'INT', 'STRING', 'new', 'this'
    int a = ;
            ^
```

Limitation: the LR parser stops at the first syntax error. Error recovery is provided by the recursive descent parser (Week 11).

## Test results (expected vs actual)

| Expected behaviour | Actual result |
| --- | --- |
| lr ast equals recursive descent ast[int x = 1;] | PASSED |
| lr ast equals recursive descent ast[float f = 1.5 * 2 - 3 / 4;] | PASSED |
| lr ast equals recursive descent ast[int x = 1 - 2 - 3;] | PASSED |
| lr ast equals recursive descent ast[int x = 1 - 2 * 3 + 4;] | PASSED |
| lr ast equals recursive descent ast[bool_free = a > b == c;] | PASSED |
| lr ast equals recursive descent ast[a = b = c = 3;] | PASSED |
| lr ast equals recursive descent ast[x = -(1 - 2) * -3;] | PASSED |
| lr ast equals recursive descent ast[if (a > 0) x = 1;] | PASSED |
| lr ast equals recursive descent ast[if (a > 0) x = 1; else x = 2;] | PASSED |
| lr ast equals recursive descent ast[if (a) if (b) x = 1; else x = 2;] | PASSED |
| lr ast equals recursive descent ast[if (a) { if (b) x = 1; } else x = 2;] | PASSED |
| lr ast equals recursive descent ast[while (a > 0) a = a - 1;] | PASSED |
| lr ast equals recursive descent ast[do { a = a - 1; } while (a > 0);] | PASSED |
| lr ast equals recursive descent ast[for (int i = 3; i > 0; i = i - 1) { s = s - i; }] | PASSED |
| lr ast equals recursive descent ast[for (;;) x = 1;] | PASSED |
| lr ast equals recursive descent ast[for (i = 0; i > 1; ) x = 1;] | PASSED |
| lr ast equals recursive descent ast[func int add(int a, int b) { return a - (0 - b); }] | PASSED |
| lr ast equals recursive descent ast[func void ping() { return; }] | PASSED |
| lr ast equals recursive descent ast[func float g(Array<int> a, Stack<float> s, Shape p) { return 1.0; }] | PASSED |
| lr ast equals recursive descent ast[class A { int x; func int get() { return x; } }] | PASSED |
| lr ast equals recursive descent ast[class B extends A { float y; }] | PASSED |
| lr ast equals recursive descent ast[Square s = new Square(); s.side = 4; int a = s.area();] | PASSED |
| lr ast equals recursive descent ast[Array<int> v = new Array<int>(10); v[0] = v[1] - 1;] | PASSED |
| lr ast equals recursive descent ast[Stack<string> k = new Stack<string>(); k.push("a"); string t = k.pop();] | PASSED |
| lr ast equals recursive descent ast[a.b.c(1, 2)[3].d = f(g(1), 2);] | PASSED |
| lr ast equals recursive descent ast[{ int x; { int y = 2; } }] | PASSED |
| lr ast equals recursive descent ast[string s = "hi\\n";] | PASSED |
| lr ast equals recursive descent ast[x = this.y;] | PASSED |
| lr ast equals recursive descent ast[] | PASSED |
| lr ast equals recursive descent ast on sample files[week01_symbol_table.zr] | PASSED |
| lr ast equals recursive descent ast on sample files[week02_tokens.zr] | PASSED |
| lr ast equals recursive descent ast on sample files[week03_valid.zr] | PASSED |
| dangling else binds to nearest if | PASSED |
| precedence and associativity come from the grammar | PASSED |
| assignment is right associative | PASSED |
| exactly one conflict and it is the dangling else | PASSED |
| conflict report explains the resolution | PASSED |
| tables have expected shape | PASSED |
| trace shows shift and reduce steps | PASSED |
| trace of dangling else shows the shift decision | PASSED |
| invalid programs rejected with a syntax code[int x = ;-SYN001] | PASSED |
| invalid programs rejected with a syntax code[int x = 1-SYN002] | PASSED |
| invalid programs rejected with a syntax code[if (a { x = 1; }-SYN003] | PASSED |
| invalid programs rejected with a syntax code[{ int x = 1;-SYN003] | PASSED |
| invalid programs rejected with a syntax code[class { }-SYN001] | PASSED |
| invalid programs rejected with a syntax code[do { x = 1; } x = 2;-SYN001] | PASSED |
| invalid programs rejected with a syntax code[else x = 1;-SYN001] | PASSED |
| invalid assignment target reported like the recursive descent parser | PASSED |
| error message lists expected tokens | PASSED |
| both parsers accept and reject the same programs | PASSED |
