# Week 5: Semantic Analysis

## Requirement (assignment)

Implement type checking, scope management, function and method validation, and array and stack type consistency. Test the semantic analyzer using programs containing both correct and incorrect semantic constructs.

## Demonstration (actual output of this run)

### Correct program

```text
// Week 5 demo: correct semantic constructs
int limit = 3;
float ratio = 2;                       // int widens to float
Array<int> data = new Array<int>(4);
Stack<float> history = new Stack<float>();

func int square(int n) { return n * n; }

func float average(int a, int b) {
    float sum = a + b;                 // int + int -> int, widened on assignment
    return sum / 2;
}

func int find(int n) {
    int i = 0;
    while (limit > i) {
        if (i == n) return i;
        i = i + 1;
    }
    return -1;
}

class Counter {
    int count;
    func void bump() { count = count + 1; }
    func int get() { return count; }
}

Counter c = new Counter();
c.bump();
data[0] = square(4);
history.push(average(3, 4));
int top = find(2);
```

Errors reported: 0

### Symbol table built during analysis

```text
depth  scope      kind       name            type
0      global     function   square          int
0      global     function   average         float
0      global     function   find            int
0      global     class      Counter         Counter
0      global     variable   limit           int
0      global     variable   ratio           float
0      global     variable   data            Array<int>
0      global     variable   history         Stack<float>
0      global     variable   c               Counter
0      global     variable   top             int
1      square     parameter  n               int
1      average    parameter  a               int
1      average    parameter  b               int
1      average    variable   sum             float
1      find       parameter  n               int
1      find       variable   i               int
```

### Class layout produced

```text
class Counter  (object size 2 slots)
  slot 0: method-table id
  slot 1: field count: int  (declared in Counter)
  method slot 0: bump -> Counter.bump
  method slot 1: get -> Counter.get
```

### Program with semantic errors

```text
int a = "text";                        // SEM003 string into int
int b = missing + 1;                   // SEM001 undeclared
float f = 1.5;
if (f) { a = 1; }                      // SEM005 condition must be int
func int twice(int n) { return n * 2; }
int c = twice(1, 2);                   // SEM007 wrong argument count
int d = twice("x");                    // SEM008 wrong argument type
func int noreturn(int n) { if (n > 0) return 1; }   // SEM010
Array<int> arr = new Array<int>(3);
arr["k"] = 1;                          // SEM011 bad index
Stack<int> st = new Stack<int>();
st.push(2.5);                          // SEM012 element type
int a = 5;                             // SEM002 redeclared
int z = 8 / 0;                         // SEM020
int w = a - "s";                       // SEM004
```

### Diagnostics produced

```text
error[SEM003] week05_errors.zr:1:9: cannot initialise int variable 'a' with string
    int a = "text";                        // SEM003 string into int
            ^^^^^^
error[SEM001] week05_errors.zr:2:9: 'missing' is not declared
    int b = missing + 1;                   // SEM001 undeclared
            ^^^^^^^
    hint: declare it before use, in a scope that encloses this use
error[SEM005] week05_errors.zr:4:5: condition must be int, found float
    if (f) { a = 1; }                      // SEM005 condition must be int
        ^
    hint: use a comparison such as 'x > 0' or 'x == 1'
error[SEM007] week05_errors.zr:6:9: function 'twice' expects 1 argument(s), got 2
    int c = twice(1, 2);                   // SEM007 wrong argument count
            ^^^^^
error[SEM008] week05_errors.zr:7:15: argument 1 of function 'twice': cannot pass string as int
    int d = twice("x");                    // SEM008 wrong argument type
                  ^^^
error[SEM010] week05_errors.zr:8:10: function 'noreturn' may reach its end without returning a value
    func int noreturn(int n) { if (n > 0) return 1; }   // SEM010
             ^^^^^^^^
    hint: add a return statement on every path
error[SEM011] week05_errors.zr:10:5: array index must be int, found string
    arr["k"] = 1;                          // SEM011 bad index
        ^^^
error[SEM012] week05_errors.zr:12:9: cannot push float onto Stack<int>
    st.push(2.5);                          // SEM012 element type
            ^^^
error[SEM002] week05_errors.zr:13:5: 'a' is already declared in this scope
    int a = 5;                             // SEM002 redeclared
        ^
error[SEM020] week05_errors.zr:14:13: division by constant zero
    int z = 8 / 0;                         // SEM020
                ^
error[SEM004] week05_errors.zr:15:11: operator '-' cannot be applied to int and string
    int w = a - "s";                       // SEM004
              ^
```

