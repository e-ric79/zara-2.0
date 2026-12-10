# Week 2: Lexical Analysis

## Requirement (assignment)

Develop a lexical analyzer using regular expressions. Identify keywords, operators, data types, identifiers and literals. Test with sample Zara programs and demonstrate correct token recognition and lexical error detection.

## Demonstration (actual output of this run)

### Valid program

```text
// Week 2 demo: every token class
class Counter extends Base {
    int count;
    func int next() { count = count + 1; return count; }
}
float ratio = 3.14 * 2;
string msg = "hello\n";
Array<int> a = new Array<int>(10);
/* a block
   comment */
while (ratio > 1) ratio = ratio / 2;
if (count == 0) a[0] = -5;
```

### Token stream produced (line:column, class, lexeme)

```text
2:1 KEYWORD 'class'
2:7 ID 'Counter'
2:15 KEYWORD 'extends'
2:23 ID 'Base'
2:28 DELIMITER '{'
3:5 TYPE 'int'
3:9 ID 'count'
3:14 DELIMITER ';'
4:5 KEYWORD 'func'
4:10 TYPE 'int'
4:14 ID 'next'
4:18 DELIMITER '('
4:19 DELIMITER ')'
4:21 DELIMITER '{'
4:23 ID 'count'
4:29 OPERATOR '='
4:31 ID 'count'
4:37 OPERATOR '+'
4:39 INT '1'
4:40 DELIMITER ';'
4:42 KEYWORD 'return'
4:49 ID 'count'
4:54 DELIMITER ';'
4:56 DELIMITER '}'
5:1 DELIMITER '}'
6:1 TYPE 'float'
6:7 ID 'ratio'
6:13 OPERATOR '='
6:15 FLOAT '3.14'
6:20 OPERATOR '*'
6:22 INT '2'
6:23 DELIMITER ';'
7:1 TYPE 'string'
7:8 ID 'msg'
7:12 OPERATOR '='
7:14 STRING '"hello\\n"'
7:23 DELIMITER ';'
8:1 TYPE 'Array'
8:6 DELIMITER '<'
8:7 TYPE 'int'
8:10 OPERATOR '>'
8:12 ID 'a'
8:14 OPERATOR '='
8:16 KEYWORD 'new'
8:20 TYPE 'Array'
8:25 DELIMITER '<'
8:26 TYPE 'int'
8:29 OPERATOR '>'
8:30 DELIMITER '('
8:31 INT '10'
8:33 DELIMITER ')'
8:34 DELIMITER ';'
11:1 KEYWORD 'while'
11:7 DELIMITER '('
11:8 ID 'ratio'
11:14 OPERATOR '>'
11:16 INT '1'
11:17 DELIMITER ')'
11:19 ID 'ratio'
11:25 OPERATOR '='
11:27 ID 'ratio'
11:33 OPERATOR '/'
11:35 INT '2'
11:36 DELIMITER ';'
12:1 KEYWORD 'if'
12:4 DELIMITER '('
12:5 ID 'count'
12:11 OPERATOR '=='
12:14 INT '0'
12:15 DELIMITER ')'
12:17 ID 'a'
12:18 DELIMITER '['
12:19 INT '0'
12:20 DELIMITER ']'
12:22 OPERATOR '='
12:24 OPERATOR '-'
12:25 INT '5'
12:26 DELIMITER ';'
13:1 EOF ''
```

Lexical errors reported for the valid program: 0

### Program with lexical errors

```text
int x = 3 @ 4;
float f = 3.;
string s = "never closed;
string t = "bad \q escape";
int y = 1; /* comment never closed
```

### Diagnostics produced

```text
error[LEX001] week02_lexical_errors.zr:1:11: illegal character '@'
    int x = 3 @ 4;
              ^
error[LEX003] week02_lexical_errors.zr:2:11: malformed number '3.'
    float f = 3.;
              ^^
    hint: a decimal point must be followed by digits, e.g. 3.0
error[LEX002] week02_lexical_errors.zr:3:12: unterminated string literal
    string s = "never closed;
               ^^^^^^^^^^^^^^
    hint: add a closing double quote on the same line
error[LEX005] week02_lexical_errors.zr:4:17: invalid escape sequence \q
    string t = "bad \q escape";
                    ^^
    hint: valid escapes are \n \t \" \\
error[LEX004] week02_lexical_errors.zr:5:12: unterminated block comment
    int y = 1; /* comment never closed
               ^^
    hint: add a closing */
```

## Test results (expected vs actual)

| Expected behaviour | Actual result |
| --- | --- |
| keywords types identifiers | PASSED |
| keyword prefix is identifier | PASSED |
| operators longest match | PASSED |
| delimiters | PASSED |
| literals | PASSED |
| comments skipped and positions tracked | PASSED |
| eof token present | PASSED |
| member access is not a float | PASSED |
| generic type tokens | PASSED |
| lex001 illegal character | PASSED |
| lex002 unterminated string | PASSED |
| lex003 malformed number | PASSED |
| lex004 unterminated block comment | PASSED |
| lex005 invalid escape | PASSED |
| multiple lexical errors all reported | PASSED |
