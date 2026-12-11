# Week 9: Object-Oriented Code

## Requirement (assignment)

Extend the Zara compiler to support classes, inheritance, objects and methods. Demonstrate class hierarchies and either method overloading or inheritance. Test object creation and method calls.

## Demonstration (actual output of this run)

### Demonstration program (hierarchy Shape -> Rect -> Square, Shape -> Tri)

```text
// Week 9 demo: classes, inheritance, overriding, objects and method calls
class Shape {
    int sides;
    func int area() { return 0; }
    func int describe() { return sides * 100 + area(); }
}

class Rect extends Shape {
    int w;
    int h;
    func void init(int a, int b) { w = a; h = b; sides = 4; }
    func int area() { return w * h; }          // overrides Shape.area
}

class Square extends Rect {
    func void make(int s) { init(s, s); }
    func int area() { return w * w; }          // overrides Rect.area
}

class Tri extends Shape {
    int base;
    int height;
    func void init(int b, int h) { base = b; height = h; sides = 3; }
    func int area() { return base * height / 2; }
}

Shape s0 = new Shape();
Rect r = new Rect();
r.init(3, 5);
Square q = new Square();
q.make(4);
Tri t = new Tri();
t.init(6, 5);

Shape p = q;                                   // a Square used as a Shape
int a0 = s0.area();
int a1 = r.area();
int a2 = p.area();                             // dispatches to Square.area
int d1 = r.describe();                         // describe is inherited, area is the Rect one
int d2 = q.describe();
int a3 = t.area();
```

### Class layouts: field offsets and method tables

```text
class Shape  (object size 2 slots)
  slot 0: method-table id
  slot 1: field sides: int  (declared in Shape)
  method slot 0: area -> Shape.area
  method slot 1: describe -> Shape.describe
class Rect extends Shape  (object size 4 slots)
  slot 0: method-table id
  slot 1: field sides: int  (declared in Shape)
  slot 2: field w: int  (declared in Rect)
  slot 3: field h: int  (declared in Rect)
  method slot 0: area -> Rect.area
  method slot 1: describe -> Shape.describe
  method slot 2: init -> Rect.init
class Square extends Rect  (object size 4 slots)
  slot 0: method-table id
  slot 1: field sides: int  (declared in Shape)
  slot 2: field w: int  (declared in Rect)
  slot 3: field h: int  (declared in Rect)
  method slot 0: area -> Square.area
  method slot 1: describe -> Shape.describe
  method slot 2: init -> Rect.init
  method slot 3: make -> Square.make
class Tri extends Shape  (object size 4 slots)
  slot 0: method-table id
  slot 1: field sides: int  (declared in Shape)
  slot 2: field base: int  (declared in Tri)
  slot 3: field height: int  (declared in Tri)
  method slot 0: area -> Tri.area
  method slot 1: describe -> Shape.describe
  method slot 2: init -> Tri.init
```

A subclass keeps the offsets of inherited fields. An override reuses the slot of the method it replaces, so a call compiled against `Shape` finds the right method in the table of any subclass.

### Method tables (vtables)

```text
Shape: [0] Shape.area, [1] Shape.describe
Rect: [0] Rect.area, [1] Shape.describe, [2] Rect.init
Square: [0] Square.area, [1] Shape.describe, [2] Rect.init, [3] Square.make
Tri: [0] Tri.area, [1] Shape.describe, [2] Tri.init
```

### Generated code for methods

```text
Square.make(this, s):
    param this
    param s
    param s
    vcall Square.init, 3
    return

Shape.describe(this):
    t1 = this.Shape.sides
    t2 = t1 * 100
    param this
    t3 = vcall Shape.area, 1
    t4 = t2 + t3
    return t4
```

`Shape.describe` calls `area()` through `vcall Shape.area`; at run time the receiver's own table decides which `area` runs.

### Object creation and method calls in the main program (excerpt)

```text
t1 = new Shape
t2 = new Rect
param @r
param 3
param 5
vcall Rect.init, 3
t3 = new Square
param @q
param 4
vcall Square.make, 2
t4 = new Tri
param @t
param 6
param 5
vcall Tri.init, 3
param @s0
t5 = vcall Shape.area, 1
param @r
t6 = vcall Rect.area, 1
param @p
t7 = vcall Shape.area, 1
param @r
t8 = vcall Rect.describe, 1
param @q
```

### Execution results (TAC interpreter)

```text
@a0 = 0
@a1 = 15
@a2 = 16
@a3 = 15
@d1 = 415
@d2 = 416
```

Expected: Shape.area 0; Rect 3x5 = 15; `p` is declared Shape but holds a Square 4x4 = 16 (dynamic dispatch); Tri 6*5/2 = 15; `describe` = sides*100 + area = 415 for the Rect and 416 for the Square.

### Errors in class declarations and member use