11 errors reported, each at its own line; the undeclared name on line 2 caused one message, not a chain.

## Test results (expected vs actual)

| Expected behaviour | Actual result |
| --- | --- |
| valid program all five types | PASSED |
| int widens to float in initializer assignment argument and return | PASSED |
| mixed arithmetic result type is float | PASSED |
| int arithmetic result is int and comparison is int | PASSED |
| string equality allowed | PASSED |
| collections have element types | PASSED |
| array indexing and element assignment | PASSED |
| stack operations typed by element | PASSED |
| function call forward reference and recursion | PASSED |
| void function called as statement | PASSED |
| scope shadowing is legal | PASSED |
| for variable scoped to loop | PASSED |
| symbol table log records scopes | PASSED |
| unique names for shadowed locals | PASSED |
| globals recorded with at prefix | PASSED |
| semantic error codes[int x = y;-SEM001] | PASSED |
| semantic error codes[int x = 1; int x = 2;-SEM002] | PASSED |
| semantic error codes[func int f() { return 1; } func int f() { return 2; }-SEM002] | PASSED |
| semantic error codes[func int f(int a, int a) { return a; }-SEM002] | PASSED |
| semantic error codes[int x = "text";-SEM003] | PASSED |
| semantic error codes[int x = 1.5;-SEM003] | PASSED |
| semantic error codes[float f = 1; int i = f;-SEM003] | PASSED |
| semantic error codes[string s = 1;-SEM003] | PASSED |
| semantic error codes[int x = 1 - "a";-SEM004] | PASSED |
| semantic error codes[string s = "a"; int x = s > 1;-SEM004] | PASSED |
| semantic error codes[Array<int> a = new Array<int>(2); int x = a == a;-SEM004] | PASSED |
| semantic error codes[int x = -"a";-SEM004] | PASSED |
| semantic error codes[float f = 1.0; if (f) { }-SEM005] | PASSED |
| semantic error codes[while ("s") { }-SEM005] | PASSED |
| semantic error codes[int x = nope(1);-SEM006] | PASSED |
| semantic error codes[func int f(int a) { return a; } int x = f();-SEM007] | PASSED |
| semantic error codes[func int f(int a) { return a; } int x = f(1, 2);-SEM007] | PASSED |
| semantic error codes[func int f(int a) { return a; } int x = f("s");-SEM008] | PASSED |
| semantic error codes[func int f() { return; }-SEM009] | PASSED |
| semantic error codes[func void f() { return 1; }-SEM009] | PASSED |
| semantic error codes[func int f() { return "s"; }-SEM009] | PASSED |
| semantic error codes[return 1;-SEM009] | PASSED |
| semantic error codes[func int f(int a) { if (a > 0) return 1; }-SEM010] | PASSED |
| semantic error codes[func int f() { }-SEM010] | PASSED |
| semantic error codes[int a = 1; int x = a[0];-SEM011] | PASSED |
| semantic error codes[Array<int> a = new Array<int>(2); int x = a["i"];-SEM011] | PASSED |
| semantic error codes[int a = 1; a.push(2);-SEM011] | PASSED |
| semantic error codes[Array<int> a = new Array<int>(1.5);-SEM011] | PASSED |
| semantic error codes[Stack<int> s = new Stack<int>(); s.push(1.5);-SEM012] | PASSED |
| semantic error codes[Array<int> a = new Array<int>(2); a[0] = "x";-SEM003] | PASSED |
| semantic error codes[Array<int> a = new Array<float>(2);-SEM003] | PASSED |
| semantic error codes[int x = 4 / 0;-SEM020] | PASSED |
| semantic error codes[func void f() { } int x = f();-SEM021] | PASSED |
| error position points at the offending expression | PASSED |
| valid neighbours of error cases pass | PASSED |
| one mistake yields one message no cascade | PASSED |
| several independent errors all reported | PASSED |
| function name is not a variable | PASSED |
| use before declaration in top level statements | PASSED |
| function bodies see all globals regardless of order | PASSED |
| calling method on stack validates name | PASSED |
| pop with argument is wrong arity | PASSED |
