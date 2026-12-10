# Week 1: Overview of Compilers and Symbol Table

## Requirement (assignment)

Implement a basic symbol table for Zara supporting Integer, Float, String, Array and Stack. It must support adding, updating, searching and retrieving symbols. Write a Zara program with different variable declarations and subprograms and demonstrate the accuracy of the symbol table.

## Demonstration (actual output of this run)

### Demonstration program

```text
// Week 1 demo: different declarations and subprograms
int counter = 0;
float rate = 2.5;
string label = "zara";
Array<int> scores = new Array<int>(5);
Stack<float> history = new Stack<float>();

func int add(int a, int b) {
    int sum = a - (0 - b);
    return sum;
}

func float scale(float x) {
    float counter = x * rate;      // shadows the global 'counter'
    {
        int inner = 1;
        counter = counter * 2.0;
    }
    return counter;
}

class Point {
    int x;
    int y;
    func int total() { return x + y; }
}
```

### Symbol table contents, in declaration order

```text
depth  scope      kind       name            type
0      global     variable   counter         int
0      global     variable   rate            float
0      global     variable   label           string
0      global     variable   scores          Array<int>
0      global     variable   history         Stack<float>
0      global     function   add             int
1      add        parameter  a               int
1      add        parameter  b               int
1      add        variable   sum             int
0      global     function   scale           float
1      scale      parameter  x               float
1      scale      variable   counter         float
2      block      variable   inner           int
0      global     class      Point           Point
1      Point      field      x               int
1      Point      field      y               int
1      Point      function   total           int
```

### Accuracy checks (add, update, search, retrieve)

- search 'counter' at global scope -> int (depth 0)
- 'counter' inside scale() shadows the global one -> float (depth 1)
- retrieve function 'add' -> returns int, parameter types ['int', 'int']
- search a name that was never declared -> None
- 'inner' is not visible after its block closed -> None
- update 'rate' from float to int -> the table now says int
- duplicate declaration in the same scope is rejected -> 'counter' is already declared in this scope

## Test results (expected vs actual)

| Expected behaviour | Actual result |
| --- | --- |
| insert and retrieve | PASSED |
| missing symbol returns none | PASSED |
| duplicate in same scope rejected | PASSED |
| shadowing in inner scope | PASSED |
| outer symbol visible inside | PASSED |
| exit scope removes symbols | PASSED |
| update changes nearest symbol | PASSED |
| update unknown symbol and attribute | PASSED |
| cannot exit global scope | PASSED |
| all five data types and subprograms stored | PASSED |
| log records insertions in order | PASSED |