```text
class A { int x; func int f() { return 1; } }
class B extends A { int x; }                       // SEM015 field redeclared
class C extends A { func int f(int n) { return n; } }   // SEM016 override with other signature
class D extends Missing { }                        // SEM014 unknown base
class E extends E { }                              // SEM014 extends itself
A a = new Nope();                                  // SEM013 unknown class
int y = a.nothing;                                 // SEM017 no such field
int z = a.nothing();                               // SEM017 no such method
int w = y.x;                                       // SEM018 member of int
int v = this.x;                                    // SEM019 this outside a method
A bad = new B();
B down = new A();                                  // SEM003 a base object is not a derived one
```

```text
error[SEM015] week09_oop_errors.zr:2:25: field 'x' is already declared in base class 'A'
    class B extends A { int x; }                       // SEM015 field redeclared
                            ^
    hint: fields cannot be redeclared in a subclass
error[SEM016] week09_oop_errors.zr:3:30: method 'f' overrides A.f with a different signature
    class C extends A { func int f(int n) { return n; } }   // SEM016 override with other signature
                                 ^
    hint: an override must keep the same parameter and return types
error[SEM014] week09_oop_errors.zr:4:7: unknown base class 'Missing'
    class D extends Missing { }                        // SEM014 unknown base
          ^
error[SEM014] week09_oop_errors.zr:5:7: class 'E' cannot extend itself
    class E extends E { }                              // SEM014 extends itself
          ^
error[SEM013] week09_oop_errors.zr:6:11: unknown class 'Nope'
    A a = new Nope();                                  // SEM013 unknown class
              ^^^^
error[SEM017] week09_oop_errors.zr:7:11: class 'A' has no field 'nothing'
    int y = a.nothing;                                 // SEM017 no such field
              ^^^^^^^
error[SEM017] week09_oop_errors.zr:8:11: class 'A' has no method 'nothing'
    int z = a.nothing();                               // SEM017 no such method
              ^^^^^^^
error[SEM018] week09_oop_errors.zr:9:11: cannot access member 'x' of a value of type int
    int w = y.x;                                       // SEM018 member of int
              ^
error[SEM019] week09_oop_errors.zr:10:9: 'this' can only be used inside a method
    int v = this.x;                                    // SEM019 this outside a method
            ^^^^
error[SEM003] week09_oop_errors.zr:12:14: cannot initialise B variable 'down' with A
    B down = new A();                                  // SEM003 a base object is not a derived one
                 ^
```

Scope (proposed team decision D2/D8): single inheritance, same-signature overriding, no overloading, public members, no constructor parameters and no `super`.

## Test results (expected vs actual)

| Expected behaviour | Actual result |
| --- | --- |
| hierarchy is recorded | PASSED |
| object size counts inherited fields and the method table slot | PASSED |
| inherited fields keep their offsets in subclasses | PASSED |
| field owner is the declaring class | PASSED |
| override reuses the base vtable slot | PASSED |
| inherited method points at the base implementation | PASSED |
| new method in subclass gets a new slot | PASSED |
| object creation sets default field values | PASSED |
| demo program results | PASSED |
| polymorphic call dispatches on the runtime class | PASSED |
| inherited method calls overridden method | PASSED |
| vcall instruction names the static class method | PASSED |
| receiver is passed as first parameter | PASSED |
| fields assigned through a base typed reference | PASSED |
| two objects have independent state | PASSED |
| object passed to a function is shared | PASSED |
| object equality is by identity | PASSED |
| three level chain with middle class overriding | PASSED |
| method on missing object is a runtime fault | PASSED |
| class with array and stack fields | PASSED |
| recursion through a method | PASSED |
| optimizer keeps object behaviour | PASSED |
| error sample reports every expected error | PASSED |
| semantic error codes[class A { int x; } class B extends A { int x; }-SEM015] | PASSED |
| semantic error codes[class A { func int f() { return 1; } } class B extends A { func int f(int n) { return n; } }-SEM016] | PASSED |
| semantic error codes[class A { func int f() { return 1; } } class B extends A { func float f() { return 1.0; } }-SEM016] | PASSED |
| semantic error codes[class A extends Z { }-SEM014] | PASSED |
| semantic error codes[class A extends A { }-SEM014] | PASSED |
| semantic error codes[class A extends B { } class B extends A { }-SEM014] | PASSED |
| semantic error codes[A a = new A();-SEM013] | PASSED |
| semantic error codes[class A { } int x = new A().y;-SEM017] | PASSED |
| semantic error codes[int n = 1; int m = n.f();-SEM018] | PASSED |
| semantic error codes[int v = this;-SEM019] | PASSED |
| semantic error codes[class A { } class B extends A { } B b = new A();-SEM003] | PASSED |
| derived object can be assigned to base variable | PASSED |
| unrelated classes are not assignable | PASSED |
| inheritance cycle reported once without crash | PASSED |
| class layout listing mentions every slot | PASSED |
