# Week 8: Code Optimization

## Requirement (assignment)

Implement constant folding, dead code elimination and loop-invariant code motion. Demonstrate how these techniques optimize the intermediate code generated in Week 7. Compare the code before and after optimization.

## Demonstration (actual output of this run)

### Demonstration program

```text
// Week 8 demo: constant folding, dead code elimination, loop-invariant code motion
int scale = 3;

func int constants() {
    int x = 2 * 3 - 4;      // folds to 2
    int unused = 9;         // dead store
    int y = x * 10 + 1;     // propagates to 21
    return y;
    y = 0;                  // unreachable
    return 5;
}

func int sumloop(int a, int b, int n) {
    int s = 0;
    int i = n;
    while (i > 0) {
        s = s + a * b;      // a * b does not change in the loop
        i = i - 1;
    }
    return s;
}

func int guarded(int n) {
    if (1 > 2) { n = n + 100; }     // condition is constant false
    int k = 4 / 2;
    return n + k;
}

func int nested(int a, int n) {
    int total = 0;
    for (int i = 0; i > 0 - n; i = i - 1) {
        for (int j = 0; j > 0 - n; j = j - 1) {
            total = total + a * 7 + i;
        }
    }
    return total;
}

int c = constants();
int s = sumloop(3, 4, 5);
int g = guarded(10);
int m = nested(2, 3);
```

### Techniques and pass order

```text
constant folding   evaluate constant operations; block-local constant and copy propagation;
                   constant conditions become goto or disappear; never folds x / 0 or leaves the number range
dead code elim.    unreachable blocks, jumps to the next instruction, unused labels, dead stores
                   (liveness analysis); calls, stores, allocations, stack ops, divisions are never removed
loop-invariant     dominators and natural loops; hoists pure operations whose operands do not change
code motion        in the loop into a new preheader label; globals only if the loop has no call
order              fold -> dce -> licm -> dce, repeated until nothing changes (max 10 rounds)
```

### Before and after, function by function

#### `constants`

Before (Week 7 TAC):

```text
constants():
    t1 = 2 * 3
    t2 = t1 - 4
    x = t2
    unused = 9
    t3 = x * 10
    t4 = t3 + 1
    y = t4
    return y
    y = 0
    return 5
```

After optimization:

```text
constants():
    return 21
```

#### `sumloop`

Before (Week 7 TAC):

```text
sumloop(a, b, n):
    s = 0
    i = n
L1:
    t1 = i > 0
    if_false t1 goto L2
    t2 = a * b
    t3 = s + t2
    s = t3
    t4 = i - 1
    i = t4
    goto L1
L2:
    return s
```

After optimization:

```text
sumloop(a, b, n):
    s = 0
    i = n
    t2 = a * b
L1:
    t1 = i > 0
    if_false t1 goto L2
    t3 = s + t2
    s = t3
    t4 = i - 1
    i = t4
    goto L1
L2:
    return s
```

#### `guarded`

Before (Week 7 TAC):

```text
guarded(n):
    t1 = 1 > 2
    if_false t1 goto L1
    t2 = n + 100
    n = t2
L1:
    t3 = 4 / 2
    k = t3
    t4 = n + k
    return t4
```

After optimization:

```text
guarded(n):
    t4 = n + 2
    return t4
```

### Instruction counts

```text
function   before  after
constants      10      1
sumloop        13     13
guarded         9      2
nested         24     24
__main         16     16
total          72     56
```

### Optimization log (what each pass did)

