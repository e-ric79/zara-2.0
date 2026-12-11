# Week 6: Syntax-Directed Translation

## Requirement (assignment)

Implement syntax-directed translation rules for Zara expressions, loops and subprograms. Use synthesized attributes to generate intermediate instructions and demonstrate the translation process using sample Zara programs.

## Demonstration (actual output of this run)

### Translation scheme (synthesized attributes: type, place, code)

```text
E -> E1 op E2   E.place = newtemp()
                E.code  = E1.code || E2.code || [E.place = E1.place op E2.place]
literal         place = the constant           code = []
identifier      place = the variable's name    code = []
x = E           code  = E.code || [x = E.place]
while (C) S     Lb: C.code; if_false C.place goto Le; S.code; goto Lb; Le:
do S while (C)  Lb: S.code; C.code; if_true C.place goto Lb
for (I;C;U) S   I.code; Lc: C.code; if_false C.place goto Le; S.code; U.code; goto Lc; Le:
f(a1..an)       args' code; param each; t = call f, n
```

### Attributes computed bottom-up for `int x = 2 * 3 - 4;`

```text
Literal           type=int      place=2      code=[]
Literal           type=int      place=3      code=[]
BinaryExpr        type=int      place=t1     code=[t1 = 2 * 3]
Literal           type=int      place=4      code=[]
BinaryExpr        type=int      place=t2     code=[t1 = 2 * 3; t2 = t1 - 4]
```

Each line is one node; its `place` and `code` are built only from its children's attributes.

### Demonstration program

```text
// Week 6 demo: translation of expressions, loops and subprograms
func int power(int base, int exp) {
    int result = 1;
    for (int i = exp; i > 0; i = i - 1) {
        result = result * base;
    }
    return result;
}
int x = 2 * 3 - 4;
int n = 3;
while (n > 0) { n = n - 1; }
int y = power(2, 5);
```

### Intermediate instructions generated

```text
power(base, exp):
    result = 1
    i = exp
L1:
    t1 = i > 0
    if_false t1 goto L2
    t2 = result * base
    result = t2
    t3 = i - 1
    i = t3
    goto L1
L2:
    return result

__main():
    t1 = 2 * 3
    t2 = t1 - 4
    @x = t2
    @n = 3
L1:
    t3 = @n > 0
    if_false t3 goto L2
    t4 = @n - 1
    @n = t4
    goto L1
L2:
    param 2
    param 5
    t5 = call power, 2
    @y = t5
    return
```

### Check by execution

```text
@x = 2
@n = 0
@y = 32
```
(executed by the TAC interpreter used as a test oracle)

## Test results (expected vs actual)

| Expected behaviour | Actual result |
| --- | --- |
| expression place and code attributes flow bottom up | PASSED |
| precedence is reflected in translation order | PASSED |
| left associativity | PASSED |
| unary minus | PASSED |
| identifier and literal have empty code | PASSED |
| assignment expression value is the target | PASSED |
| int to float conversion inserted | PASSED |
| default initialisation made explicit | PASSED |
| while loop translation | PASSED |
| do while loop translation | PASSED |
| for loop translation | PASSED |
| for with empty condition has no test | PASSED |
| if else translation | PASSED |
| if without else uses one label | PASSED |
| function translation with parameters and return | PASSED |
| function call arguments then params then call | PASSED |
| void call has no result | PASSED |
| void function gets final return | PASSED |
| each function numbers temps and labels from one | PASSED |
| shadowed local uses unique name in code | PASSED |
| attribute trace records type place and code | PASSED |
| translation semantics expressions by execution | PASSED |
| translation semantics loops by execution | PASSED |
| translation semantics if else by execution | PASSED |
