# Week 10: Machine Code Generation

## Requirement (assignment)

Extend the Zara compiler to generate low-level assembly or machine instructions for arithmetic expressions, control flow, method calls and object creation. Demonstrate how Zara programs are translated into target instructions.

## Demonstration (actual output of this run)

### Target machine ZIS (educational register instruction set, text only)

```text
registers  R0-R3 (64-bit); R0 carries return values; FP, SP address a stack of 64-bit slots
frame      [FP+0] saved FP, [FP+1] return address, [FP+2..] parameters (receiver first),
           then locals and temporaries in order of first appearance
object     slot 0 = method-table id, fields follow (base-class fields first)
tables     .entry  .global  .vtable C: m0, m1, ...  .string strN "text"
mnemonics  ADD CALL DIV ENTER EQ FADD FDIV FEQ FGT FMUL FNEG FSUB GT ITOF JMP JNZ JZ LD LDF LDG LDI LDS LDX MOV MUL NEG NEWARR NEWOBJ NEWSTK PUSH RET SEMPTY SEQ SPEEK SPOP SPUSH ST STF STG STX SUB VCALL
```

### One TAC instruction becomes a short fixed template

```text
t = a * b        LD R0,[a] / LD R1,[b] / MUL R2,R0,R1 / ST [t],R2
x = a            LD R0,[a] / ST [x],R0
if_false t goto  LD R0,[t] / JZ R0, Fn.L
param a; call    LD R0,[a] / PUSH R0 ... CALL f, n / ST [t],R0
t = vcall C.m    PUSH receiver and arguments, VCALL slot(C.m), n / ST [t],R0
t = new C        NEWOBJ R0, C / ST [t],R0
t = o.f          LD R0,[o] / LDF R1,R0,offset / ST [t],R1
```

### Small example

`func int f(int a, int b) { return a * b + 1; }`

TAC:

```text
f(a, b):
    t1 = a * b
    t2 = t1 + 1
    return t2
```

ZIS:

```text
ENTER 2
    ; t1 = a * b
    LD R0, [FP+2]
    LD R1, [FP+3]
    MUL R2, R0, R1
    ST [FP+4], R2
    ; t2 = t1 + 1
    LD R0, [FP+4]
    LDI R1, 1
    ADD R2, R0, R1
    ST [FP+5], R2
    ; return t2
    LD R0, [FP+5]
    RET
```

### Demonstration program

```text
// Week 10 demo: arithmetic, control flow, calls, objects, arrays and stacks in ZIS
class Counter {
    int n;
    func void add(int d) { n = n + d; }
    func int get() { return n; }
}

func int sum(int limit) {
    int s = 0;
    for (int i = 1; limit + 1 > i; i = i + 1) { s = s + i; }
    return s;
}

func float half(int x) { return x / 2.0; }

Counter c = new Counter();
c.add(5);
c.add(sum(4));
int v = c.get();
float h = half(v);
Array<int> data = new Array<int>(3);
data[1] = v;
Stack<int> st = new Stack<int>();
st.push(data[1]);
int top = st.pop();
string msg = "done";
int same = msg == "done";
```

### Generated ZIS listing (each TAC instruction shown as a comment above its template)