```text
-- constants, round 1
fold    t1 = 2 * 3  ->  t1 = 6
fold    t2 = t1 - 4  ->  t2 = 2
fold    x = t2  ->  x = 2
fold    t3 = x * 10  ->  t3 = 20
fold    t4 = t3 + 1  ->  t4 = 21
fold    y = t4  ->  y = 21
fold    return y  ->  return 21
dce     unreachable: y = 0
dce     unreachable: return 5
dce     dead store: y = 21
dce     dead store: t4 = 21
dce     dead store: t3 = 20
dce     dead store: unused = 9
dce     dead store: x = 2
dce     dead store: t2 = 2
dce     dead store: t1 = 6
-- sumloop, round 1
licm    hoisted `t2 = a * b` out of the loop headed by L1
dce     removed 1 unused label(s)
-- guarded, round 1
fold    t1 = 1 > 2  ->  t1 = 0
fold    if_false t1 goto L1  ->  goto L1
fold    t3 = 4 / 2  ->  t3 = 2
fold    k = t3  ->  k = 2
fold    t4 = n + k  ->  t4 = n + 2
dce     unreachable: t2 = n + 100
dce     unreachable: n = t2
dce     jump to the next instruction: goto L1
dce     removed 1 unused label(s)
dce     dead store: k = 2
dce     dead store: t3 = 2
dce     dead store: t1 = 0
-- nested, round 1
licm    hoisted `t3 = 0 - n` out of the loop headed by L3
licm    hoisted `t5 = a * 7` out of the loop headed by L3
licm    hoisted `t1 = 0 - n` out of the loop headed by L1
licm    hoisted `t3 = 0 - n` out of the loop headed by L1
licm    hoisted `t5 = a * 7` out of the loop headed by L1
dce     removed 2 unused label(s)
```

### Same behaviour before and after

```text
@c: before = 21, after = 21
@s: before = 60, after = 60
@g: before = 12, after = 12
@m: before = 117, after = 117
```

All globals equal: True

Limitations: propagation is block-local (no global data-flow constant propagation); LICM hoists only pure operations into temporaries that are assigned once; the optimizer is checked by running the TAC interpreter before and after, not by a proof.

## Test results (expected vs actual)

| Expected behaviour | Actual result |
| --- | --- |
| constant expression is folded | PASSED |
| constants propagate through variables | PASSED |
| float folding and widening | PASSED |
| integer division truncates when folded | PASSED |
| overflow wraps like the interpreter | PASSED |
| division by zero is not folded | PASSED |
| constant comparison is folded | PASSED |
| constant true branch becomes jump and false branch disappears | PASSED |
| propagation stops at a label | PASSED |
| global constant forgotten after a call | PASSED |
| global constant used before a call | PASSED |
| string equality not folded | PASSED |
| spec example collapses to return 2 | PASSED |
| unreachable code after return removed | PASSED |
| dead store removed but global store kept | PASSED |
| store overwritten before read removed | PASSED |
| call is never removed but its unused result is dropped | PASSED |
| method call kept | PASSED |
| field array and stack operations kept | PASSED |
| unused labels and jump to next removed | PASSED |
| potential fault not removed when result unused | PASSED |
| invariant product is hoisted before the loop | PASSED |
| variant expression stays in the loop | PASSED |
| hoisting preserves result including zero iterations | PASSED |
| dependent invariants hoisted together | PASSED |
| nested loops hoist out of both | PASSED |
| global operand not hoisted when loop calls a function | PASSED |
| global operand hoisted when loop has no call and no store | PASSED |
| variable assigned in loop is not invariant | PASSED |
| division is never hoisted | PASSED |
| do while loop hoists | PASSED |
| input program is not modified | PASSED |
| optimizer is idempotent | PASSED |
| optimization never increases instruction count | PASSED |
| demo program shrinks | PASSED |
| single pass selection | PASSED |
| samples behave identically after optimization[week05_valid.zr] | PASSED |
| samples behave identically after optimization[week06_sdt.zr] | PASSED |
| samples behave identically after optimization[week07_tac.zr] | PASSED |
| samples behave identically after optimization[week08_optimize.zr] | PASSED |
| optimized program equivalent to original[array] | PASSED |
| optimized program equivalent to original[factorial] | PASSED |
| optimized program equivalent to original[fib] | PASSED |
| optimized program equivalent to original[float] | PASSED |
| optimized program equivalent to original[gcd] | PASSED |
| optimized program equivalent to original[oop] | PASSED |
| optimized program equivalent to original[short] | PASSED |
| optimized program equivalent to original[stack] | PASSED |
