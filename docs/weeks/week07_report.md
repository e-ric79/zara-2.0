# Week 7: Intermediate Representation (TAC)

## Requirement (assignment)

Develop a Three-Address Code (TAC) generator for Zara programs. Generate intermediate code for arithmetic operations, control structures and method calls. Test and verify the generated intermediate instructions.

## Demonstration (actual output of this run)

### Demonstration program

```text
// Week 7 demo: TAC for arithmetic, control structures and method calls
class Account {
    int balance;
    func void deposit(int amount) { balance = balance - (0 - amount); }
    func int get() { return balance; }
}
func int max(int a, int b) {
    if (a > b) return a; else return b;
}
Account acc = new Account();
acc.deposit(40);
acc.deposit(2);
int total = acc.get();
int big = max(7, 12);
float avg = total / 4.0;
int k = 3;
int fact = 1;
do { fact = fact * k; k = k - 1; } while (k > 0);
```

### Three-address code (quadruples, dump form)

```text
Account.deposit(this, amount):
    t1 = this.Account.balance
    t2 = 0 - amount
    t3 = t1 - t2
    this.Account.balance = t3
    return

Account.get(this):
    t1 = this.Account.balance
    return t1

max(a, b):
    t1 = a > b
    if_false t1 goto L1
    return a
    goto L2
L1:
    return b
L2:
    return

__main():
    t1 = new Account
    @acc = t1
    param @acc
    param 40
    vcall Account.deposit, 2
    param @acc
    param 2
    vcall Account.deposit, 2
    param @acc
    t2 = vcall Account.get, 1
    @total = t2
    param 7
    param 12
    t3 = call max, 2
    @big = t3
    t4 = i2f @total
    t5 = t4 / 4.0
    @avg = t5
    @k = 3
    @fact = 1
L1:
    t6 = @fact * @k
    @fact = t6
    t7 = @k - 1
    @k = t7
    t8 = @k > 0
    if_true t8 goto L1
    return
```

### Instruction set used

```text
arithmetic     t = a + b | a - b | a * b | a / b ; t = -a ; t = i2f a
comparison     t = a > b ; t = a == b            (result 1 or 0)
control        label: ; goto L ; if_true a goto L ; if_false a goto L
calls          param a ; t = call f, n ; t = vcall Class.m, n ; return [a]
objects        t = new C ; t = o.C.f ; o.C.f = a
arrays/stacks  t = newarr T, n ; t = a[i] ; a[i] = v ; t = newstk T ; push s, a ; t = pop s ; peek ; isempty
```

### Verification: the TAC is executed and the results checked

```text
@total = 42
@big = 12
@avg = 10.5
@fact = 6
```
(executed by the TAC interpreter used as a test oracle)

Expected: total = 42 (40 + 2), big = 12, avg = 10.5, fact = 6.

## Test results (expected vs actual)

| Expected behaviour | Actual result |
| --- | --- |
| every instruction is a quadruple with a type tag | PASSED |
| string literals are distinct operands | PASSED |
| array instructions | PASSED |
| stack instructions | PASSED |
| float stack widens pushed int | PASSED |
| object creation field access and method call instructions | PASSED |
| method call passes receiver first then arguments | PASSED |
| factorial recursion | PASSED |
| gcd with while | PASSED |
| fibonacci iterative for | PASSED |
| integer division truncates toward zero | PASSED |
| float arithmetic and widening | PASSED |
| int overflow wraps to 64 bits | PASSED |
| comparisons yield one or zero | PASSED |
| array sum by loop | PASSED |
| stack reverse order | PASSED |
| default values of uninitialised variables | PASSED |
| function with side effect on global | PASSED |
| methods and fields by execution | PASSED |
| runtime faults[int z = 0; int a = 5 / z;-division by zero] | PASSED |
| runtime faults[Array<int> a = new Array<int>(2); a[2] = 1;-out of range] | PASSED |
| runtime faults[Array<int> a = new Array<int>(2); int x = a[0 - 1];-out of range] | PASSED |
| runtime faults[Stack<int> s = new Stack<int>(); int x = s.pop();-empty stack] | PASSED |
| runtime faults[func int f(int n) { return f(n + 1); } int x = f(0);-too deep] | PASSED |
| runtime faults[int i = 0; while (1) i = i + 1;-step limit] | PASSED |