```text
.entry __main
.global c
.global v
.global h
.global data
.global st
.global top
.global msg
.global same
.vtable Counter: Counter.add, Counter.get
.string str0 "done"

Counter.add:
    ENTER 2
    ; t1 = this.Counter.n
    LD R0, [FP+2]
    LDF R1, R0, 1
    ST [FP+4], R1
    ; t2 = t1 + d
    LD R0, [FP+4]
    LD R1, [FP+3]
    ADD R2, R0, R1
    ST [FP+5], R2
    ; this.Counter.n = t2
    LD R0, [FP+2]
    LD R1, [FP+5]
    STF R0, 1, R1
    ; return
    RET

Counter.get:
    ENTER 1
    ; t1 = this.Counter.n
    LD R0, [FP+2]
    LDF R1, R0, 1
    ST [FP+3], R1
    ; return t1
    LD R0, [FP+3]
    RET

sum:
    ENTER 6
    ; s = 0
    LDI R0, 0
    ST [FP+3], R0
    ; i = 1
    LDI R0, 1
    ST [FP+4], R0
sum.L1:
    ; t1 = limit + 1
    LD R0, [FP+2]
    LDI R1, 1
    ADD R2, R0, R1
    ST [FP+5], R2
    ; t2 = t1 > i
    LD R0, [FP+5]
    LD R1, [FP+4]
    GT R2, R0, R1
    ST [FP+6], R2
    ; if_false t2 goto L2
    LD R0, [FP+6]
    JZ R0, sum.L2
    ; t3 = s + i
    LD R0, [FP+3]
    LD R1, [FP+4]
    ADD R2, R0, R1
    ST [FP+7], R2
    ; s = t3
    LD R0, [FP+7]
    ST [FP+3], R0
    ; t4 = i + 1
    LD R0, [FP+4]
    LDI R1, 1
    ADD R2, R0, R1
    ST [FP+8], R2
    ; i = t4
    LD R0, [FP+8]
    ST [FP+4], R0
    ; goto L1
    JMP sum.L1
sum.L2:
    ; return s
    LD R0, [FP+3]
    RET

half:
    ENTER 2
    ; t1 = i2f x
    LD R0, [FP+2]
    ITOF R1, R0
    ST [FP+3], R1
    ; t2 = t1 / 2.0
    LD R0, [FP+3]
    LDI R1, 2.0
    FDIV R2, R0, R1
    ST [FP+4], R2
    ; return t2
    LD R0, [FP+4]
    RET

__main:
    ENTER 9
    ; t1 = new Counter
    NEWOBJ R0, Counter
    ST [FP+2], R0
    ; @c = t1
    LD R0, [FP+2]
    STG c, R0
    ; param @c
    LDG R0, c
    PUSH R0
    ; param 5
    LDI R0, 5
    PUSH R0
    ; vcall Counter.add, 2
    VCALL 0, 2    ; Counter.add
    ; param 4
    LDI R0, 4
    PUSH R0
    ; t2 = call sum, 1
    CALL sum, 1
    ST [FP+3], R0
    ; param @c
    LDG R0, c
    PUSH R0
    ; param t2
    LD R0, [FP+3]
    PUSH R0
    ; vcall Counter.add, 2
    VCALL 0, 2    ; Counter.add
    ; param @c
    LDG R0, c
    PUSH R0
    ; t3 = vcall Counter.get, 1
    VCALL 1, 1    ; Counter.get
    ST [FP+4], R0
    ; @v = t3
    LD R0, [FP+4]
    STG v, R0
    ; param @v
    LDG R0, v
    PUSH R0
    ; t4 = call half, 1
    CALL half, 1
    ST [FP+5], R0
    ; @h = t4
    LD R0, [FP+5]
    STG h, R0
    ; t5 = newarr int, 3
    LDI R0, 3
    NEWARR R1, R0
    ST [FP+6], R1
    ; @data = t5
    LD R0, [FP+6]
    STG data, R0
    ; @data[1] = @v
    LDG R0, data
    LDI R1, 1
    LDG R2, v
    STX R0, R1, R2
    ; t6 = newstk int
    NEWSTK R0
    ST [FP+7], R0
    ; @st = t6
    LD R0, [FP+7]
    STG st, R0
    ; t7 = @data[1]
    LDG R0, data
    LDI R1, 1
    LDX R2, R0, R1
    ST [FP+8], R2
    ; push @st, t7
    LDG R0, st
    LD R1, [FP+8]
    SPUSH R0, R1
    ; t8 = pop @st
    LDG R0, st
    SPOP R1, R0
    ST [FP+9], R1
    ; @top = t8
    LD R0, [FP+9]
    STG top, R0
    ; @msg = "done"
    LDS R0, str0
    STG msg, R0
    ; t9 = @msg == "done"
    LDG R0, msg
    LDS R1, str0
    SEQ R2, R0, R1
    ST [FP+10], R2
    ; @same = t9
    LD R0, [FP+10]
    STG same, R0
    ; return
    RET
```

### Checks performed on the listing

```text
static validation problems: []
lines of ZIS from plain TAC:      146
lines of ZIS from optimized TAC:  146
```

**Important:** the ZIS listing is generated and checked for form (known instructions, operand counts, defined labels, functions, globals and strings, frame slots outside the saved-FP and return-address slots) and compared with expected text in golden tests. It is **not assembled or executed**, so these results do not show that the generated program computes the right values; that is covered at the TAC level by the interpreter (Weeks 6-9).

## Test results (expected vs actual)

| Expected behaviour | Actual result |
| --- | --- |
| golden function with arithmetic | PASSED |
| golden global assignment and constant | PASSED |
| golden if else with labels prefixed by function name | PASSED |
| golden call pushes arguments then calls | PASSED |
| every function ends with ret | PASSED |
| frame layout params first then locals in order of appearance | PASSED |
| enter reserves exactly the locals and temporaries | PASSED |
| no instruction touches the saved fp or return address | PASSED |
| method receiver is first parameter slot | PASSED |
| float operations use float instructions | PASSED |
| float negate and int negate | PASSED |
| string equality uses seq and string table | PASSED |
| identical string literals share one table entry | PASSED |
| string with escapes in table | PASSED |
| reference equality uses eq | PASSED |
| object creation field access and store | PASSED |
| inherited field uses base class offset | PASSED |
| virtual call uses vtable slot of the static class | PASSED |
| array and stack instructions | PASSED |
| void call has no result store | PASSED |
| annotation adds tac comments | PASSED |
| unsupported string arithmetic is rejected not miscompiled | PASSED |
| sample listing is well formed[week05_valid.zr] | PASSED |
| sample listing is well formed[week06_sdt.zr] | PASSED |
| sample listing is well formed[week07_tac.zr] | PASSED |
| sample listing is well formed[week08_optimize.zr] | PASSED |
| sample listing is well formed[week09_oop.zr] | PASSED |
| sample listing is well formed[week10_codegen.zr] | PASSED |
| optimized sample listing is well formed and not longer[week05_valid.zr] | PASSED |
| optimized sample listing is well formed and not longer[week06_sdt.zr] | PASSED |
| optimized sample listing is well formed and not longer[week07_tac.zr] | PASSED |
| optimized sample listing is well formed and not longer[week08_optimize.zr] | PASSED |
| optimized sample listing is well formed and not longer[week09_oop.zr] | PASSED |
| optimized sample listing is well formed and not longer[week10_codegen.zr] | PASSED |
| generation is deterministic | PASSED |
| checker rejects unknown instruction | PASSED |
| checker rejects wrong operand count | PASSED |
| checker rejects undefined jump target and callee | PASSED |
| checker rejects missing entry and slot overlap | PASSED |
| checker rejects undeclared global and string | PASSED |
